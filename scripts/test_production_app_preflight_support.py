"""Failure-boundary tests for the approved app preflight support contract."""
from __future__ import annotations

import ast
import contextlib
import copy
import hashlib
import io
import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from unittest.mock import patch

import production_app_compose_bridge as bridge
import production_app_preflight_support as support

SHA_OLD = "1" * 40
SHA_MAIN = "2" * 40
SHA_CONNECTION = "3" * 64
SHA_CONTAINERS = "4" * 64


def state(content: bytes | None) -> dict:
    if content is None:
        return {"present": False}
    return {"present": True, "sha256": hashlib.sha256(content).hexdigest(),
            "uid": 0, "gid": 0, "mode": 0o755, "links": 1}


def _valid_restore_receipt(run_id: str = "12345", attempt: str = "2") -> dict:
    return {
        "run_id": run_id,
        "attempt": attempt,
        "sha": SHA_MAIN,
        "status": "validated",
        "error_code": "",
        "snapshot_id": "c" * 64,
        "snapshot_created_at_utc": "2026-11-29T10:00:00.000Z",
        "archive_sha256": "d" * 64,
        "archive_size_bytes": 8192,
        "target_identity": f"pyp-global-pg-restore-{run_id}-{attempt}",
        "started_at_utc": "2026-11-29T10:01:00.000Z",
        "completed_at_utc": "2026-11-29T10:01:05.000Z",
        "duration_ms": 5000,
        "postgres_version": "17.11",
        "schema_head": "20261128_0129",
        "cleanup": "verified",
    }


class FakeHost:
    def __init__(self, *, ref: str | None = SHA_OLD, bridge: bytes | None = b"old-bridge",
                 wrapper: bytes | None = b"old-wrapper") -> None:
        self.ref = ref
        self.remote_sha = SHA_MAIN
        self.connection = SHA_CONNECTION
        self.containers = SHA_CONTAINERS
        self.contents = {"bridge": bridge, "wrapper": wrapper}
        self.receipts: dict[str, dict] = {}
        self.backups: dict[str, bytes] = {}
        self.failpoint: str | None = None
        self.unknown_on_failure: str | None = None
        self.ancestor = True
        self.old_commit_exists = True
        self.other_refs_digest = "refs-stable"
        self.state_directory_state = "ready"
        self.state_directory_diagnostics = ["ready"]
        self.backup_directory_state = "ready"
        self.backup_directory_diagnostics = ["ready"]
        self.candidates_loaded = 0
        self.preserve_calls = 0
        self.lock_count = 0
        self.mode_repair_calls = 0
        self.fail_after_repair_snapshot = False

    @contextlib.contextmanager
    def lock(self):
        self.lock_count += 1
        yield

    def collect_snapshot(self, sha: str, binding: str) -> dict:
        if sha != self.remote_sha:
            raise support.SupportError("support_main_changed")
        if self.mode_repair_calls and self.fail_after_repair_snapshot:
            raise support.SupportError("private path mode=0777 uid=1234 content=secret")
        return {"host": "fixed-host", "repository": "fixed-repository", "support_sha": sha,
                "remote_main_sha": self.remote_sha, "connection_binding": binding,
                "origin_main_ref": self.ref, "bridge": state(self.contents["bridge"]),
                "wrapper": state(self.contents["wrapper"]),
                "state_directory_state": self.state_directory_state,
                "state_directory_diagnostics": self.state_directory_diagnostics,
                "backup_directory_state": self.backup_directory_state,
                "backup_directory_diagnostics": self.backup_directory_diagnostics,
                "containers_sha256": self.containers}

    def repair_backup_directory_mode(self):
        self.mode_repair_calls += 1
        self.backup_directory_state = "ready"
        self.backup_directory_diagnostics = ["ready"]

    def check_no_staging(self):
        return None

    def refs_digest(self):
        return self.other_refs_digest

    def load_candidates(self, sha: str) -> dict:
        self.candidates_loaded += 1
        if sha != self.remote_sha:
            raise support.SupportError("support_main_changed")
        bridge = b"candidate-bridge"
        wrapper = b"candidate-wrapper"
        return {"bridge": {"blob": "a" * 40, "content": bridge, "sha256": state(bridge)["sha256"],
                            "state": state(bridge)},
                "wrapper": {"blob": "b" * 40, "content": wrapper, "sha256": state(wrapper)["sha256"],
                            "state": state(wrapper)}}

    def assert_no_other_refs_changed(self, digest: str):
        if digest != self.other_refs_digest:
            raise support.SupportError("support_other_refs_changed")

    def validate_candidates(self, candidates: dict):
        if set(candidates) != {"bridge", "wrapper"}:
            raise support.SupportError("support_candidate_invalid")

    def assert_previous_ref_ancestor(self, old_ref: str | None, target_sha: str):
        if old_ref is not None and not self.old_commit_exists:
            raise support.SupportError("support_previous_ref_object_missing")
        if old_ref is not None and not self.ancestor:
            raise support.SupportError("support_previous_ref_not_ancestor")

    def assert_previous_ref_object(self, ref_sha: str | None):
        if ref_sha is not None and not self.old_commit_exists:
            raise support.SupportError("support_previous_ref_object_missing")

    def preserve_targets(self, snapshot: dict, operation_id: str, label: str) -> dict:
        self.preserve_calls += 1
        result = {}
        for name in support.TARGETS:
            content = self.contents[name]
            if content is None:
                result[name] = None
                continue
            filename = f"preflight-support-{label}-{operation_id}-{name}"
            self.backups[filename] = content
            result[name] = filename
        return result

    def create_receipt(self, payload: dict) -> str:
        data = support._canonical_json(payload) + b"\n"
        digest = hashlib.sha256(data).hexdigest()
        if digest in self.receipts:
            raise support.SupportError("support_receipt_or_staging_exists")
        self.receipts[digest] = copy.deepcopy(payload)
        return digest

    def read_receipt(self, digest: str) -> dict:
        if digest not in self.receipts:
            raise support.SupportError("support_receipt_missing_or_ambiguous")
        return copy.deepcopy(self.receipts[digest])

    def read_preparation(self, digest: str) -> tuple[dict, dict]:
        complete = self.read_receipt(digest)
        if complete.get("kind") != "preparation-complete" or complete.get("status") != "complete":
            raise support.SupportError("support_preparation_receipt_invalid")
        intent = self.read_receipt(complete["intent_sha256"])
        if intent.get("kind") != "preparation-intent" or intent.get("status") != "pending":
            raise support.SupportError("support_preparation_receipt_invalid")
        for name in support.TARGETS:
            original = intent["snapshot"][name]
            filename = intent["backup_names"][name]
            if original["present"] and (filename not in self.backups
                                        or state(self.backups[filename]) != original):
                raise support.SupportError("support_preparation_backup_invalid")
        return complete, intent

    def current_ref(self):
        return self.ref

    def update_ref(self, expected: str | None, desired: str | None):
        if self.ref != expected:
            raise support.SupportError("support_ref_changed")
        self.ref = desired
        self._fail("after_ref")

    def target_state(self, name: str):
        return state(self.contents[name])

    def install_file(self, name: str, expected: dict, content: bytes, phase: str):
        if self.target_state(name) != expected:
            raise support.SupportError("support_target_changed")
        self.contents[name] = content
        self._fail(f"after_{phase}_{name}")

    def restore_file(self, name: str, expected: dict, desired: dict, backup_name: str | None, phase: str):
        if self.target_state(name) != expected:
            raise support.SupportError("support_target_unexpected")
        if desired["present"]:
            if backup_name not in self.backups or state(self.backups[backup_name]) != desired:
                raise support.SupportError("support_backup_invalid")
            self.contents[name] = self.backups[backup_name]
        else:
            self.contents[name] = None
        self._fail(f"after_{phase}_{name}")

    def validate_installed(self, sha: str, expected_states: dict, containers_sha256: str):
        if self.ref != sha or self.containers != containers_sha256:
            raise support.SupportError("support_post_swap_failed")
        if any(self.target_state(name) != expected_states[name] for name in support.TARGETS):
            raise support.SupportError("support_post_swap_failed")
        self._fail("post_prepare")

    def validate_restored(self, desired: dict, containers_sha256: str):
        if self.ref != desired["origin_main_ref"] or self.containers != containers_sha256:
            raise support.SupportError("support_restore_unverified")
        if any(self.target_state(name) != desired[name] for name in support.TARGETS):
            raise support.SupportError("support_restore_unverified")
        self._fail("post_restore")

    def assert_state(self, expected: dict):
        if self.ref != expected["origin_main_ref"] or self.containers != expected["containers_sha256"]:
            raise support.SupportError("support_state_verification_failed")
        if any(self.target_state(name) != expected[name] for name in support.TARGETS):
            raise support.SupportError("support_state_verification_failed")

    def _fail(self, point: str):
        if self.failpoint == point:
            self.failpoint = None
            if self.unknown_on_failure:
                self.contents[self.unknown_on_failure] = b"unexpected-external-state"
            raise support.SupportError("injected_failure")


class LocalSupportHostAdapterTests(unittest.TestCase):
    def test_refs_digest_is_exposed_for_prepare_coordinator(self):
        host = object.__new__(support.LocalSupportHost)
        with patch.object(support.LocalSupportHost, "_refs_digest", return_value="refs-stable") as digest:
            self.assertEqual(host.refs_digest(), "refs-stable")
            digest.assert_called_once_with()

    def test_fixed_directory_state_classifies_safe_missing_and_blocked_states(self):
        class Node:
            def __init__(self, name, mode=None, uid=0, gid=0, parent=None, error=None):
                self.name = name
                self.mode = mode
                self.uid = uid
                self.gid = gid
                self.parent = parent if parent is not None else self
                self.error = error

            def lstat(self):
                if self.error is not None:
                    raise self.error
                if self.mode is None:
                    raise FileNotFoundError
                return SimpleNamespace(st_mode=self.mode, st_uid=self.uid, st_gid=self.gid)

            def stat(self):
                raise AssertionError("fixed_directory_classifier_followed_symlink")

            def __eq__(self, other):
                return isinstance(other, Node) and self.name == other.name

        root = Node("/", stat.S_IFDIR | 0o755)
        parent = Node("/var/lib/markina-gallery", stat.S_IFDIR | 0o755, parent=root)
        ready = Node("/var/lib/markina-gallery/app-compose-bridge",
                     stat.S_IFDIR | 0o700, parent=parent)
        creatable = Node("/var/lib/markina-gallery/app-compose-bridge",
                         None, parent=parent)
        bad_parent = Node("/var/lib/markina-gallery", stat.S_IFDIR | 0o755,
                          uid=0, gid=1000, parent=root)
        bad_child = Node("/var/lib/markina-gallery/app-compose-bridge",
                         stat.S_IFDIR | 0o750, parent=parent)
        invalid_metadata = Node("/var/lib/markina-gallery/app-compose-bridge",
                                stat.S_IFREG | 0o600, uid=1000, gid=1000, parent=parent)
        target_symlink = Node("/var/lib/markina-gallery/app-compose-bridge",
                              stat.S_IFLNK | 0o777, uid=1000, gid=1000, parent=parent)
        unavailable = Node("/var/lib/markina-gallery/app-compose-bridge",
                           None, parent=parent, error=PermissionError)
        unavailable_parent = Node("/var/lib/markina-gallery", stat.S_IFDIR | 0o755,
                                  parent=root, error=PermissionError)
        parent_unavailable_child = Node("/var/lib/markina-gallery/app-compose-bridge",
                                        None, parent=unavailable_parent)
        symlink_parent = Node("/var/lib/markina-gallery", stat.S_IFLNK | 0o777,
                              parent=root)
        symlink_parent_child = Node("/var/lib/markina-gallery/app-compose-bridge",
                                    None, parent=symlink_parent)
        classify = support.LocalSupportHost._fixed_directory_state
        classify_status = support.LocalSupportHost._fixed_directory_status
        self.assertEqual(classify(ready, mode=0o700, check_parent_chain=True), "ready")
        self.assertEqual(classify_status(ready, mode=0o700, check_parent_chain=True), ("ready", ["ready"]))
        self.assertEqual(classify(creatable, mode=0o700, check_parent_chain=True), "creatable")
        self.assertEqual(classify_status(creatable, mode=0o700, check_parent_chain=True), ("creatable", ["creatable"]))
        self.assertEqual(classify(Node("bad-parent-child", stat.S_IFDIR | 0o700,
                                       parent=bad_parent), mode=0o700, check_parent_chain=True),
                         "parent_invalid")
        self.assertEqual(classify(bad_child, mode=0o700, check_parent_chain=True), "directory_invalid")
        self.assertEqual(
            classify_status(invalid_metadata, mode=0o700, check_parent_chain=True),
            ("directory_invalid", ["target_type_invalid", "target_owner_invalid", "target_group_invalid", "target_mode_invalid"]),
        )
        self.assertEqual(
            classify_status(target_symlink, mode=0o700, check_parent_chain=True),
            ("directory_invalid", ["target_symlink"]),
        )
        self.assertEqual(classify(unavailable, mode=0o700, check_parent_chain=True), "unavailable")
        self.assertEqual(
            classify_status(unavailable, mode=0o700, check_parent_chain=True),
            ("unavailable", ["unavailable"]),
        )
        self.assertEqual(classify(parent_unavailable_child, mode=0o700, check_parent_chain=True), "unavailable")
        self.assertEqual(
            classify_status(parent_unavailable_child, mode=0o700, check_parent_chain=True),
            ("unavailable", ["unavailable"]),
        )
        self.assertEqual(classify(symlink_parent_child, mode=0o700, check_parent_chain=True), "parent_invalid")

    def test_state_directory_creation_revalidates_all_parent_directories(self):
        class Node:
            def __init__(self, name, mode=None, parent=None):
                self.name = name
                self.mode = mode
                self.parent = parent if parent is not None else self
                self.created_mode = None

            def lstat(self):
                if self.mode is None:
                    raise FileNotFoundError
                return SimpleNamespace(st_mode=self.mode, st_uid=0, st_gid=0)

            def mkdir(self, *, mode):
                self.created_mode = mode
                self.mode = stat.S_IFDIR | mode

            def __eq__(self, other):
                return isinstance(other, Node) and self.name == other.name

        root = Node("/", stat.S_IFDIR | 0o755)
        var = Node("/var", stat.S_IFDIR | 0o755, parent=root)
        lib = Node("/var/lib", stat.S_IFDIR | 0o755, parent=var)
        markina = Node("/var/lib/markina-gallery", stat.S_IFDIR | 0o755, parent=lib)
        target = Node("/var/lib/markina-gallery/app-compose-bridge", parent=markina)

        with patch.object(support, "STATE_DIR", target):
            self.assertEqual(support.LocalSupportHost.state_directory_state(), "creatable")
            support.LocalSupportHost().ensure_state_directories()
            self.assertEqual(target.created_mode, 0o700)
            self.assertEqual(support.LocalSupportHost.state_directory_state(), "ready")

    @unittest.skipUnless(os.name == "posix" and hasattr(os, "O_DIRECTORY"),
                         "requires POSIX directory descriptors and chmod semantics")
    def test_backup_mode_repair_preserves_directory_identity_and_contents(self):
        with tempfile.TemporaryDirectory() as temporary:
            parent = Path(temporary) / "backups"
            parent.mkdir(mode=0o755)
            target = parent / "markina-gallery"
            target.mkdir(mode=0o750)
            payload = target / "existing-support-data.bin"
            payload.write_bytes(b"preserve existing bytes")
            os.chmod(parent, 0o755)
            os.chmod(target, 0o750)
            original = target.stat()
            original_payload = payload.stat()
            real_lstat = Path.lstat
            real_stat = os.stat
            real_fstat = os.fstat

            def root_owned(info):
                return SimpleNamespace(st_mode=info.st_mode, st_uid=0, st_gid=0,
                                       st_dev=info.st_dev, st_ino=info.st_ino)

            def synthetic_stat(path, *args, **kwargs):
                return root_owned(real_stat(path, *args, **kwargs))

            def synthetic_fstat(descriptor):
                return root_owned(real_fstat(descriptor))

            def synthetic_lstat(path):
                return root_owned(real_lstat(path))

            with (patch.object(support, "BACKUPS_DIR", target),
                  patch.object(support.Path, "lstat", new=synthetic_lstat),
                  patch.object(support.os, "stat", side_effect=synthetic_stat),
                  patch.object(support.os, "fstat", side_effect=synthetic_fstat)):
                support.LocalSupportHost().repair_backup_directory_mode()

            repaired = target.stat()
            self.assertEqual(repaired.st_ino, original.st_ino)
            self.assertEqual(repaired.st_dev, original.st_dev)
            self.assertEqual(stat.S_IMODE(repaired.st_mode), 0o700)
            self.assertEqual(payload.read_bytes(), b"preserve existing bytes")
            self.assertEqual(payload.stat().st_ino, original_payload.st_ino)
            self.assertEqual(stat.S_IMODE(payload.stat().st_mode), stat.S_IMODE(original_payload.st_mode))

    @unittest.skipUnless(os.name == "posix" and hasattr(os, "O_DIRECTORY"),
                         "requires POSIX directory descriptors and chmod semantics")
    def test_backup_mode_repair_fails_closed_if_path_identity_changes_after_chmod(self):
        with tempfile.TemporaryDirectory() as temporary:
            parent = Path(temporary) / "backups"
            parent.mkdir(mode=0o755)
            target = parent / "markina-gallery"
            target.mkdir(mode=0o750)
            original = target.stat()
            real_lstat = Path.lstat
            real_stat = os.stat
            real_fstat = os.fstat
            real_fchmod = os.fchmod
            replaced = False

            def root_owned(info):
                return SimpleNamespace(st_mode=info.st_mode, st_uid=0, st_gid=0,
                                       st_dev=info.st_dev, st_ino=info.st_ino)

            def synthetic_stat(path, *args, **kwargs):
                return root_owned(real_stat(path, *args, **kwargs))

            def synthetic_fstat(descriptor):
                return root_owned(real_fstat(descriptor))

            def synthetic_lstat(path):
                return root_owned(real_lstat(path))

            def replace_after_chmod(descriptor, mode):
                nonlocal replaced
                real_fchmod(descriptor, mode)
                if not replaced:
                    moved = parent / "moved-original"
                    target.rename(moved)
                    target.mkdir(mode=0o750)
                    replaced = True

            output = io.StringIO()
            with (patch.object(support, "BACKUPS_DIR", target),
                  patch.object(support.Path, "lstat", new=synthetic_lstat),
                  patch.object(support.os, "stat", side_effect=synthetic_stat),
                  patch.object(support.os, "fstat", side_effect=synthetic_fstat),
                  patch.object(support.os, "fchmod", side_effect=replace_after_chmod) as chmod,
                  patch("sys.stdout", output)):
                host = support.LocalSupportHost()
                try:
                    host.repair_backup_directory_mode()
                except support.SupportError as error:
                    self.assertEqual(error.code, "support_backup_mode_unverified")
                else:
                    self.fail("path replacement after chmod was reported as verified")

            chmod.assert_called_once_with(unittest.mock.ANY, 0o700)
            self.assertTrue(replaced)
            self.assertEqual(stat.S_IMODE((parent / "moved-original").stat().st_mode), 0o700)
            self.assertNotEqual((parent / "moved-original").stat().st_ino, target.stat().st_ino)
            self.assertEqual(original.st_ino, (parent / "moved-original").stat().st_ino)
            self.assertEqual(output.getvalue(), "")


class SupportCoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.host = FakeHost()
        self.coordinator = support.SupportCoordinator(self.host)

    def inventory_fingerprint(self):
        return self.coordinator.inventory(SHA_MAIN, SHA_CONNECTION)[0]

    def prepared(self):
        fingerprint = self.inventory_fingerprint()
        receipt = self.coordinator.prepare(SHA_MAIN, SHA_CONNECTION, fingerprint)
        return fingerprint, receipt

    def test_inventory_fingerprint_binds_sha_and_connection_without_exposing_state(self):
        fingerprint, snapshot = self.coordinator.inventory(SHA_MAIN, SHA_CONNECTION)
        changed, _ = self.coordinator.inventory(SHA_MAIN, "5" * 64)
        self.assertEqual(len(fingerprint), 64)
        self.assertNotEqual(fingerprint, changed)
        self.assertIn("bridge", snapshot)
        self.assertNotIn("container_ids", snapshot)
        self.assertEqual(self.host.lock_count, 2)

    def test_inventory_fingerprint_binds_fixed_directory_readiness(self):
        self.host.state_directory_state = "creatable"
        self.host.state_directory_diagnostics = ["creatable"]
        first, snapshot = self.coordinator.inventory(SHA_MAIN, SHA_CONNECTION)
        self.assertEqual(snapshot["state_directory_state"], "creatable")
        self.assertEqual(snapshot["state_directory_diagnostics"], ["creatable"])
        self.assertEqual(snapshot["backup_directory_state"], "ready")
        self.host.backup_directory_state = "directory_invalid"
        self.host.backup_directory_diagnostics = ["target_owner_invalid"]
        second, _ = self.coordinator.inventory(SHA_MAIN, SHA_CONNECTION)
        self.assertNotEqual(first, second)

    def test_inventory_fingerprint_binds_diagnostic_reason(self):
        self.host.backup_directory_state = "directory_invalid"
        self.host.backup_directory_diagnostics = ["target_owner_invalid"]
        first, _ = self.coordinator.inventory(SHA_MAIN, SHA_CONNECTION)
        self.host.backup_directory_diagnostics = ["target_mode_invalid"]
        second, _ = self.coordinator.inventory(SHA_MAIN, SHA_CONNECTION)
        self.assertNotEqual(first, second)

    def test_repair_requires_exact_fingerprint_and_only_mode_diagnostic(self):
        self.host.backup_directory_state = "directory_invalid"
        self.host.backup_directory_diagnostics = ["target_mode_invalid"]
        fingerprint = self.inventory_fingerprint()

        with self.assertRaisesRegex(support.SupportError, "support_fingerprint_changed"):
            self.coordinator.repair_backup_directory_mode(SHA_MAIN, SHA_CONNECTION, "f" * 64)
        self.assertEqual(self.host.mode_repair_calls, 0)

        for directory_state, diagnostics in (
            ("creatable", ["creatable"]),
            ("ready", ["ready"]),
            ("directory_invalid", ["target_symlink"]),
            ("directory_invalid", ["target_type_invalid"]),
            ("directory_invalid", ["target_owner_invalid"]),
            ("directory_invalid", ["target_mode_invalid", "target_group_invalid"]),
            ("parent_invalid", ["parent_invalid"]),
            ("unavailable", ["unavailable"]),
        ):
            with self.subTest(directory_state=directory_state, diagnostics=diagnostics):
                self.host.backup_directory_state = directory_state
                self.host.backup_directory_diagnostics = diagnostics
                current = self.inventory_fingerprint()
                with self.assertRaisesRegex(support.SupportError, "support_backup_directory_invalid"):
                    self.coordinator.repair_backup_directory_mode(SHA_MAIN, SHA_CONNECTION, current)
                self.assertEqual(self.host.mode_repair_calls, 0)

        self.host.backup_directory_state = "directory_invalid"
        self.host.backup_directory_diagnostics = ["target_mode_invalid"]
        fingerprint = self.inventory_fingerprint()
        before = self.host.collect_snapshot(SHA_MAIN, SHA_CONNECTION)
        result = self.coordinator.repair_backup_directory_mode(SHA_MAIN, SHA_CONNECTION, fingerprint)
        self.assertIsNone(result)
        self.assertEqual(self.host.mode_repair_calls, 1)
        after = self.host.collect_snapshot(SHA_MAIN, SHA_CONNECTION)
        for field in ("host", "repository", "support_sha", "remote_main_sha", "connection_binding",
                      "origin_main_ref", "bridge", "wrapper", "state_directory_state",
                      "state_directory_diagnostics", "containers_sha256"):
            self.assertEqual(after[field], before[field])
        self.assertEqual(after["backup_directory_state"], "ready")
        self.assertEqual(after["backup_directory_diagnostics"], ["ready"])

    def test_repair_cli_success_emits_only_static_result_without_chaining(self):
        self.host.backup_directory_state = "directory_invalid"
        self.host.backup_directory_diagnostics = ["target_mode_invalid"]
        fingerprint = self.inventory_fingerprint()
        output = io.StringIO()
        with patch.object(support, "LocalSupportHost", return_value=self.host), patch("sys.stdout", output):
            result = support.main([
                "--mode", "repair-support-backups-mode", "--support-sha", SHA_MAIN,
                "--connection-binding", SHA_CONNECTION, "--approval-fingerprint", fingerprint,
            ])
        self.assertEqual(result, 0)
        self.assertEqual(output.getvalue(), "support_backup_mode_repair=success\n")
        self.assertEqual(self.host.mode_repair_calls, 1)
        self.assertEqual(self.host.candidates_loaded, 0)
        self.assertEqual(self.host.preserve_calls, 0)
        self.assertFalse(self.host.receipts)
        self.assertFalse(self.host.backups)
        self.assertNotIn("support_fingerprint=", output.getvalue())
        self.assertNotIn("support_receipt", output.getvalue())

    def test_repair_postcheck_failure_is_terminal_and_sanitized(self):
        self.host.backup_directory_state = "directory_invalid"
        self.host.backup_directory_diagnostics = ["target_mode_invalid"]
        self.host.fail_after_repair_snapshot = True
        fingerprint = self.inventory_fingerprint()
        output = io.StringIO()
        with patch.object(support, "LocalSupportHost", return_value=self.host), patch("sys.stdout", output):
            result = support.main([
                "--mode", "repair-support-backups-mode", "--support-sha", SHA_MAIN,
                "--connection-binding", SHA_CONNECTION, "--approval-fingerprint", fingerprint,
            ])
        self.assertEqual(result, 1)
        self.assertEqual(output.getvalue(), "support_error=support_backup_mode_unverified\n")
        self.assertEqual(self.host.mode_repair_calls, 1)
        self.assertEqual(self.host.backup_directory_state, "ready")
        self.assertNotIn("private", output.getvalue())
        self.assertNotIn("0777", output.getvalue())
        self.assertNotIn("1234", output.getvalue())
        self.assertNotIn("secret", output.getvalue())

    def test_prepare_rejects_unsafe_directory_before_fetch_or_any_persistence(self):
        for field, value, error in (
            ("state_directory_state", "parent_invalid", "support_state_directory_invalid"),
            ("backup_directory_state", "directory_invalid", "support_backup_directory_invalid"),
        ):
            with self.subTest(field=field):
                self.host = FakeHost()
                self.coordinator = support.SupportCoordinator(self.host)
                setattr(self.host, field, value)
                diagnostics_field = field.removesuffix("_state") + "_diagnostics"
                setattr(self.host, diagnostics_field, ["parent_invalid" if value == "parent_invalid" else "target_mode_invalid"])
                fingerprint = self.inventory_fingerprint()
                original = copy.deepcopy(self.host.contents)
                with self.assertRaisesRegex(support.SupportError, error):
                    self.coordinator.prepare(SHA_MAIN, SHA_CONNECTION, fingerprint)
                self.assertEqual(self.host.ref, SHA_OLD)
                self.assertEqual(self.host.contents, original)
                self.assertEqual(self.host.candidates_loaded, 0)
                self.assertEqual(self.host.preserve_calls, 0)
                self.assertEqual(self.host.mode_repair_calls, 0)
                self.assertFalse(self.host.receipts)
                self.assertFalse(self.host.backups)

    def test_cli_inventory_reports_only_static_storage_states(self):
        output = io.StringIO()
        self.host.state_directory_state = "creatable"
        self.host.state_directory_diagnostics = ["creatable"]
        self.host.backup_directory_state = "directory_invalid"
        self.host.backup_directory_diagnostics = ["target_owner_invalid", "target_mode_invalid"]
        with patch.object(support, "LocalSupportHost", return_value=self.host), patch("sys.stdout", output):
            result = support.main([
                "--mode", "support-inventory", "--support-sha", SHA_MAIN,
                "--connection-binding", SHA_CONNECTION,
            ])
        self.assertEqual(result, 0)
        self.assertIn("support_state_directory=creatable", output.getvalue())
        self.assertIn("support_state_directory_diagnostics=creatable", output.getvalue())
        self.assertIn("support_backup_directory=directory_invalid", output.getvalue())
        self.assertIn("support_backup_directory_diagnostics=target_owner_invalid,target_mode_invalid", output.getvalue())
        self.assertNotIn("/var/", output.getvalue())
        self.assertNotIn("st_uid", output.getvalue())
        self.assertNotIn("st_mode", output.getvalue())
        self.assertFalse(self.host.candidates_loaded)
        self.assertFalse(self.host.preserve_calls)
        self.assertEqual(self.host.mode_repair_calls, 0)
        self.assertFalse(self.host.receipts)
        self.assertFalse(self.host.backups)

    def test_cli_inventory_rejects_unknown_diagnostic_before_reporting_success(self):
        output = io.StringIO()
        self.host.backup_directory_diagnostics = ["/host/private/path"]
        with patch.object(support, "LocalSupportHost", return_value=self.host), patch("sys.stdout", output):
            result = support.main([
                "--mode", "support-inventory", "--support-sha", SHA_MAIN,
                "--connection-binding", SHA_CONNECTION,
            ])
        self.assertEqual(result, 1)
        self.assertEqual(output.getvalue(), "support_error=support_directory_diagnostics_invalid\n")

    def test_cli_restore_inventory_reports_only_static_storage_states(self):
        _, receipt = self.prepared()
        output = io.StringIO()
        backups_before = copy.deepcopy(self.host.backups)
        receipts_before = copy.deepcopy(self.host.receipts)
        with patch.object(support, "LocalSupportHost", return_value=self.host), patch("sys.stdout", output):
            result = support.main([
                "--mode", "restore-support-inventory", "--support-sha", SHA_MAIN,
                "--connection-binding", SHA_CONNECTION, "--receipt-sha256", receipt,
            ])
        self.assertEqual(result, 0)
        self.assertIn("support_state_directory=ready", output.getvalue())
        self.assertIn("support_state_directory_diagnostics=ready", output.getvalue())
        self.assertIn("support_backup_directory=ready", output.getvalue())
        self.assertIn("support_backup_directory_diagnostics=ready", output.getvalue())
        self.assertNotIn("/var/", output.getvalue())
        self.assertNotIn("st_uid", output.getvalue())
        self.assertNotIn("st_mode", output.getvalue())
        self.assertEqual(self.host.backups, backups_before)
        self.assertEqual(self.host.receipts, receipts_before)

    def test_restore_rejects_unsafe_directory_before_new_persistence(self):
        _, receipt = self.prepared()
        self.host.backup_directory_state = "directory_invalid"
        fingerprint, _ = self.coordinator.restore_inventory(SHA_MAIN, SHA_CONNECTION, receipt)
        contents_before = copy.deepcopy(self.host.contents)
        backups_before = copy.deepcopy(self.host.backups)
        receipts_before = copy.deepcopy(self.host.receipts)
        preserve_calls_before = self.host.preserve_calls

        with self.assertRaisesRegex(support.SupportError, "support_backup_directory_invalid"):
            self.coordinator.restore(SHA_MAIN, SHA_CONNECTION, fingerprint, receipt)

        self.assertEqual(self.host.contents, contents_before)
        self.assertEqual(self.host.ref, SHA_MAIN)
        self.assertEqual(self.host.backups, backups_before)
        self.assertEqual(self.host.receipts, receipts_before)
        self.assertEqual(self.host.preserve_calls, preserve_calls_before)

    def test_prepare_requires_exact_preflight_fingerprint(self):
        before = copy.deepcopy(self.host.contents)
        with self.assertRaisesRegex(support.SupportError, "support_fingerprint_changed"):
            self.coordinator.prepare(SHA_MAIN, SHA_CONNECTION, "f" * 64)
        self.assertEqual(self.host.ref, SHA_OLD)
        self.assertEqual(self.host.contents, before)
        self.assertFalse(self.host.backups)

    def test_prepare_updates_only_fixed_targets_and_returns_receipt_digest(self):
        fingerprint, receipt = self.prepared()
        self.assertEqual(self.host.ref, SHA_MAIN)
        self.assertEqual(self.host.contents["bridge"], b"candidate-bridge")
        self.assertEqual(self.host.contents["wrapper"], b"candidate-wrapper")
        self.assertEqual(len(receipt), 64)
        complete = self.host.read_receipt(receipt)
        self.assertEqual(complete["kind"], "preparation-complete")
        self.assertEqual(complete["status"], "complete")
        intent = self.host.read_receipt(complete["intent_sha256"])
        self.assertEqual(intent["support_fingerprint"], fingerprint)

    def test_prepare_accepts_absent_baseline_and_records_absence(self):
        self.host.ref = None
        self.host.contents = {"bridge": None, "wrapper": None}
        fingerprint, receipt = self.prepared()
        _complete, intent = self.host.read_preparation(receipt)
        self.assertIsNone(intent["snapshot"]["origin_main_ref"])
        self.assertIsNone(intent["backup_names"]["bridge"])
        self.assertIsNone(intent["backup_names"]["wrapper"])
        self.assertEqual(self.host.ref, SHA_MAIN)
        self.assertEqual(len(fingerprint), 64)

    def test_prepare_compensates_absent_baseline_without_leaving_candidates(self):
        self.host.ref = None
        self.host.contents = {"bridge": None, "wrapper": None}
        fingerprint = self.inventory_fingerprint()
        self.host.failpoint = "after_prepare_wrapper"
        with self.assertRaisesRegex(support.SupportError, "support_preparation_failed_rolled_back"):
            self.coordinator.prepare(SHA_MAIN, SHA_CONNECTION, fingerprint)
        self.assertIsNone(self.host.ref)
        self.assertEqual(self.host.contents, {"bridge": None, "wrapper": None})
        self.assertTrue(self.host.receipts)

    def test_prepare_rejects_missing_or_nonancestor_baseline_object(self):
        self.host.old_commit_exists = False
        with self.assertRaisesRegex(support.SupportError, "support_previous_ref_object_missing"):
            self.coordinator.prepare(SHA_MAIN, SHA_CONNECTION, self.inventory_fingerprint())
        self.assertEqual(self.host.ref, SHA_OLD)
        self.assertFalse(self.host.backups)
        self.host.old_commit_exists = True
        self.host.ancestor = False
        with self.assertRaisesRegex(support.SupportError, "support_previous_ref_not_ancestor"):
            self.coordinator.prepare(SHA_MAIN, SHA_CONNECTION, self.inventory_fingerprint())
        self.assertEqual(self.host.ref, SHA_OLD)
        self.assertFalse(self.host.backups)

    def test_prepare_compensates_each_mutation_boundary_and_post_swap_failure(self):
        for failure in ("after_ref", "after_prepare_bridge", "after_prepare_wrapper", "post_prepare"):
            with self.subTest(failure=failure):
                self.host = FakeHost()
                self.coordinator = support.SupportCoordinator(self.host)
                fingerprint = self.inventory_fingerprint()
                self.host.failpoint = failure
                with self.assertRaisesRegex(support.SupportError, "support_preparation_failed_rolled_back"):
                    self.coordinator.prepare(SHA_MAIN, SHA_CONNECTION, fingerprint)
                self.assertEqual(self.host.ref, SHA_OLD)
                self.assertEqual(self.host.contents, {"bridge": b"old-bridge", "wrapper": b"old-wrapper"})

    def test_prepare_preserves_unexpected_state_when_compensation_cannot_be_proved(self):
        fingerprint = self.inventory_fingerprint()
        self.host.failpoint = "after_prepare_wrapper"
        self.host.unknown_on_failure = "bridge"
        with self.assertRaisesRegex(support.SupportError, "support_preparation_rollback_unverified"):
            self.coordinator.prepare(SHA_MAIN, SHA_CONNECTION, fingerprint)
        self.assertEqual(self.host.ref, SHA_MAIN)
        self.assertEqual(self.host.contents["bridge"], b"unexpected-external-state")
        self.assertEqual(self.host.contents["wrapper"], b"old-wrapper")
        self.assertTrue(self.host.backups)

    def test_restore_inventory_and_restore_return_exact_previous_state(self):
        _, receipt = self.prepared()
        fingerprint, view = self.coordinator.restore_inventory(SHA_MAIN, SHA_CONNECTION, receipt)
        self.assertEqual(fingerprint, support._digest(view))
        restored_receipt = self.coordinator.restore(SHA_MAIN, SHA_CONNECTION, fingerprint, receipt)
        self.assertEqual(self.host.ref, SHA_OLD)
        self.assertEqual(self.host.contents, {"bridge": b"old-bridge", "wrapper": b"old-wrapper"})
        self.assertEqual(self.host.containers, SHA_CONTAINERS)
        self.assertEqual(self.host.read_receipt(restored_receipt)["kind"], "restoration-complete")

    def test_restore_returns_to_absent_baseline(self):
        self.host.ref = None
        self.host.contents = {"bridge": None, "wrapper": None}
        _, receipt = self.prepared()
        fingerprint, _ = self.coordinator.restore_inventory(SHA_MAIN, SHA_CONNECTION, receipt)
        self.coordinator.restore(SHA_MAIN, SHA_CONNECTION, fingerprint, receipt)
        self.assertIsNone(self.host.ref)
        self.assertEqual(self.host.contents, {"bridge": None, "wrapper": None})
        self.assertEqual(self.host.containers, SHA_CONTAINERS)

    def test_restore_inventory_rejects_missing_previous_ref_object(self):
        _, receipt = self.prepared()
        self.host.old_commit_exists = False
        with self.assertRaisesRegex(support.SupportError, "support_previous_ref_object_missing"):
            self.coordinator.restore_inventory(SHA_MAIN, SHA_CONNECTION, receipt)
        self.assertEqual(self.host.ref, SHA_MAIN)
        self.assertEqual(self.host.contents,
                         {"bridge": b"candidate-bridge", "wrapper": b"candidate-wrapper"})

    def test_restore_rejects_missing_previous_ref_object_before_preserving_or_mutating(self):
        _, receipt = self.prepared()
        fingerprint, _ = self.coordinator.restore_inventory(SHA_MAIN, SHA_CONNECTION, receipt)
        prior_backups = copy.deepcopy(self.host.backups)
        self.host.old_commit_exists = False
        with self.assertRaisesRegex(support.SupportError, "support_previous_ref_object_missing"):
            self.coordinator.restore(SHA_MAIN, SHA_CONNECTION, fingerprint, receipt)
        self.assertEqual(self.host.ref, SHA_MAIN)
        self.assertEqual(self.host.contents,
                         {"bridge": b"candidate-bridge", "wrapper": b"candidate-wrapper"})
        self.assertEqual(self.host.backups, prior_backups)

    def test_restore_divergent_state_or_fingerprint_aborts_before_backup(self):
        _, receipt = self.prepared()
        fingerprint, _ = self.coordinator.restore_inventory(SHA_MAIN, SHA_CONNECTION, receipt)
        self.host.contents["bridge"] = b"unexpected"
        before = copy.deepcopy(self.host.backups)
        with self.assertRaisesRegex(support.SupportError, "support_prepared_state_changed"):
            self.coordinator.restore(SHA_MAIN, SHA_CONNECTION, fingerprint, receipt)
        self.assertEqual(self.host.backups, before)

    def test_restore_rejects_invalid_receipt_and_corrupt_backup(self):
        with self.assertRaisesRegex(support.SupportError, "support_receipt_missing_or_ambiguous"):
            self.coordinator.restore_inventory(SHA_MAIN, SHA_CONNECTION, "f" * 64)
        _, receipt = self.prepared()
        _complete, intent = self.host.read_preparation(receipt)
        filename = intent["backup_names"]["bridge"]
        self.host.backups[filename] = b"tampered"
        with self.assertRaisesRegex(support.SupportError, "support_preparation_backup_invalid"):
            self.host.read_preparation(receipt)

    def test_restore_compensates_each_mutation_boundary_and_post_restore_failure(self):
        for failure in ("after_restore_wrapper", "after_restore_bridge", "after_ref", "post_restore"):
            with self.subTest(failure=failure):
                self.host = FakeHost()
                self.coordinator = support.SupportCoordinator(self.host)
                _, receipt = self.prepared()
                fingerprint, _ = self.coordinator.restore_inventory(SHA_MAIN, SHA_CONNECTION, receipt)
                self.host.failpoint = failure
                with self.assertRaisesRegex(support.SupportError, "support_restore_failed_rolled_back"):
                    self.coordinator.restore(SHA_MAIN, SHA_CONNECTION, fingerprint, receipt)
                self.assertEqual(self.host.ref, SHA_MAIN)
                self.assertEqual(self.host.contents,
                                 {"bridge": b"candidate-bridge", "wrapper": b"candidate-wrapper"})

    def test_restore_preserves_unknown_target_when_compensation_fails(self):
        _, receipt = self.prepared()
        fingerprint, _ = self.coordinator.restore_inventory(SHA_MAIN, SHA_CONNECTION, receipt)
        self.host.failpoint = "after_restore_bridge"
        self.host.unknown_on_failure = "wrapper"
        with self.assertRaisesRegex(support.SupportError, "support_restore_fallback_unverified"):
            self.coordinator.restore(SHA_MAIN, SHA_CONNECTION, fingerprint, receipt)
        self.assertEqual(self.host.contents["wrapper"], b"unexpected-external-state")
        self.assertTrue(self.host.backups)

    def test_container_inspect_fields_are_type_checked_before_pattern_operations(self):
        container_id = "a" * 64
        record = {
            "Id": container_id,
            "Image": f"sha256:{'b' * 64}",
            "State": {"Running": True, "Status": "running", "StartedAt": "2026-11-23T00:00:00Z",
                      "Health": {"Status": "healthy"}},
        }
        malformed_records = (
            ("Id", lambda item: item.update({"Id": None})),
            ("Image", lambda item: item.update({"Image": {"private": "value"}})),
            ("State.Status", lambda item: item["State"].update({"Status": []})),
            ("State.StartedAt", lambda item: item["State"].update({"StartedAt": ["private"]})),
        )

        for field, mutate in malformed_records:
            with self.subTest(field=field):
                candidate = copy.deepcopy(record)
                mutate(candidate)
                host = support.LocalSupportHost()
                ps = subprocess.CompletedProcess(["docker", "ps"], 0, f"{container_id}\n".encode(), b"")
                inspect = subprocess.CompletedProcess(
                    ["docker", "inspect"], 0, json.dumps([candidate]).encode(), b"")
                with (
                    patch.object(host, "_run", side_effect=[ps, inspect]),
                    self.assertRaises(support.SupportError) as caught,
                ):
                    host._container_digest()
                self.assertEqual(caught.exception.code, "support_container_inventory_invalid")
                self.assertNotIn("private", str(caught.exception))

    def test_malformed_container_fields_emit_sanitized_error_without_fingerprint(self):
        container_id = "a" * 64
        record = {
            "Id": None,
            "Image": f"sha256:{'b' * 64}",
            "State": {"Running": True, "Status": "running", "StartedAt": "2026-11-23T00:00:00Z",
                      "Health": {"Status": "healthy"}},
        }
        ps = subprocess.CompletedProcess(["docker", "ps"], 0, f"{container_id}\n".encode(), b"")
        inspect = subprocess.CompletedProcess(
            ["docker", "inspect"], 0, json.dumps([record]).encode(), b"")
        output = io.StringIO()
        with (
            patch.object(support.LocalSupportHost, "lock", return_value=contextlib.nullcontext()),
            patch.object(support.LocalSupportHost, "_assert_host_repository", return_value="fixed-repository"),
            patch.object(support.LocalSupportHost, "_remote_main_sha", return_value=SHA_MAIN),
            patch.object(support.LocalSupportHost, "_ref_sha", return_value=SHA_OLD),
            patch.object(support.LocalSupportHost, "target_state", return_value={"present": False}),
            patch.object(support.LocalSupportHost, "_run", side_effect=[ps, inspect]),
            patch("sys.stdout", output),
        ):
            result = support.main([
                "--mode", "support-inventory",
                "--support-sha", SHA_MAIN,
                "--connection-binding", SHA_CONNECTION,
            ])

        self.assertEqual(result, 1)
        self.assertEqual(output.getvalue().strip(), "support_error=support_container_inventory_invalid")
        self.assertNotIn("support_fingerprint=", output.getvalue())
        self.assertNotIn(container_id, output.getvalue())

    def test_container_digest_reads_completed_process_stdout(self):
        container_id = "a" * 64
        record = {
            "Id": container_id,
            "Image": f"sha256:{'b' * 64}",
            "State": {"Running": True, "Status": "running", "StartedAt": "2026-11-23T00:00:00Z"},
        }
        ps = subprocess.CompletedProcess(["docker", "ps"], 0, f"{container_id}\n".encode(), b"")
        inspect = subprocess.CompletedProcess(["docker", "inspect"], 0, json.dumps([record]).encode(), b"")
        host = support.LocalSupportHost()
        with patch.object(host, "_run", side_effect=[ps, inspect]):
            digest = host._container_digest()
        self.assertEqual(len(digest), 64)

    def test_cli_errors_are_static_and_do_not_echo_untrusted_argument(self):
        output = io.StringIO()
        with patch("sys.stdout", output):
            result = support.main(["--mode", "support-inventory", "--support-sha", "private-input",
                                   "--connection-binding", SHA_CONNECTION])
        self.assertEqual(result, 1)
        self.assertEqual(output.getvalue().strip(), "support_error=support_sha_invalid")
        self.assertNotIn("private-input", output.getvalue())

    def test_cli_classifies_allowlisted_unhandled_errors_without_exposing_details(self):
        cases = (
            (TypeError("private helper path"), "support_internal_type_error"),
            (PermissionError("private filesystem path"), "support_internal_io_error"),
            (subprocess.CalledProcessError(1, "private-command"), "support_internal_command_error"),
            (KeyError("private field"), "support_internal_lookup_error"),
        )
        for error, expected in cases:
            output = io.StringIO()
            with self.subTest(expected=expected), patch.object(
                    support.SupportCoordinator, "inventory", side_effect=error), patch("sys.stdout", output):
                result = support.main(["--mode", "support-inventory", "--support-sha", SHA_MAIN,
                                       "--connection-binding", SHA_CONNECTION])
            self.assertEqual(result, 1)
            self.assertEqual(output.getvalue().strip(), f"support_error={expected}")
            self.assertNotIn("private", output.getvalue())
            self.assertNotIn("Traceback", output.getvalue())
            self.assertNotIn("support_fingerprint=", output.getvalue())

    def test_cli_reports_only_static_backup_retirement_layout_codes(self):
        error_codes = (
            *support.BACKUP_RETIREMENT_UNEXPECTED_ROOT_CODES.values(),
            "backup_retirement_unexpected_config_entry",
        )
        for error_code in error_codes:
            output = io.StringIO()
            with self.subTest(error_code=error_code), patch.object(
                    support.SupportCoordinator, "backup_retirement_inventory",
                    side_effect=support.SupportError(error_code),
            ), patch("sys.stdout", output):
                result = support.main([
                    "--mode", "backup-retirement-inventory", "--support-sha", SHA_MAIN,
                    "--connection-binding", SHA_CONNECTION,
                ])
            self.assertEqual(result, 1)
            self.assertEqual(output.getvalue().strip(), f"support_error={error_code}")
            self.assertNotIn("PRIVATE_SENTINEL", output.getvalue())
            self.assertNotIn("support_fingerprint=", output.getvalue())

    def test_cli_keeps_unknown_unhandled_errors_generic(self):
        class UnlistedFailure(Exception):
            pass

        output = io.StringIO()
        with patch.object(support.SupportCoordinator, "inventory",
                          side_effect=UnlistedFailure("private diagnostic")), patch("sys.stdout", output):
            result = support.main(["--mode", "support-inventory", "--support-sha", SHA_MAIN,
                                   "--connection-binding", SHA_CONNECTION])
        self.assertEqual(result, 1)
        self.assertEqual(output.getvalue().strip(), "support_error=support_internal_error")
        self.assertNotIn("private diagnostic", output.getvalue())
        self.assertNotIn("UnlistedFailure", output.getvalue())
        self.assertNotIn("Traceback", output.getvalue())
        self.assertNotIn("support_fingerprint=", output.getvalue())

    def test_cli_rejects_unlisted_operation_without_echoing_it(self):
        output = io.StringIO()
        with patch("sys.stdout", output):
            result = support.main(["--mode", "private-operation", "--support-sha", SHA_MAIN,
                                   "--connection-binding", SHA_CONNECTION])
        self.assertEqual(result, 1)
        self.assertEqual(output.getvalue().strip(), "support_error=support_arguments_invalid")
        self.assertNotIn("private-operation", output.getvalue())

    def test_cli_rejects_arguments_outside_each_mode_before_host_access(self):
        invalid_mode_arguments = (
            ("support-inventory", "--approval-fingerprint", SHA_CONNECTION),
            ("support-inventory", "--receipt-sha256", SHA_CONNECTION),
            ("prepare-support",),
            ("prepare-support", "--approval-fingerprint", SHA_CONNECTION,
             "--receipt-sha256", SHA_CONNECTION),
            ("repair-support-backups-mode",),
            ("repair-support-backups-mode", "--approval-fingerprint", SHA_CONNECTION,
             "--receipt-sha256", SHA_CONNECTION),
            ("repair-support-backups-mode", "--approval-fingerprint", SHA_CONNECTION,
             "--path", "private-path"),
            ("restore-support-inventory",),
            ("restore-support-inventory", "--receipt-sha256", SHA_CONNECTION,
             "--approval-fingerprint", SHA_CONNECTION),
            ("restore-support", "--approval-fingerprint", SHA_CONNECTION),
            ("restore-support", "--receipt-sha256", SHA_CONNECTION),
        )
        with patch.object(support, "LocalSupportHost", side_effect=AssertionError("host access must not occur")):
            for mode_args in invalid_mode_arguments:
                mode, *extra = mode_args
                output = io.StringIO()
                with self.subTest(mode_args=mode_args), patch("sys.stdout", output):
                    result = support.main(["--mode", mode, "--support-sha", SHA_MAIN,
                                           "--connection-binding", SHA_CONNECTION, *extra])
                self.assertEqual(result, 1)
                self.assertEqual(output.getvalue().strip(), "support_error=support_arguments_invalid")

    def test_bridge_allowlist_check_uses_only_the_fixed_denied_command(self):
        denied = subprocess.CompletedProcess([], 2, b"", b"arguments_invalid")
        with patch.object(support.subprocess, "run", return_value=denied) as run:
            support.LocalSupportHost._validate_bridge_allowlist(b"candidate", SHA_MAIN)
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0][-8:], ["--sha", SHA_MAIN, "compose", "--", "exec", "-T", "api", "sh"])

    def test_bridge_allowlist_check_rejects_a_command_that_runs(self):
        accepted = subprocess.CompletedProcess([], 0, b"uid=0(root)", b"")
        with patch.object(support.subprocess, "run", return_value=accepted), \
                self.assertRaisesRegex(support.SupportError, "support_bridge_arbitrary_command_accepted"):
            support.LocalSupportHost._validate_bridge_allowlist(b"candidate", SHA_MAIN)

    def test_installed_bridge_smoke_uses_fixed_inventory_and_denied_command(self):
        successful_inventory = subprocess.CompletedProcess([], 0, b"", b"")
        denied_command = subprocess.CompletedProcess([], 2, b"", b"arguments_invalid")
        host = support.LocalSupportHost()
        with patch.object(support.subprocess, "run", side_effect=(successful_inventory, denied_command)) as run, \
                patch.dict(support.TARGET_PATHS, {"wrapper": SimpleNamespace(read_bytes=lambda: b"wrapper")}), \
                patch.object(support.LocalSupportHost, "_validate_wrapper_content") as validate_wrapper:
            host._smoke_installed(SHA_MAIN)
        self.assertEqual(run.call_count, 2)
        first = run.call_args_list[0].args[0]
        second = run.call_args_list[1].args[0]
        self.assertEqual(first[0:4], ["sudo", "-n", "/usr/bin/python3.10", "-B"])
        self.assertEqual(first[-5:], ["--mode", "inventory", "--sha", SHA_MAIN, "hashes"])
        self.assertEqual(second[-8:], ["--sha", SHA_MAIN, "compose", "--", "exec", "-T", "api", "sh"])
        self.assertTrue(all(call.kwargs.get("capture_output") for call in run.call_args_list))
        validate_wrapper.assert_called_once_with(b"wrapper")

    def test_installed_bridge_smoke_rejects_arbitrary_command_execution(self):
        successful_inventory = subprocess.CompletedProcess([], 0, b"", b"")
        accepted_command = subprocess.CompletedProcess([], 0, b"uid=0(root)", b"")
        with patch.object(support.subprocess, "run", side_effect=(successful_inventory, accepted_command)), \
                self.assertRaisesRegex(support.SupportError, "support_bridge_arbitrary_command_accepted"):
            support.LocalSupportHost()._smoke_installed(SHA_MAIN)

    def test_wrapper_candidate_allowlist_smoke_runs_as_unprivileged_user(self):
        syntax = subprocess.CompletedProcess([], 0, b"", b"")
        denied = subprocess.CompletedProcess([], 1, b"", b"command_not_allowed")
        with patch.object(support.LocalSupportHost, "_run", return_value=syntax), \
                patch.object(support.subprocess, "run", return_value=denied) as run:
            support.LocalSupportHost._validate_wrapper_content(b"candidate")
        self.assertEqual(run.call_args.args[0], [
            "sudo", "-n", "-H", "-u", "ubuntu", "env", "SSH_ORIGINAL_COMMAND=id", "bash", "-s",
        ])

    def test_backup_directory_requires_root_only_permissions(self):
        class FakePath:
            def __init__(self, mode: int):
                self.parent = SimpleNamespace(lstat=lambda: SimpleNamespace(
                    st_mode=stat.S_IFDIR | 0o755, st_uid=0, st_gid=0,
                ))
                self._info = SimpleNamespace(st_mode=stat.S_IFDIR | mode, st_uid=0, st_gid=0)

            def lstat(self):
                return self._info

        with patch.object(support, "BACKUPS_DIR", FakePath(0o700)):
            self.assertEqual(support.LocalSupportHost.backup_directory_state(), "ready")
            support.LocalSupportHost._ensure_backups_directory(create=False)
        with patch.object(support, "BACKUPS_DIR", FakePath(0o750)), \
                self.assertRaisesRegex(support.SupportError, "support_backup_directory_invalid"):
            self.assertEqual(support.LocalSupportHost.backup_directory_state(), "directory_invalid")
            support.LocalSupportHost._ensure_backups_directory(create=False)

    def test_backup_directory_creation_revalidates_after_mkdir(self):
        class FakePath:
            def __init__(self):
                self.mode = None
                self.created_mode = None
                self.parent = SimpleNamespace(lstat=lambda: SimpleNamespace(
                    st_mode=stat.S_IFDIR | 0o755, st_uid=0, st_gid=0,
                ))

            def lstat(self):
                if self.mode is None:
                    raise FileNotFoundError
                return SimpleNamespace(st_mode=stat.S_IFDIR | self.mode, st_uid=0, st_gid=0)

            def mkdir(self, *, mode):
                self.created_mode = mode
                self.mode = mode

        path = FakePath()
        with patch.object(support, "BACKUPS_DIR", path):
            self.assertEqual(support.LocalSupportHost.backup_directory_state(), "creatable")
            support.LocalSupportHost._ensure_backups_directory()
            self.assertEqual(path.created_mode, 0o700)
            self.assertEqual(support.LocalSupportHost.backup_directory_state(), "ready")


class SupportGitFetchTests(unittest.TestCase):
    @staticmethod
    def git(args: list[str], cwd: Path | None = None) -> str:
        result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise AssertionError("synthetic_git_fixture_failed")
        return result.stdout.strip()

    def test_object_fetch_preserves_missing_stale_or_diverged_tracking_refs(self):
        for ref_state in ("behind", "missing", "diverged"):
            with self.subTest(ref_state=ref_state), tempfile.TemporaryDirectory(prefix="pyp-support-fetch-") as directory:
                root = Path(directory)
                remote = root / "remote.git"
                seed = root / "seed"
                client = root / "client"
                self.git(["git", "init", "--bare", "-b", "main", str(remote)])
                self.git(["git", "init", "-b", "main", str(seed)])
                self.git(["git", "config", "user.name", "Fixture"], cwd=seed)
                self.git(["git", "config", "user.email", "fixture@example.invalid"], cwd=seed)
                (seed / "file.txt").write_text("one\n", encoding="utf-8")
                self.git(["git", "add", "file.txt"], cwd=seed)
                self.git(["git", "commit", "-m", "one"], cwd=seed)
                self.git(["git", "remote", "add", "origin", str(remote)], cwd=seed)
                self.git(["git", "push", "-u", "origin", "main"], cwd=seed)
                self.git(["git", "clone", str(remote), str(client)])
                self.git(["git", "config", "user.name", "Fixture"], cwd=client)
                self.git(["git", "config", "user.email", "fixture@example.invalid"], cwd=client)
                (seed / "file.txt").write_text("two\n", encoding="utf-8")
                self.git(["git", "commit", "-am", "two"], cwd=seed)
                target = self.git(["git", "rev-parse", "HEAD"], cwd=seed)
                self.git(["git", "push", "origin", "main"], cwd=seed)
                if ref_state == "missing":
                    self.git(["git", "update-ref", "-d", "refs/remotes/origin/main"], cwd=client)
                elif ref_state == "diverged":
                    first = self.git(["git", "rev-parse", "refs/remotes/origin/main"], cwd=client)
                    tree = self.git(["git", "rev-parse", f"{first}^{{tree}}"], cwd=client)
                    local_only = self.git(
                        ["git", "commit-tree", tree, "-p", first, "-m", "local-only"], cwd=client,
                    )
                    self.git(["git", "update-ref", "refs/remotes/origin/main", local_only], cwd=client)
                refs_before = self.git(["git", "for-each-ref", "--format=%(refname) %(objectname)"], cwd=client)
                fetch_head = client / ".git" / "FETCH_HEAD"
                fetch_head_before = fetch_head.read_bytes() if fetch_head.exists() else None
                self.git([
                    "git", "fetch", "--no-tags", "--no-write-fetch-head", "--refmap=", "origin", "refs/heads/main",
                ], cwd=client)
                refs_after = self.git(["git", "for-each-ref", "--format=%(refname) %(objectname)"], cwd=client)
                fetch_head_after = fetch_head.read_bytes() if fetch_head.exists() else None
                self.assertEqual(refs_after, refs_before)
                self.assertEqual(fetch_head_after, fetch_head_before)
                self.git(["git", "cat-file", "-e", f"{target}^{{commit}}"], cwd=client)


class SupportReceiptStorageTests(unittest.TestCase):
    @staticmethod
    def write_receipt(directory: Path, operation_id: str) -> tuple[dict, str]:
        payload = {
            "schema": "pyp-app-preflight-support-v1",
            "kind": "preparation-complete",
            "operation_id": operation_id,
            "status": "complete",
        }
        content = support._canonical_json(payload) + b"\n"
        (directory / f"preflight-support-preparation-complete-{operation_id}.json").write_bytes(content)
        return payload, hashlib.sha256(content).hexdigest()

    def test_receipt_reader_ignores_existing_bridge_state_files(self):
        with tempfile.TemporaryDirectory(prefix="pyp-support-receipt-") as directory:
            root = Path(directory)
            (root / "bridge-snapshot.json").write_text("existing bridge state", encoding="utf-8")
            payload, digest = self.write_receipt(root, "a" * 32)
            with patch.object(support, "STATE_DIR", root), \
                    patch.object(support.LocalSupportHost, "_assert_directory", staticmethod(lambda *a, **k: None)), \
                    patch.object(support.LocalSupportHost, "_assert_file", staticmethod(lambda *a, **k: None)):
                self.assertEqual(support.LocalSupportHost().read_receipt(digest), payload)

    def test_receipt_reader_rejects_support_staging_and_ambiguous_digest(self):
        with tempfile.TemporaryDirectory(prefix="pyp-support-receipt-") as directory:
            root = Path(directory)
            _payload, digest = self.write_receipt(root, "a" * 32)
            with patch.object(support, "STATE_DIR", root), \
                    patch.object(support.LocalSupportHost, "_assert_directory", staticmethod(lambda *a, **k: None)), \
                    patch.object(support.LocalSupportHost, "_assert_file", staticmethod(lambda *a, **k: None)):
                staging = root / f".preflight-support-preparation-complete-{'b' * 32}.json.new"
                staging.write_text("incomplete", encoding="utf-8")
                with self.assertRaisesRegex(support.SupportError, "support_receipt_invalid"):
                    support.LocalSupportHost().read_receipt(digest)
                staging.unlink()
                (root / f"preflight-support-preparation-complete-{'c' * 32}.json").write_bytes(
                    (root / f"preflight-support-preparation-complete-{'a' * 32}.json").read_bytes()
                )
                with self.assertRaisesRegex(support.SupportError, "support_receipt_missing_or_ambiguous"):
                    support.LocalSupportHost().read_receipt(digest)


class FakeBackupRetirementHost:
    def __init__(self):
        self.snapshot = {
            "host": support.EXPECTED_HOST,
            "repository": support.REPOSITORY,
            "support_sha": SHA_MAIN,
            "remote_main_sha": SHA_MAIN,
            "connection_binding": SHA_CONNECTION,
            "checkout_clean": True,
            "support_state_directory": "ready",
            "support_receipt_directory": "ready",
            "runtime": {"present": True, "entries": [], "nested_mounts": []},
            "config": {"present": True, "entries": [], "nested_mounts": []},
            "state": {"present": True, "entries": [], "nested_mounts": []},
            "state_summary": {
                "encrypted_artifacts": 0, "partial_artifacts": 0,
                "catalog_files": 0, "files": 0, "bytes": 0,
            },
            "units": {
                "pyp-platform-backup.service": {
                    "file": "present", "load": "loaded", "active": "inactive",
                    "enabled": "static", "fragment": str(support.BACKUP_SYSTEMD_DIR / "pyp-platform-backup.service"),
                },
                "pyp-platform-backup.timer": {
                    "file": "present", "load": "loaded", "active": "inactive",
                    "enabled": "disabled", "fragment": str(support.BACKUP_SYSTEMD_DIR / "pyp-platform-backup.timer"),
                },
            },
            "picker_config": {"present": True},
            "picker_mount": "absent",
            "picker_mount_details": [],
            "picker_witnesses": {
                "registered": True, "fingerprint": SHA_CONTAINERS,
                "inventory_count": 2, "registered_count": 2,
                "active_count": 2, "verified_count": 2,
            },
            "picker_free_recovery": {
                "fingerprint": "5" * 64, "schema_status": "verified", "interrupted_sha": SHA_OLD,
                "picker_free": True, "recipe_sha256": "6" * 64, "receipt_sha256": "7" * 64,
                "runtime_base": "8" * 64, "runtime_manifest_sha256": "9" * 64,
                "runtime_pointer_sha256": "a" * 64, "active_ids": ["b" * 64, "c" * 64],
                "services": {
                    "api": {"phase": "healthy", "container_id": "b" * 64,
                            "image_id": f"sha256:{'c' * 64}", "health": "healthy", "running": True,
                            "picker_bind_removed": True},
                    "web": {"phase": "healthy", "container_id": "c" * 64,
                            "image_id": f"sha256:{'d' * 64}", "health": "healthy", "running": True,
                            "picker_bind_removed": True},
                },
            },
            "containers_sha256": SHA_CONTAINERS,
            "health": {name: "healthy" for name in support.PUBLIC_HEALTH_URLS},
            "incomplete_install": False,
        }
        self.receipts = []
        self.removal_calls = 0
        self.partial = False
        self.change_containers = False

    @contextlib.contextmanager
    def lock(self):
        yield

    def collect_backup_retirement_snapshot(self, sha: str, connection: str):
        if sha != SHA_MAIN or connection != SHA_CONNECTION:
            raise support.SupportError("support_identity_invalid")
        return copy.deepcopy(self.snapshot)

    def create_receipt(self, payload: dict) -> str:
        self.receipts.append(copy.deepcopy(payload))
        return hashlib.sha256(support._canonical_json(payload)).hexdigest()

    def remove_backup_retirement_targets(self):
        self.removal_calls += 1
        if self.partial:
            self.snapshot["config"] = {"present": False, "entries": [], "nested_mounts": []}
            raise support.SupportError("backup_retirement_partial")
        for name in ("runtime", "config", "state"):
            self.snapshot[name] = {"present": False, "entries": [], "nested_mounts": []}
        self.snapshot["picker_config"] = {"present": False}
        self.snapshot["units"] = {
            name: {"file": "absent", "load": "not-found", "active": "inactive",
                   "enabled": "not-found", "fragment": ""}
            for name in support.BACKUP_UNITS
        }
        if self.change_containers:
            self.snapshot["containers_sha256"] = "5" * 64


class BackupRuntimeRetirementTests(unittest.TestCase):
    def test_retirement_bridge_modes_match_the_real_readonly_parser(self):
        for operation in ("handoff-witness-inventory", "handoff-recovery-inventory"):
            with self.subTest(operation=operation):
                host = support.LocalSupportHost()
                observed = []
                def command(args, expected_operation=operation, observations=observed, **kwargs):
                    if args[:2] == ["git", "hash-object"]:
                        return subprocess.CompletedProcess(args, 0, (SHA_MAIN + "\n").encode(), b"")
                    parsed = bridge._parse_args(args[1:])
                    self.assertIn(parsed.mode, ("inventory", "rollback-inventory"))
                    self.assertEqual(parsed.operation, expected_operation)
                    observations.append(parsed)
                    return subprocess.CompletedProcess(args, 0, b"synthetic-output", b"")
                with (patch.object(host, "_assert_file"),
                      patch.object(host, "_git", return_value=(0, SHA_MAIN.encode())),
                      patch.object(host, "_run", side_effect=command)):
                    output = host._retirement_bridge_inventory(SHA_MAIN, operation, "synthetic_failure")
                self.assertEqual(output, b"synthetic-output")
                self.assertEqual(len(observed), 1)

    def test_retirement_unit_state_normalizes_empty_state_only_for_proven_absence(self):
        host = support.LocalSupportHost()
        name = "pyp-platform-backup.timer"
        for present, load, active, unit_state, expected in (
            (False, "not-found", "inactive", "UnitFileState=\n", "not-found"),
            (True, "loaded", "inactive", "UnitFileState=\n", ""),
            (False, "not-found", "failed", "UnitFileState=\n", ""),
            (False, "not-found", "inactive", "", ""),
        ):
            with self.subTest(present=present, load=load, active=active, unit_state=unit_state):
                fragment = str(support.BACKUP_SYSTEMD_DIR / name) if present else ""
                output = (
                    f"LoadState={load}\nActiveState={active}\n{unit_state}"
                    f"FragmentPath={fragment}\nDropInPaths=\n"
                ).encode()
                result = subprocess.CompletedProcess([], 0, output, b"")
                with (patch.object(host, "_retirement_file_state", return_value={"present": present}),
                      patch.object(support.subprocess, "run", return_value=result)):
                    observed = host._retirement_unit_state(name)
                self.assertEqual(observed["enabled"], expected)

    def inventory(self, host):
        return support.SupportCoordinator(host).backup_retirement_inventory(SHA_MAIN, SHA_CONNECTION)

    def test_witness_inventory_parser_requires_consistent_attestation(self):
        identity = "a" * 64
        image = f"sha256:{'b' * 64}"
        output = (
            f"witness_fingerprint={SHA_CONTAINERS}\n"
            "witness_registered=true\n"
            "active_count=2\n"
            f"active_id={'c' * 64}\n"
            f"active_id={'d' * 64}\n"
            "witness_count=1\n"
            f"witness={identity}|markina-gallery-api-before|{image}\n"
            f"witness_attestation={identity}|markina-gallery-api-before|{image}|api|{'e' * 64}|{'f' * 64}|true\n"
        ).encode()
        parsed = support._parse_retirement_witness_inventory(output)
        self.assertTrue(parsed["registered"])
        self.assertEqual(parsed["witness_count"], 1)
        self.assertEqual(parsed["witnesses"][0]["id"], identity)

        invalid = output.replace(f"active_id={'c' * 64}".encode(), f"active_id={identity}".encode())
        with self.assertRaisesRegex(support.SupportError, "backup_retirement_witness_inventory_invalid"):
            support._parse_retirement_witness_inventory(invalid)

    def test_picker_free_runtime_inventory_requires_verified_receipt_and_healthy_services(self):
        values = {
            "recovery_fingerprint": "1" * 64, "schema_status": "verified", "interrupted_sha": SHA_OLD,
            "recovery_picker_free": "true", "recovery_recipe_sha256": "2" * 64,
            "recovery_receipt_sha256": "3" * 64, "recovery_active_base_id": "4" * 64,
            "recovery_active_base_manifest_sha256": "5" * 64,
            "recovery_active_base_pointer_sha256": "6" * 64,
        }
        for index, service in enumerate(("api", "web"), start=7):
            values.update({
                f"recovery_phase_{service}": "healthy",
                f"recovery_container_{service}": str(index) * 64,
                f"recovery_image_{service}": f"sha256:{str(index + 1) * 64}",
                f"recovery_health_{service}": "healthy",
                f"recovery_running_{service}": "true",
                f"recovery_picker_bind_removed_{service}": "true",
            })
        parsed = support._parse_picker_free_runtime_inventory(
            "\n".join(f"{key}={value}" for key, value in values.items()).encode(),
        )
        self.assertTrue(parsed["picker_free"])
        self.assertEqual(parsed["services"]["api"]["health"], "healthy")
        invalid = values | {"recovery_picker_free": "false"}
        with self.assertRaisesRegex(support.SupportError, "backup_retirement_picker_free_recovery_missing"):
            support._parse_picker_free_runtime_inventory(
                "\n".join(f"{key}={value}" for key, value in invalid.items()).encode(),
            )
        invalid = values | {"recovery_health_web": "unhealthy"}
        with self.assertRaisesRegex(support.SupportError, "backup_retirement_picker_free_inventory_invalid"):
            support._parse_picker_free_runtime_inventory(
                "\n".join(f"{key}={value}" for key, value in invalid.items()).encode(),
            )

    def test_retirement_blocks_unexpected_backup_config_layout(self):
        entries = (
            {"path": "destination.json", "kind": "directory", "mode": 0o700},
            {"path": "destination.json/extra.json", "kind": "file", "mode": 0o400},
            {"path": "keyring.json", "kind": "file", "mode": 0o600},
            {"path": "PRIVATE_SENTINEL_unknown.json", "kind": "file", "mode": 0o400},
        )
        for index, entry in enumerate(entries):
            with self.subTest(index=index):
                host = FakeBackupRetirementHost()
                host.snapshot["config"]["entries"] = [entry]
                with self.assertRaisesRegex(
                    support.SupportError, "backup_retirement_unexpected_config_entry",
                ) as raised:
                    support.SupportCoordinator._assert_backup_retirement_ready(host.snapshot)
                self.assertNotIn("PRIVATE_SENTINEL", str(raised.exception))

    def test_retirement_tree_reports_static_category_for_unexpected_root_entry(self):
        for category, error_code in support.BACKUP_RETIREMENT_UNEXPECTED_ROOT_CODES.items():
            with self.subTest(category=category), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary) / "tree"
                root.mkdir()
                (root / "PRIVATE_SENTINEL_entry").mkdir()
                host = support.LocalSupportHost()

                def fake_entry_metadata(_path, _info, *, kind, symlink_target=None):
                    metadata = {"kind": kind}
                    if symlink_target is not None:
                        metadata["target"] = symlink_target
                    return metadata

                with patch.object(host, "_assert_parent_directory"), \
                        patch.object(host, "_retirement_entry_metadata", side_effect=fake_entry_metadata), \
                        patch.object(host, "_retirement_mountpoints", return_value=[]), \
                        patch("os.path.ismount", return_value=False), \
                        self.assertRaises(support.SupportError) as raised:
                    host._retirement_tree_state(
                        root,
                        allowed_root_names={"known"},
                        unexpected_root_category=category,
                    )

                self.assertEqual(raised.exception.code, error_code)
                self.assertNotIn("PRIVATE_SENTINEL", str(raised.exception))

    def test_retirement_tree_accepts_documented_source_config(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "config"
            root.mkdir()
            (root / "source.json").write_text("{}", encoding="utf-8")
            host = support.LocalSupportHost()

            def fake_entry_metadata(_path, _info, *, kind, symlink_target=None):
                metadata = {"kind": kind}
                if symlink_target is not None:
                    metadata["target"] = symlink_target
                return metadata

            with patch.object(host, "_assert_parent_directory"), \
                    patch.object(host, "_retirement_entry_metadata", side_effect=fake_entry_metadata), \
                    patch.object(host, "_retirement_mountpoints", return_value=[]), \
                    patch.object(support.stat, "S_IMODE", return_value=0o400), \
                    patch("os.path.ismount", return_value=False):
                state = host._retirement_tree_state(
                    root,
                    allowed_root_names={"destination.json", "keyring.json", "source.json"},
                    unexpected_root_category="config",
                )

            self.assertEqual([entry["path"] for entry in state["entries"]], ["source.json"])

    def test_retirement_inventory_maps_unexpected_root_to_fixed_target_category(self):
        expected_codes = {
            "runtime": "backup_retirement_unexpected_runtime_layout",
            "config": "backup_retirement_unexpected_config_layout",
            "state": "backup_retirement_unexpected_state_layout",
        }
        for target, error_code in expected_codes.items():
            with self.subTest(target=target), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                roots = {name: root / name for name in expected_codes}
                for name, directory in roots.items():
                    directory.mkdir()
                    if name == target:
                        (directory / "PRIVATE_SENTINEL_entry").mkdir()
                host = support.LocalSupportHost()

                def fake_entry_metadata(_path, _info, *, kind, symlink_target=None):
                    metadata = {"kind": kind}
                    if symlink_target is not None:
                        metadata["target"] = symlink_target
                    return metadata

                with patch.object(host, "_assert_host_repository", return_value="remote"), \
                        patch.object(host, "_remote_main_sha", return_value=SHA_MAIN), \
                        patch.object(host, "_git", return_value=(0, b"")), \
                        patch.object(host, "state_directory_status", return_value=("ready", [])), \
                        patch.object(host, "backup_directory_status", return_value=("ready", [])), \
                        patch.object(support, "BACKUP_RUNTIME_DIR", roots["runtime"]), \
                        patch.object(support, "BACKUP_CONFIG_DIR", roots["config"]), \
                        patch.object(support, "BACKUP_STATE_DIR", roots["state"]), \
                        patch.object(host, "_assert_parent_directory"), \
                        patch.object(host, "_retirement_entry_metadata", side_effect=fake_entry_metadata), \
                        patch.object(host, "_retirement_mountpoints", return_value=[]), \
                        patch("os.path.ismount", return_value=False), \
                        self.assertRaises(support.SupportError) as raised:
                    host.collect_backup_retirement_snapshot(SHA_MAIN, SHA_CONNECTION)

                self.assertEqual(raised.exception.code, error_code)
                self.assertNotIn("PRIVATE_SENTINEL", str(raised.exception))

    def test_retirement_accepts_known_backup_config_layout(self):
        host = FakeBackupRetirementHost()
        host.snapshot["config"]["entries"] = [
            {"path": "destination.json", "kind": "file", "mode": 0o400},
            {"path": "keyring.json", "kind": "file", "mode": 0o400},
            {"path": "source.json", "kind": "file", "mode": 0o400},
        ]

        support.SupportCoordinator._assert_backup_retirement_ready(host.snapshot)

    def test_retirement_readiness_requires_empty_mount_inventory_for_all_trees(self):
        for target in ("runtime", "config", "state"):
            with self.subTest(target=target):
                host = FakeBackupRetirementHost()
                host.snapshot[target]["nested_mounts"] = ["nested"]
                with self.assertRaisesRegex(support.SupportError, "backup_retirement_nested_mount"):
                    support.SupportCoordinator._assert_backup_retirement_ready(host.snapshot)

                host.snapshot[target].pop("nested_mounts")
                with self.assertRaisesRegex(support.SupportError, "backup_retirement_mount_inventory_invalid"):
                    support.SupportCoordinator._assert_backup_retirement_ready(host.snapshot)

    def test_mountinfo_parser_detects_same_filesystem_bind_mounts_and_escaped_paths(self):
        mountinfo = (
            "31 20 8:1 / / rw,relatime - ext4 /dev/root rw\n"
            "32 31 8:1 /archive /var/lib/pyp-backup/artifacts rw,relatime - ext4 /dev/root rw\n"
            "34 31 8:1 /backup /var/lib/pyp-backup rw,relatime - ext4 /dev/root rw\n"
            "35 31 8:1 /backup-old /var/lib/pyp-backup-old rw,relatime - ext4 /dev/root rw\n"
            + r"33 31 8:1 /space /var/lib/pyp-backup/archive\040partition rw,relatime - ext4 /dev/root rw"
        )
        self.assertEqual(
            [".", "archive partition", "artifacts"],
            support._mountinfo_mountpoints_under("/var/lib/pyp-backup", mountinfo),
        )

    def test_mountinfo_parser_rejects_malformed_or_empty_inventory(self):
        record = "33 31 8:1 /space /var/lib/pyp-backup/archive rw,relatime - ext4 /dev/root rw"
        for mountinfo in ("", "not a mountinfo record", f"{record}{chr(10)}{chr(10)}{record}"):
            with self.subTest(mountinfo=mountinfo), self.assertRaises(ValueError):
                support._mountinfo_mountpoints_under("/var/lib/pyp-backup", mountinfo)

    def test_mountinfo_parser_rejects_unknown_octal_escapes(self):
        for escape in (r"\000", r"\400", r"\777"):
            mountinfo = (
                "33 31 8:1 /space /var/lib/pyp-backup/archive"
                f"{escape}partition rw,relatime - ext4 /dev/root rw"
            )
            with self.subTest(escape=escape), self.assertRaisesRegex(
                ValueError, "mountinfo_escape_invalid",
            ):
                support._mountinfo_mountpoints_under("/var/lib/pyp-backup", mountinfo)

    def test_mountinfo_parser_decodes_linux_escapes(self):
        escape = chr(92)
        mountinfo = (
            f"33 31 8:1 /space /var/lib/pyp-backup/archive{escape}040tab{escape}011line"
            f"{escape}012back{escape}134slash rw,relatime - ext4 /dev/root rw"
        )
        self.assertEqual(
            [f"archive tab{chr(9)}line{chr(10)}back{chr(92)}slash"],
            support._mountinfo_mountpoints_under("/var/lib/pyp-backup", mountinfo),
        )

    def test_retirement_mount_inventory_fails_closed_when_proc_is_unreadable(self):
        host = support.LocalSupportHost()
        with patch.object(support.Path, "read_text", side_effect=PermissionError), \
                self.assertRaisesRegex(
                    support.SupportError, "backup_retirement_mount_inventory_unavailable",
                ):
            host._retirement_mountpoints(Path("/var/lib/pyp-backup"))

    def test_retirement_tree_blocks_bind_mount_even_when_ismount_is_false(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "runtime"
            root.mkdir()
            host = support.LocalSupportHost()
            with patch.object(host, "_assert_parent_directory"), \
                    patch.object(host, "_retirement_mountpoints", return_value=["releases"]), \
                    patch("os.path.ismount", return_value=False), \
                    self.assertRaisesRegex(support.SupportError, "backup_retirement_nested_mount"):
                host._retirement_tree_state(root)

    def test_retirement_checks_all_mounts_before_mutating_units_or_trees(self):
        host = support.LocalSupportHost()
        with patch.object(host, "_assert_root"), \
                patch.object(host, "_retirement_mountpoints", return_value=["artifacts"]), \
                patch("os.path.ismount", return_value=False), \
                patch.object(host, "_run") as run, \
                patch("shutil.rmtree") as remove_tree, \
                self.assertRaisesRegex(support.SupportError, "backup_retirement_nested_mount"):
            host.remove_backup_retirement_targets()
        run.assert_not_called()
        remove_tree.assert_not_called()

    def test_retirement_rechecks_mounts_before_each_tree_removal(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config, state, runtime, systemd = (
                root / "config", root / "state", root / "runtime", root / "systemd",
            )
            for directory in (config, state, runtime, systemd):
                directory.mkdir()
            unit_files = [systemd / name for name in support.BACKUP_UNITS]
            for path in unit_files:
                path.write_text("inactive test unit", encoding="utf-8")
            host = support.LocalSupportHost()
            with patch.object(support, "BACKUP_CONFIG_DIR", config), \
                    patch.object(support, "BACKUP_STATE_DIR", state), \
                    patch.object(support, "BACKUP_RUNTIME_DIR", runtime), \
                    patch.object(support, "BACKUP_SYSTEMD_DIR", systemd), \
                    patch.object(host, "_assert_root"), \
                    patch.object(host, "_retirement_mountpoints", side_effect=[[], [], [], ["late-bind"]]), \
                    patch("os.path.ismount", return_value=False), \
                    patch.object(host, "_run") as run, \
                    patch("shutil.rmtree") as remove_tree, \
                    self.assertRaisesRegex(support.SupportError, "backup_retirement_nested_mount"):
                host.remove_backup_retirement_targets()
            self.assertTrue(config.is_dir())
            self.assertTrue(state.is_dir())
            self.assertTrue(runtime.is_dir())
            self.assertTrue(all(path.is_file() for path in unit_files))
            run.assert_not_called()
            remove_tree.assert_not_called()

    @unittest.skipUnless(os.name == "posix", "requires POSIX symlink semantics")
    def test_retirement_runtime_inventory_allows_only_known_release_symlinks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "runtime"
            release = root / "releases" / ("a" * 40)
            library = release / "venv" / "lib"
            library.mkdir(parents=True)
            (release / "venv" / "lib64").symlink_to("lib", target_is_directory=True)
            (root / "current").symlink_to(f"releases/{'a' * 40}", target_is_directory=True)
            host = support.LocalSupportHost()
            def fake_entry_metadata(_path, _info, *, kind, symlink_target=None):
                metadata = {"kind": kind}
                if symlink_target is not None:
                    metadata["target"] = symlink_target
                return metadata

            with patch.object(host, "_assert_parent_directory"), \
                    patch.object(host, "_retirement_entry_metadata", side_effect=fake_entry_metadata), \
                    patch.object(host, "_retirement_mountpoints", return_value=[]), \
                    patch("os.path.ismount", return_value=False):
                state = host._retirement_tree_state(
                    root, allow_symlinks=True,
                    allowed_root_names={"current", "releases", "rollback", "install-journal.json"},
                )
            self.assertTrue(state["present"])
            kinds = {entry["path"]: entry["kind"] for entry in state["entries"]}
            self.assertEqual(kinds["current"], "symlink")
            self.assertEqual(kinds[f"releases/{'a' * 40}/venv/lib64"], "symlink")

            (release / "unexpected").symlink_to("venv/lib", target_is_directory=True)
            with patch.object(host, "_assert_parent_directory"), \
                    patch.object(host, "_retirement_entry_metadata", side_effect=fake_entry_metadata), \
                    patch.object(host, "_retirement_mountpoints", return_value=[]), \
                    patch("os.path.ismount", return_value=False), \
                    self.assertRaisesRegex(support.SupportError, "backup_retirement_target_mode_or_type_invalid"):
                host._retirement_tree_state(
                    root, allow_symlinks=True,
                    allowed_root_names={"current", "releases", "rollback", "install-journal.json"},
                )

    def test_retirement_inventory_identifies_picker_mount_source_and_compose_file(self):
        container_id = "a" * 64
        source = "/etc/pyp-google-drive/picker-config.json"
        target = "/run/secrets/google-drive-picker-config.json"
        record = {
            "Id": container_id,
            "Image": f"sha256:{'b' * 64}",
            "State": {"Running": True, "Status": "running", "StartedAt": "2026-11-23T00:00:00Z",
                      "Health": {"Status": "healthy"}},
            "Mounts": [{"Type": "bind", "Source": source, "Destination": target, "RW": False}],
            "Config": {"Labels": {
                "com.docker.compose.service": "api",
                "com.docker.compose.project.config_files": "/opt/markina-gallery/docker/docker-compose.yml",
            }},
        }
        ps = subprocess.CompletedProcess(["docker", "ps"], 0, f"{container_id}\n".encode(), b"")
        inspect = subprocess.CompletedProcess(["docker", "inspect"], 0, json.dumps([record]).encode(), b"")
        host = support.LocalSupportHost()
        recovery_state = {"active_ids": [container_id], "services": {"api": {
            "container_id": container_id, "image_id": f"sha256:{'b' * 64}"}}}
        witness_state = {"registered": False, "fingerprint": SHA_CONTAINERS,
                         "active_ids": [container_id], "witness_count": 0, "witnesses": []}
        with patch.object(support, "PICKER_CONFIG_PATH", PurePosixPath(source)), \
                patch.object(host, "_retirement_recovery_state", return_value=recovery_state), \
                patch.object(host, "_retirement_witness_state", return_value=witness_state), \
                patch.object(host, "_run", side_effect=[ps, inspect]):
            digest, status, details, _, _ = host._retirement_container_state(SHA_MAIN)

        self.assertRegex(digest, r"^[0-9a-f]{64}$")
        self.assertEqual(status, "present")
        self.assertEqual(details, [{
            "container": container_id[:12],
            "source": source,
            "target": target,
            "service": "api",
            "compose_files": "/opt/markina-gallery/docker/docker-compose.yml",
        }])

    def retirement_inventory_with_mounts(self, mounts):
        container_id = "a" * 64
        record = {
            "Id": container_id,
            "Image": f"sha256:{'b' * 64}",
            "State": {"Running": True, "Health": {"Status": "healthy"}, "Status": "running", "StartedAt": "2026-11-23T00:00:00Z"},
            "Mounts": mounts,
            "Config": {"Labels": {
                "com.docker.compose.service": "api",
                "com.docker.compose.project.config_files": "/opt/markina-gallery/docker/docker-compose.yml",
            }},
        }
        ps = subprocess.CompletedProcess(["docker", "ps"], 0, f"{container_id}\n".encode(), b"")
        inspect = subprocess.CompletedProcess(["docker", "inspect"], 0, json.dumps([record]).encode(), b"")
        host = support.LocalSupportHost()
        recovery = {"active_ids": [container_id], "services": {"api": {
            "container_id": container_id, "image_id": record["Image"]}}}
        witnesses = {"registered": False, "fingerprint": SHA_CONTAINERS,
                     "active_ids": [container_id], "witness_count": 0, "witnesses": []}
        with (
            patch.object(support, "PICKER_CONFIG_PATH", PurePosixPath("/etc/pyp-google-drive/picker-config.json")),
            patch.object(host, "_retirement_recovery_state", return_value=recovery),
            patch.object(host, "_retirement_witness_state", return_value=witnesses),
            patch.object(host, "_run", side_effect=[ps, inspect]),
        ):
            digest, status, details, _, _ = host._retirement_container_state(SHA_MAIN)
        return digest, status, details

    def test_retirement_inventory_preserves_shared_oauth_mount_without_picker_false_positive(self):
        oauth_mount = {
            "Type": "bind",
            "Source": "/etc/pyp-google-drive/oauth-client.json",
            "Destination": "/run/secrets/google-drive-oauth-client.json",
            "RW": False,
        }
        digest_with_oauth, status, details = self.retirement_inventory_with_mounts([oauth_mount])
        digest_without_mount, _, _ = self.retirement_inventory_with_mounts([])

        self.assertEqual(status, "absent")
        self.assertEqual(details, [])
        self.assertNotEqual(digest_with_oauth, digest_without_mount)

    def test_retirement_inventory_detects_directory_binds_that_cover_picker_paths(self):
        covering_mounts = (
            {"Type": "bind", "Source": "/etc/pyp-google-drive", "Destination": "/run/legacy-secrets", "RW": False},
            {"Type": "bind", "Source": "/var/lib/legacy-secrets", "Destination": "/run/secrets", "RW": False},
        )
        for mount in covering_mounts:
            with self.subTest(source=mount["Source"], target=mount["Destination"]):
                _, status, details = self.retirement_inventory_with_mounts([mount])
                self.assertEqual(status, "present")
                self.assertEqual(len(details), 1)

    def test_retirement_inventory_rejects_unsafe_picker_mount_path_without_echoing_it(self):
        container_id = "a" * 64
        unsafe_source = "/etc/pyp-google-drive/picker-config.json\nsecret=hidden"
        record = {
            "Id": container_id,
            "Image": f"sha256:{'b' * 64}",
            "State": {"Running": True, "Status": "running", "StartedAt": "2026-11-23T00:00:00Z",
                      "Health": {"Status": "healthy"}},
            "Mounts": [{"Type": "bind", "Source": unsafe_source,
                        "Destination": "/run/secrets/google-drive-picker-config.json", "RW": False}],
        }
        ps = subprocess.CompletedProcess(["docker", "ps"], 0, f"{container_id}\n".encode(), b"")
        inspect = subprocess.CompletedProcess(["docker", "inspect"], 0, json.dumps([record]).encode(), b"")
        host = support.LocalSupportHost()
        recovery_state = {"active_ids": [container_id], "services": {"api": {
            "container_id": container_id, "image_id": f"sha256:{'b' * 64}"}}}
        witness_state = {"registered": False, "fingerprint": SHA_CONTAINERS,
                         "active_ids": [container_id], "witness_count": 0, "witnesses": []}
        with patch.object(support, "PICKER_CONFIG_PATH", PurePosixPath("/etc/pyp-google-drive/picker-config.json")), \
                patch.object(host, "_retirement_recovery_state", return_value=recovery_state), \
                patch.object(host, "_retirement_witness_state", return_value=witness_state), \
                patch.object(host, "_run", side_effect=[ps, inspect]), \
                self.assertRaises(support.SupportError) as caught:
            host._retirement_container_state(SHA_MAIN)

        self.assertEqual(caught.exception.code, "backup_retirement_container_inventory_invalid")
        self.assertNotIn("secret=hidden", str(caught.exception))

    def test_retirement_inventory_excludes_only_registered_stopped_exact_witness_and_keeps_digest(self):
        source = "/etc/pyp-google-drive/picker-config.json"
        target = "/run/secrets/google-drive-picker-config.json"
        active_ids = ["b" * 64, "c" * 64]
        witness_id = "a" * 64
        witness = {
            "Id": witness_id,
            "Name": "/markina-gallery-api-before-picker-retirement",
            "Image": f"sha256:{'d' * 64}",
            "State": {"Running": False, "Status": "exited", "StartedAt": "2026-11-20T00:00:00Z",
                      "FinishedAt": "2026-11-20T00:01:00Z", "ExitCode": 0},
            "Config": {"Labels": {"com.docker.compose.project": "markina-gallery",
                                     "com.docker.compose.service": "api"}},
            "HostConfig": {},
            "Mounts": [{"Type": "bind", "Source": source, "Destination": target, "RW": False}],
            "NetworkSettings": {"Networks": {}},
        }
        witness_attestation = {
            "id": witness_id, "name": witness["Name"].lstrip("/"), "image": witness["Image"],
            "service": "api",
            "configuration": support._digest({
                "config": witness["Config"], "host": witness["HostConfig"], "mounts": witness["Mounts"],
                "networks": {},
            }),
            "lifecycle": support._digest({key: witness["State"].get(key)
                                           for key in ("Status", "StartedAt", "FinishedAt", "ExitCode")}),
            "registered": True,
        }

        def active_record(identity: str, service: str) -> dict:
            return {
                "Id": identity, "Image": f"sha256:{'e' * 64}", "Name": f"/markina-gallery-{service}-1",
                "State": {"Running": True, "Status": "running", "StartedAt": "2026-11-23T00:00:00Z",
                          "Health": {"Status": "healthy"}},
                "Mounts": [],
            }

        records = [witness, active_record(active_ids[0], "api"), active_record(active_ids[1], "web")]
        ids = "\n".join(record["Id"] for record in records) + "\n"
        ps = subprocess.CompletedProcess(["docker", "ps"], 0, ids.encode(), b"")
        inspect = subprocess.CompletedProcess(["docker", "inspect"], 0, json.dumps(records).encode(), b"")
        host = support.LocalSupportHost()
        registered = {"registered": True, "fingerprint": SHA_CONTAINERS, "active_ids": active_ids,
                      "witness_count": 1, "witnesses": [witness_attestation]}
        unregistered = {**registered, "registered": False,
                        "witnesses": [{**witness_attestation, "registered": False}]}
        recovery_state = {"active_ids": active_ids, "services": {
            "api": {"container_id": active_ids[0], "image_id": records[1]["Image"]},
            "web": {"container_id": active_ids[1], "image_id": records[2]["Image"]},
        }}
        with patch.object(host, "_retirement_recovery_state", return_value=recovery_state), \
                patch.object(host, "_retirement_witness_state", return_value=registered), \
                patch.object(host, "_run", side_effect=[ps, inspect]):
            approved_digest, approved_status, approved_details, summary, _ = host._retirement_container_state(SHA_MAIN)
        ps_again = subprocess.CompletedProcess(["docker", "ps"], 0, ids.encode(), b"")
        inspect_again = subprocess.CompletedProcess(["docker", "inspect"], 0, json.dumps(records).encode(), b"")
        with patch.object(host, "_retirement_recovery_state", return_value=recovery_state), \
                patch.object(host, "_retirement_witness_state", return_value=unregistered), \
                patch.object(host, "_run", side_effect=[ps_again, inspect_again]):
            unregistered_digest, unregistered_status, unregistered_details, _, _ = host._retirement_container_state(SHA_MAIN)

        self.assertEqual(approved_status, "absent")
        self.assertEqual(approved_details, [])
        self.assertEqual(summary["verified_count"], 1)
        self.assertEqual(unregistered_status, "present")
        self.assertEqual(len(unregistered_details), 1)
        self.assertEqual(approved_digest, unregistered_digest)

    def test_retirement_inventory_keeps_picker_mount_when_registered_witness_changes(self):
        source = "/etc/pyp-google-drive/picker-config.json"
        target = "/run/secrets/google-drive-picker-config.json"
        active_ids = ["b" * 64, "c" * 64]
        witness_id = "a" * 64
        record = {
            "Id": witness_id, "Name": "/markina-gallery-api-before-picker-retirement",
            "Image": f"sha256:{'d' * 64}",
            "State": {"Running": False, "Status": "exited", "StartedAt": "2026-11-20T00:00:00Z",
                      "FinishedAt": "2026-11-20T00:01:00Z", "ExitCode": 0},
            "Config": {"Labels": {"com.docker.compose.project": "markina-gallery",
                                     "com.docker.compose.service": "api"}},
            "HostConfig": {"RestartPolicy": {"Name": "always"}},
            "Mounts": [{"Type": "bind", "Source": source, "Destination": target, "RW": False}],
            "NetworkSettings": {"Networks": {}},
        }
        unchanged_attestation = {
            "id": witness_id, "name": record["Name"].lstrip("/"), "image": record["Image"], "service": "api",
            "configuration": "f" * 64, "lifecycle": support._digest({key: record["State"].get(key)
                for key in ("Status", "StartedAt", "FinishedAt", "ExitCode")}),
            "registered": True,
        }
        active_records = [
            {"Id": identity, "Image": f"sha256:{'e' * 64}", "State": {"Running": True,
             "Status": "running", "StartedAt": "2026-11-23T00:00:00Z",
             "Health": {"Status": "healthy"}}, "Mounts": []}
            for identity in active_ids
        ]
        records = [record, *active_records]
        ids = "\n".join(item["Id"] for item in records) + "\n"
        ps = subprocess.CompletedProcess(["docker", "ps"], 0, ids.encode(), b"")
        inspect = subprocess.CompletedProcess(["docker", "inspect"], 0, json.dumps(records).encode(), b"")
        host = support.LocalSupportHost()
        state = {"registered": True, "fingerprint": SHA_CONTAINERS, "active_ids": active_ids,
                 "witness_count": 1, "witnesses": [unchanged_attestation]}
        recovery_state = {"active_ids": active_ids, "services": {
            "api": {"container_id": active_ids[0], "image_id": active_records[0]["Image"]},
            "web": {"container_id": active_ids[1], "image_id": active_records[1]["Image"]},
        }}
        with patch.object(host, "_retirement_recovery_state", return_value=recovery_state), \
                patch.object(host, "_retirement_witness_state", return_value=state), \
                patch.object(host, "_run", side_effect=[ps, inspect]):
            _, status, details, summary, _ = host._retirement_container_state(SHA_MAIN)

        self.assertEqual(status, "present")
        self.assertEqual(len(details), 1)
        self.assertEqual(summary["verified_count"], 0)

    def test_retirement_state_summary_counts_only_known_encrypted_artifact_layout(self):
        artifact_id = "a1b2c3d4-e5f6-4789-8123-456789abcdef"
        state = {"present": True, "entries": [
            {"path": "catalog", "kind": "directory"},
            {"path": "artifacts", "kind": "directory"},
            {"path": "service.lock", "kind": "file", "mode": 0o600, "size": 0},
            {"path": "catalog/day-2026-11-25.json", "kind": "file", "mode": 0o600, "size": 100},
            {"path": f"catalog/{artifact_id}.events", "kind": "file", "mode": 0o600, "size": 200},
            {"path": f"artifacts/{artifact_id}.pypb", "kind": "file", "mode": 0o600, "size": 300},
            {"path": f"artifacts/{artifact_id}.building", "kind": "file", "mode": 0o600, "size": 40},
        ]}

        self.assertEqual(support.LocalSupportHost._backup_state_summary(state), {
            "encrypted_artifacts": 1, "partial_artifacts": 1,
            "catalog_files": 2, "files": 5, "bytes": 640,
        })

    def test_retirement_state_summary_blocks_unknown_local_data(self):
        state = {"present": True, "entries": [
            {"path": "artifacts", "kind": "directory"},
            {"path": "artifacts/customer-export.zip", "kind": "file", "mode": 0o600, "size": 20},
        ]}
        with self.assertRaisesRegex(support.SupportError, "backup_retirement_state_entry_unexpected"):
            support.LocalSupportHost._backup_state_summary(state)

    def test_inventory_is_read_only_and_fingerprint_binds_all_retirement_state(self):
        host = FakeBackupRetirementHost()
        fingerprint, before = self.inventory(host)
        self.assertEqual(host.removal_calls, 0)
        self.assertTrue(before["runtime"]["present"])
        self.assertEqual(before["runtime"]["nested_mounts"], [])
        changed_mount_snapshot = {
            **before,
            "runtime": {**before["runtime"], "nested_mounts": ["nested"]},
        }
        self.assertNotEqual(fingerprint, support._digest(changed_mount_snapshot))
        host.snapshot["state"]["entries"].append({"path": "receipt", "size": 17})
        changed, _ = self.inventory(host)
        self.assertNotEqual(fingerprint, changed)
        host.snapshot["picker_mount_details"].append({
            "container": "a" * 12,
            "source": "/etc/pyp-google-drive/picker-config.json",
            "target": "/run/secrets/google-drive-picker-config.json",
            "service": "api",
            "compose_files": "/opt/markina-gallery/docker/docker-compose.yml",
        })
        changed_mount, _ = self.inventory(host)
        self.assertNotEqual(fingerprint, changed_mount)

    def test_stale_fingerprint_aborts_before_any_removal(self):
        host = FakeBackupRetirementHost()
        fingerprint, _ = self.inventory(host)
        host.snapshot["picker_config"] = {"present": False}
        with self.assertRaisesRegex(support.SupportError, "backup_retirement_fingerprint_changed"):
            support.SupportCoordinator(host).retire_backup_runtime(SHA_MAIN, SHA_CONNECTION, fingerprint)
        self.assertEqual(host.removal_calls, 0)
        self.assertEqual(host.receipts, [])

    def test_active_service_or_picker_mount_blocks_removal(self):
        for field, value, code in (
            ("picker_mount", "present", "backup_retirement_picker_mount_present"),
            ("health", {"root": "healthy", "healthz": "healthy", "api": "unavailable"},
             "backup_retirement_application_unhealthy"),
        ):
            with self.subTest(field=field):
                host = FakeBackupRetirementHost()
                host.snapshot[field] = value
                fingerprint, _ = self.inventory(host)
                with self.assertRaisesRegex(support.SupportError, code):
                    support.SupportCoordinator(host).retire_backup_runtime(SHA_MAIN, SHA_CONNECTION, fingerprint)
                self.assertEqual(host.removal_calls, 0)
                self.assertEqual(host.receipts, [])
        host = FakeBackupRetirementHost()
        host.snapshot["units"]["pyp-platform-backup.timer"]["active"] = "active"
        fingerprint, _ = self.inventory(host)
        with self.assertRaisesRegex(support.SupportError, "backup_retirement_unit_active"):
            support.SupportCoordinator(host).retire_backup_runtime(SHA_MAIN, SHA_CONNECTION, fingerprint)
        self.assertEqual(host.removal_calls, 0)

    def test_success_removes_only_fixed_categories_and_writes_sanitized_receipts(self):
        host = FakeBackupRetirementHost()
        fingerprint, _ = self.inventory(host)
        digest = support.SupportCoordinator(host).retire_backup_runtime(SHA_MAIN, SHA_CONNECTION, fingerprint)
        self.assertRegex(digest, r"^[0-9a-f]{64}$")
        self.assertEqual(host.removal_calls, 1)
        self.assertEqual([r["kind"] for r in host.receipts], [
            "backup-runtime-retirement-intent", "backup-runtime-retirement-complete",
        ])
        self.assertEqual(host.receipts[-1]["removed"], [
            "runtime", "config", "state", "systemd_units", "picker_config",
        ])
        self.assertNotIn("database", host.receipts[-1])

    def test_partial_removal_and_postcheck_drift_are_terminal_and_sanitized(self):
        for mutate in ("partial", "container_drift"):
            with self.subTest(mutate=mutate):
                host = FakeBackupRetirementHost()
                fingerprint, _ = self.inventory(host)
                if mutate == "partial":
                    host.partial = True
                else:
                    host.change_containers = True
                with self.assertRaisesRegex(support.SupportError, "backup_retirement_incomplete"):
                    support.SupportCoordinator(host).retire_backup_runtime(SHA_MAIN, SHA_CONNECTION, fingerprint)
                self.assertEqual(host.removal_calls, 1)
                self.assertEqual(host.receipts[-1]["kind"], "backup-runtime-retirement-incomplete")
                self.assertNotIn("exception", host.receipts[-1])


def capacity_snapshot() -> dict:
    return {
        "schema": "pyp-backup-capacity-inventory-v1",
        "support_sha": SHA_MAIN,
        "connection_binding": SHA_CONNECTION,
        "collected_at": "2026-11-28T15:00:00Z",
        "architecture": "amd64",
        "cpu_count": 8,
        "cpu_load_milli": [500, 1000, 1500],
        "memory_total_bytes": 16 * 1024**3,
        "memory_available_bytes": 8 * 1024**3,
        "docker": {
            "container_states": {state: int(state == "running") for state in support.CAPACITY_CONTAINER_STATES},
            "volume_count": 4,
            "network_count": 3,
            "published_host_ports": [8080],
            "listening_tcp_ports": [22, 8080],
            "listening_udp_ports": [53],
            "root_total_bytes": 100 * 1024**3,
            "root_available_bytes": 70 * 1024**3,
            "root_total_inodes": 10_000_000,
            "root_available_inodes": 8_000_000,
        },
        "postgres": {
            "container_count": 1,
            "state": "running",
            "health": "healthy",
            "server_version": "17.11",
            "version_status": "verified",
        },
        "completeness": "complete",
        "assessment": "review_required",
    }


class BackupCapacityInventoryTests(unittest.TestCase):
    def test_published_port_ranges_expand_without_exposing_addresses(self):
        self.assertEqual(support._parse_capacity_ports(
            b"0.0.0.0:20000-20002->10000-10002/tcp, :::20000-20002->10000-10002/tcp\n"
            b"127.0.0.1:5353->53/udp, 8000-8005/tcp\n"),
            [5353, 20000, 20001, 20002])
        for value in (b"*:0-2->1-3/tcp", b"*:65534-65536->1-3/tcp",
                      b"*:80-79->1-2/tcp", b"*:80-82->1-2/tcp",
                      b"*:80->0/tcp", b"*:80->70000/tcp"):
            with self.subTest(value=value), self.assertRaisesRegex(
                support.SupportError, "backup_capacity_port_inventory_invalid"
            ):
                support._parse_capacity_ports(value)

    def test_parsers_return_only_aggregated_measurements(self):
        self.assertEqual(support._parse_capacity_meminfo(
            b"MemTotal: 16384 kB\nMemAvailable: 8192 kB\n"),
            (16 * 1024**2, 8 * 1024**2))
        self.assertEqual(support._parse_capacity_container_states(b"running\nexited\n"), {
            **{state: 0 for state in support.CAPACITY_CONTAINER_STATES},
            "running": 1,
            "exited": 1,
        })
        self.assertEqual(support._parse_capacity_ports(
            b"0.0.0.0:8080->80/tcp, :::8080->80/tcp\n5432/tcp\n"), [8080])
        self.assertEqual(support._parse_capacity_host_listeners(
            b"tcp LISTEN 0 128 0.0.0.0:8080 0.0.0.0:*\n"
            b"udp UNCONN 0 0 [::]:53 [::]:*\n"),
            {"tcp": [8080], "udp": [53]})
        self.assertEqual(support._parse_capacity_postgres_state(
            b"markina-gallery|db|running|healthy\n"), ("running", "healthy"))
        self.assertEqual(support._parse_capacity_postgres_version(b"17.11\n"), "17.11")

    def test_parsers_fail_closed_on_malformed_measurements(self):
        invalid_cases = (
            (support._parse_capacity_meminfo, (b"MemTotal: 1024 kB\n",), "backup_capacity_memory_invalid"),
            (support._parse_capacity_container_states, (b"reconfiguring\n",),
             "backup_capacity_container_inventory_invalid"),
            (support._parse_capacity_ports, (b"0.0.0.0:70000->80/tcp\n",),
             "backup_capacity_port_inventory_invalid"),
            (support._parse_capacity_host_listeners, (b"tcp LISTEN 0 128 *:* *:*\n",),
             "backup_capacity_listener_inventory_invalid"),
            (support._parse_capacity_container_ids, (b"container-name\n",),
             "backup_capacity_postgres_identity_invalid"),
            (support._parse_capacity_postgres_state, (b"other-project|db|running|healthy\n",),
             "backup_capacity_postgres_identity_invalid"),
            (support._parse_capacity_postgres_version, (b"17.11 with private detail\n",),
             "backup_capacity_postgres_version_invalid"),
        )
        for parser, args, code in invalid_cases:
            with self.subTest(code=code), self.assertRaisesRegex(support.SupportError, code):
                parser(*args)

    def test_capacity_contract_rejects_resource_names_and_false_readiness(self):
        snapshot = capacity_snapshot()
        support.SupportCoordinator._assert_backup_capacity_snapshot(snapshot)
        with self.assertRaisesRegex(support.SupportError, "backup_capacity_inventory_invalid"):
            support.SupportCoordinator._assert_backup_capacity_snapshot({
                **snapshot, "container_ids": ["b" * 64],
            })
        partial = copy.deepcopy(snapshot)
        partial["postgres"].update({
            "health": "unavailable", "server_version": "unavailable", "version_status": "unavailable",
        })
        partial["completeness"] = "complete"
        with self.assertRaisesRegex(support.SupportError, "backup_capacity_inventory_invalid"):
            support.SupportCoordinator._assert_backup_capacity_snapshot(partial)

    def test_capacity_contract_requires_a_python310_compatible_utc_z_timestamp(self):
        support.SupportCoordinator._assert_backup_capacity_snapshot(capacity_snapshot())
        invalid_timestamps = (
            "2026-11-28T15:00:00+00:00",
            "2026-11-28T15:00:00-03:00",
            "2026-11-28T15:00:00z",
            None,
            42,
        )
        for timestamp in invalid_timestamps:
            with self.subTest(timestamp=timestamp):
                snapshot = capacity_snapshot()
                snapshot["collected_at"] = timestamp
                with self.assertRaisesRegex(
                    support.SupportError, "backup_capacity_inventory_invalid",
                ):
                    support.SupportCoordinator._assert_backup_capacity_snapshot(snapshot)

    def test_capacity_inventory_uses_fixed_read_only_sources_and_hides_resource_identity(self):
        host = support.LocalSupportHost()
        postgres_id = "b" * 64
        commands = []

        def run(args, **_kwargs):
            commands.append(args)
            if args[:3] == ["docker", "context", "inspect"]:
                output = b"unix:///var/run/docker.sock\n"
            elif args[0] == "ss":
                output = b"tcp LISTEN 0 128 127.0.0.1:8080 0.0.0.0:*\nudp UNCONN 0 0 *:53 *:*\n"
            elif args[3] == "info":
                output = b"/var/lib/docker\n"
            elif args[3] == "ps" and "--filter" in args:
                output = f"{postgres_id}\n".encode("ascii")
            elif args[3] == "ps" and "{{.State}}" in args:
                output = b"running\nexited\n"
            elif args[3] == "ps" and "{{.Ports}}" in args:
                output = b"0.0.0.0:8080->80/tcp, :::8080->80/tcp\n5432/tcp\n"
            elif args[3] == "volume":
                output = b"pyp-volume-secret-looking-name\n"
            elif args[3] == "network":
                output = ("a" * 64 + "\n").encode("ascii")
            elif args[3] == "inspect":
                output = b"markina-gallery|db|running|healthy\n"
            elif args[3] == "exec":
                output = b"17.11\n"
            else:
                self.fail("unexpected command in capacity inventory")
            return subprocess.CompletedProcess(args, 0, output, b"")

        with (
            patch.object(host, "_assert_host_repository", return_value=support.REPOSITORY),
            patch.object(host, "_remote_main_sha", return_value=SHA_MAIN),
            patch.object(host, "_git", return_value=(0, b"")),
            patch.object(host, "_run", side_effect=run),
            patch.object(support.os, "cpu_count", return_value=8),
            patch.object(support.os, "getloadavg", return_value=(0.5, 1.0, 1.5), create=True),
            patch.object(support.platform, "machine", return_value="x86_64"),
            patch.object(Path, "read_bytes", return_value=b"MemTotal: 16384 kB\nMemAvailable: 8192 kB\n"),
            patch.object(support.os, "statvfs", return_value=SimpleNamespace(
                f_frsize=4096, f_bsize=4096, f_blocks=1000, f_bavail=700,
                f_files=10000, f_favail=8000,
            ), create=True),
        ):
            snapshot = host.collect_backup_capacity_snapshot(SHA_MAIN, SHA_CONNECTION)

        support.SupportCoordinator._assert_backup_capacity_snapshot(snapshot)
        rendered = json.dumps(snapshot, sort_keys=True)
        for hidden in (postgres_id, "pyp-volume-secret-looking-name", "/var/lib/docker", "127.0.0.1"):
            self.assertNotIn(hidden, rendered)
        self.assertEqual(snapshot["assessment"], "review_required")
        self.assertEqual(snapshot["completeness"], "complete")
        self.assertEqual(snapshot["postgres"]["server_version"], "17.11")
        self.assertEqual(snapshot["docker"]["published_host_ports"], [8080])
        self.assertIn(["ss", "-H", "-lntu"], commands)
        self.assertTrue(any("SHOW server_version" in " ".join(command) for command in commands))
        docker_commands = [command for command in commands if command[0] == "docker"]
        context_inspects = [command for command in docker_commands if command[1:3] == ["context", "inspect"]]
        self.assertEqual(len(context_inspects), 1)
        self.assertTrue(all(command[1:3] == ["--host", support.CAPACITY_DOCKER_SOCKET]
                            for command in docker_commands if command not in context_inspects))
        self.assertTrue(all("--context" not in command for command in docker_commands))

    def test_remote_docker_context_is_rejected_without_exposing_endpoint(self):
        host = support.LocalSupportHost()
        remote_endpoint = "tcp://synthetic-docker-endpoint.example.invalid:2376"
        commands = []

        def run(args, **_kwargs):
            commands.append(args)
            return subprocess.CompletedProcess(args, 0, remote_endpoint.encode("ascii") + b"\n", b"")

        with (
            patch.object(host, "_assert_host_repository", return_value=support.REPOSITORY),
            patch.object(host, "_remote_main_sha", return_value=SHA_MAIN),
            patch.object(host, "_git", return_value=(0, b"")),
            patch.object(host, "_run", side_effect=run),
            patch.object(support.os, "cpu_count", return_value=8),
            patch.object(support.os, "getloadavg", return_value=(0.5, 1.0, 1.5), create=True),
            patch.object(support.platform, "machine", return_value="x86_64"),
            patch.object(Path, "read_bytes", return_value=b"MemTotal: 16384 kB\nMemAvailable: 8192 kB\n"),
            self.assertRaisesRegex(
                support.SupportError, "backup_capacity_docker_endpoint_not_local",
            ) as raised,
        ):
            host.collect_backup_capacity_snapshot(SHA_MAIN, SHA_CONNECTION)

        self.assertNotIn(remote_endpoint, str(raised.exception))
        self.assertEqual(commands, [[
            "docker", "context", "inspect", "default", "--format", "{{.Endpoints.docker.Host}}",
        ]])

    def test_partial_postgres_inventory_never_reports_capacity_readiness(self):
        snapshot = capacity_snapshot()
        snapshot["postgres"].update({
            "container_count": 0, "state": "absent", "health": "unavailable",
            "server_version": "unavailable", "version_status": "unavailable",
        })
        snapshot["completeness"] = "partial"
        support.SupportCoordinator._assert_backup_capacity_snapshot(snapshot)
        self.assertEqual(snapshot["assessment"], "review_required")

    def test_capacity_mode_rejects_fingerprint_and_receipt_inputs(self):
        args = SimpleNamespace(mode="backup-capacity-inventory", approval_fingerprint="", receipt_sha256="",
                               execution_id="", execution_attempt="")
        support._validate_mode_arguments(args)
        for field, value in (("approval_fingerprint", SHA_CONNECTION), ("receipt_sha256", SHA_CONNECTION)):
            invalid = SimpleNamespace(**vars(args))
            setattr(invalid, field, value)
            with self.subTest(field=field), self.assertRaisesRegex(support.SupportError, "support_arguments_invalid"):
                support._validate_mode_arguments(invalid)

    def test_global_postgresql_restore_modes_require_only_run_identity(self):
        args = SimpleNamespace(
            mode="global-postgresql-restore", approval_fingerprint="", receipt_sha256="",
            execution_id="12345", execution_attempt="2",
        )
        support._validate_mode_arguments(args)
        for field, value, expected in (
            ("execution_id", "", "support_execution_identity_invalid"),
            ("execution_attempt", "0", "support_execution_identity_invalid"),
            ("approval_fingerprint", SHA_CONNECTION, "support_arguments_invalid"),
            ("receipt_sha256", SHA_CONNECTION, "support_arguments_invalid"),
        ):
            invalid = SimpleNamespace(**vars(args))
            setattr(invalid, field, value)
            with self.subTest(field=field), self.assertRaisesRegex(support.SupportError, expected):
                support._validate_mode_arguments(invalid)
        pinned = SimpleNamespace(**vars(args), expected_snapshot_id="c" * 64)
        support._validate_mode_arguments(pinned)
        with self.assertRaisesRegex(support.SupportError, "expected_snapshot_id_invalid"):
            support._validate_mode_arguments(SimpleNamespace(**vars(args), expected_snapshot_id="c" * 8))
        cleanup = SimpleNamespace(**{**vars(args), "mode": "global-postgresql-restore-cleanup"})
        support._validate_mode_arguments(cleanup)
        with self.assertRaisesRegex(support.SupportError, "support_arguments_invalid"):
            support._validate_mode_arguments(SimpleNamespace(**vars(cleanup), expected_snapshot_id="c" * 64))
        unrelated = SimpleNamespace(**{**vars(args), "mode": "support-inventory"})
        with self.assertRaisesRegex(support.SupportError, "support_arguments_invalid"):
            support._validate_mode_arguments(unrelated)

    def test_pinned_restore_helper_returns_only_sanitized_receipt(self):
        source = b'''import json
def execute_protected_restore(run_id, attempt, sha, *, expected_snapshot_id):
    assert expected_snapshot_id == "c" * 64
    assert backup.__pyp_source_sha__ == sha
    assert _pyp_pinned_backup_engine_sha == sha
    assert _pyp_pinned_backup_tools_lock == "RESTIC_VERSION=0.20.0\\n"
    print("private-runtime-value", file=__import__("sys").stderr)
    print(json.dumps({"run_id": run_id, "attempt": attempt, "sha": sha, "status": "validated", "error_code": "", "snapshot_id": "c" * 64, "snapshot_created_at_utc": "2026-11-29T10:00:00.000Z", "archive_sha256": "d" * 64, "archive_size_bytes": 8192, "target_identity": "pyp-global-pg-restore-" + run_id + "-" + attempt, "started_at_utc": "2026-11-29T10:01:00.000Z", "completed_at_utc": "2026-11-29T10:01:05.000Z", "duration_ms": 5000, "postgres_version": "17.11", "schema_head": "20261128_0129", "cleanup": "verified"}))
    return 0
'''
        engine_source = b'PINNED_RESTIC_VERSION = "0.20.0"\n'
        tools_lock_source = b"RESTIC_VERSION=0.20.0\n"
        blobs = {
            support.GLOBAL_POSTGRESQL_RESTORE_HELPER: source,
            support.GLOBAL_POSTGRESQL_BACKUP_ENGINE: engine_source,
            support.GLOBAL_POSTGRESQL_BACKUP_TOOLS_LOCK: tools_lock_source,
        }

        class RestoreHost:
            @staticmethod
            def lock():
                return contextlib.nullcontext()

            @staticmethod
            def _assert_host_repository():
                return "fixed-origin"

            @staticmethod
            def _remote_main_sha():
                return SHA_MAIN

            @staticmethod
            def _git(args, *, allow_failure=False):
                if args == ["status", "--porcelain"]:
                    return 0, b""
                assert allow_failure is True
                assert args[:2] == ["cat-file", "blob"]
                sha_and_path = args[2]
                assert sha_and_path.startswith(f"{SHA_MAIN}:")
                path = sha_and_path.split(":", 1)[1]
                assert path in blobs
                return 0, blobs[path]

        result, receipt = support.SupportCoordinator(RestoreHost()).global_postgresql_restore(
            SHA_MAIN, SHA_CONNECTION, "12345", "2", cleanup=False, expected_snapshot_id="c" * 64,
        )
        self.assertEqual(result, 0)
        self.assertIn('"status":"validated"', receipt)
        self.assertNotIn("private-runtime-value", receipt)

    def test_cleanup_accepts_only_ancestor_sha_after_main_advances(self):
        current_main = "5" * 40
        source = b'''import json
def cleanup_protected_restore(run_id, attempt, sha):
    assert backup.__pyp_source_sha__ == sha
    assert _pyp_pinned_backup_engine_sha == sha
    assert _pyp_pinned_backup_tools_lock == "RESTIC_VERSION=0.20.0\\n"
    print(json.dumps({"run_id": run_id, "attempt": attempt, "sha": sha, "status": "cleanup_verified", "error_code": "", "snapshot_id": "", "snapshot_created_at_utc": "", "archive_sha256": "", "archive_size_bytes": 0, "target_identity": "pyp-global-pg-restore-" + run_id + "-" + attempt, "started_at_utc": "2026-11-29T10:01:00.000Z", "completed_at_utc": "2026-11-29T10:01:01.000Z", "duration_ms": 1000, "postgres_version": "", "schema_head": "", "cleanup": "verified"}))
    return 0
'''
        engine_source = b'PINNED_RESTIC_VERSION = "0.20.0"\n'
        tools_lock_source = b"RESTIC_VERSION=0.20.0\n"
        blobs = {
            support.GLOBAL_POSTGRESQL_RESTORE_HELPER: source,
            support.GLOBAL_POSTGRESQL_BACKUP_ENGINE: engine_source,
            support.GLOBAL_POSTGRESQL_BACKUP_TOOLS_LOCK: tools_lock_source,
        }

        class RestoreHost:
            @staticmethod
            def lock():
                return contextlib.nullcontext()

            @staticmethod
            def _assert_host_repository():
                return "fixed-origin"

            @staticmethod
            def _remote_main_sha():
                return current_main

            @staticmethod
            def _git(args, *, allow_failure=False):
                if args == ["status", "--porcelain"]:
                    return 0, b""
                if args == ["merge-base", "--is-ancestor", SHA_MAIN, current_main]:
                    return 0, b""
                assert allow_failure is True
                assert args[:2] == ["cat-file", "blob"]
                sha_and_path = args[2]
                assert sha_and_path.startswith(f"{SHA_MAIN}:")
                path = sha_and_path.split(":", 1)[1]
                assert path in blobs
                return 0, blobs[path]

        result, receipt = support.SupportCoordinator(RestoreHost()).global_postgresql_restore(
            SHA_MAIN, SHA_CONNECTION, "12345", "2", cleanup=True,
        )
        self.assertEqual(result, 0)
        self.assertIn('"status":"cleanup_verified"', receipt)

    def test_pinned_backup_engine_rejects_checkout_imports(self):
        with self.assertRaisesRegex(
            support.SupportError, "global_postgresql_backup_engine_dependency_invalid"
        ):
            support._load_pinned_global_postgresql_backup_engine(
                b"from app import mutable_checkout_dependency\n", SHA_MAIN,
            )

    def test_pinned_backup_engine_loads_the_versioned_module_source(self):
        repository = Path(__file__).resolve().parents[1]
        source = (repository / "backend" / "app" / "global_postgresql_backup.py").read_bytes()
        ast.parse(source.decode("utf-8"), feature_version=(3, 10))

        module = support._load_pinned_global_postgresql_backup_engine(source, SHA_MAIN)

        self.assertEqual(module.__pyp_source_sha__, SHA_MAIN)
        self.assertEqual(module.PINNED_RESTIC_VERSION, "0.20.0")
        self.assertTrue(callable(module.resolve_latest_validated_global_postgresql_snapshot))
        database_url, libpq_url = module._database_url_without_password(
            "postgresql+psycopg://fixture_user:synthetic-only@db.local/testdb?sslmode=require"
        )
        self.assertEqual(database_url.password, "synthetic-only")
        self.assertNotIn("synthetic-only", libpq_url.render_as_string(hide_password=False))

    def test_restore_operation_rejects_ancestor_sha_after_main_advances(self):
        class RestoreHost:
            @staticmethod
            def lock():
                return contextlib.nullcontext()

            @staticmethod
            def _assert_host_repository():
                return "fixed-origin"

            @staticmethod
            def _remote_main_sha():
                return "5" * 40

            @staticmethod
            def _git(args, *, allow_failure=False):
                assert args == ["status", "--porcelain"]
                assert allow_failure is False
                return 0, b""

        with self.assertRaisesRegex(support.SupportError, "support_main_changed"):
            support.SupportCoordinator(RestoreHost()).global_postgresql_restore(
                SHA_MAIN, SHA_CONNECTION, "12345", "2", cleanup=False,
            )

    def test_restore_receipt_parser_rejects_malformed_cleanup_type(self):
        receipt = {**_valid_restore_receipt(), "cleanup": ["untrusted"]}
        with self.assertRaisesRegex(support.SupportError, "global_postgresql_restore_receipt_invalid"):
            support._parse_global_postgresql_restore_receipt(
                json.dumps(receipt), run_id="12345", attempt="2", support_sha=SHA_MAIN,
                cleanup=False, result_code=0,
            )

    def test_restore_receipt_parser_requires_complete_validation_and_cleanup(self):
        receipt = _valid_restore_receipt()
        cases = (
            ("postgres_version", "", False, 0),
            ("schema_head", "", False, 0),
            ("error_code", "restore_internal_error", False, 0),
            ("cleanup", "unverified", False, 1),
            ("status", "validated", True, 0),
            ("snapshot_created_at_utc", "not-a-time", False, 0),
            ("archive_sha256", "private-content", False, 0),
            ("archive_size_bytes", True, False, 0),
            ("target_identity", "raw-docker-id", False, 0),
            ("started_at_utc", "2026-11-29T10:01:00+00:00", False, 0),
            ("duration_ms", True, False, 0),
        )
        for field, value, cleanup_mode, result_code in cases:
            candidate = {**receipt, field: value}
            with self.subTest(field=field, value=value), self.assertRaisesRegex(
                support.SupportError, "global_postgresql_restore_receipt_invalid"
            ):
                support._parse_global_postgresql_restore_receipt(
                    json.dumps(candidate),
                    run_id="12345",
                    attempt="2",
                    support_sha=SHA_MAIN,
                    cleanup=cleanup_mode,
                    result_code=result_code,
                )
        cleanup_receipt = {
            **receipt,
            "status": "cleanup_verified",
            "snapshot_id": "",
            "snapshot_created_at_utc": "",
            "archive_sha256": "",
            "archive_size_bytes": 0,
            "postgres_version": "",
            "schema_head": "",
        }
        for cleanup_status, cleanup_value in (
            ("cleanup_verified", "unverified"),
            ("cleanup_unverified", "verified"),
        ):
            candidate = {**cleanup_receipt, "status": cleanup_status, "cleanup": cleanup_value}
            with self.subTest(cleanup_status=cleanup_status, cleanup_value=cleanup_value), self.assertRaisesRegex(
                support.SupportError, "global_postgresql_restore_receipt_invalid"
            ):
                support._parse_global_postgresql_restore_receipt(
                    json.dumps(candidate),
                    run_id="12345",
                    attempt="2",
                    support_sha=SHA_MAIN,
                    cleanup=True,
                    result_code=1,
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
