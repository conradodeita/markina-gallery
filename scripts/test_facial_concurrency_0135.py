"""Synthetic source/runtime contracts; no Docker or production credentials needed."""

import copy
import hashlib
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import facial_concurrency_0135_contract as contract
from scripts import facial_concurrency_0135_runtime as runtime


def original(role):
    cid, image = contract.ORIGINALS[role]
    return {"Id": cid, "Name": "/markina-gallery-" + role + "-1", "Image": image,
            "Config": {"Image": image, "Hostname": "preserved-hostname", "Labels": {},
                       "Cmd": ["python", "-m", "synthetic"], "Env": ["SYNTHETIC_TEST=only"],
                       "User": "", "WorkingDir": "/app"},
            "HostConfig": {"RestartPolicy": {"Name": "unless-stopped", "MaximumRetryCount": 0},
                           "Memory": 536870912, "NanoCpus": 750000000, "PortBindings": {}, "OomKillDisable": None},
            "Mounts": [{"Type": "volume", "Name": "synthetic-references", "Destination": "/refs", "RW": True}],
            "NetworkSettings": {"Networks": {"synthetic": {"NetworkID": "a" * 64,
                                   "Aliases": [role, cid[:12]], "IPAMConfig": None}}},
            "State": {"Status": "running", "Running": True, "ExitCode": 0,
                      "Health": {"Status": "healthy"}, "StartedAt": "start"},
            "RestartCount": 0}


class ContractTests(unittest.TestCase):
    def test_configuration_equates_only_the_observed_oom_default(self):
        old = original("face-search-worker")
        new = copy.deepcopy(old)
        new["HostConfig"]["OomKillDisable"] = False
        self.assertEqual(runtime.configuration(old), runtime.configuration(new))
        self.assertNotEqual(runtime.configuration(old, legacy=True), runtime.configuration(new, legacy=True))
        new["HostConfig"]["OomKillDisable"] = True
        self.assertNotEqual(runtime.configuration(old), runtime.configuration(new))

    def test_build_reference_is_local_and_pinned_and_rejects_occupied_tag(self):
        role = "api"
        base = contract.ORIGINALS[role][1]
        with patch.object(runtime, "inspect", return_value={"Id": base}), \
                patch.object(runtime, "docker", return_value=b"") as run:
            tag = runtime.local_build_base(role, base)
            self.assertTrue(tag.startswith("pyp-facial-0135-base-api:"))
            run.assert_any_call("image", "tag", base, tag)
        with patch.object(runtime, "inspect", return_value={"Id": base}), \
                patch.object(runtime, "docker", return_value=b"sha256:foreign") as run, \
                self.assertRaisesRegex(ValueError, "tag_occupied"):
            runtime.local_build_base(role, base)
        self.assertEqual(run.call_count, 1)

    def test_exact_reviewed_patch_applies_without_other_source_changes(self):
        sources = {path: contract.git("show", contract.BASE + ":backend/" + path) for path in contract.MODULES}
        updated = contract.patched_sources("api", sources)
        self.assertEqual(set(updated), set(contract.MODULES))
        for path, content in updated.items():
            self.assertEqual(content.replace(b"\r\n", b"\n"),
                             contract.git("show", contract.PRODUCT + ":backend/" + path).replace(b"\r\n", b"\n"))
        changed = dict(sources)
        changed[contract.MODULES[0]] += b"\n# unreviewed\n"
        with self.assertRaisesRegex(ValueError, "original_source_changed"):
            contract.patched_sources("api", changed)

    def test_image_proof_rejects_dependency_or_configuration_changes(self):
        base = {"Os": "linux", "Architecture": "arm64", "RootFS": {"Layers": ["old"]}, "Config": {"Env": []}}
        candidate = copy.deepcopy(base)
        candidate["RootFS"]["Layers"].append("overlay")
        sources = dict.fromkeys(contract.MODULES, b"synthetic")
        contract.prove_image(base, candidate, sources)
        for field, value in (("Architecture", "amd64"), ("Config", {"Env": ["NEW=dependency"]}),
                             ("RootFS", {"Layers": ["different", "overlay"]})):
            drifted = {**candidate, field: value}
            with self.assertRaises(ValueError):
                contract.prove_image(base, drifted, sources)

    def test_runtime_proof_preserves_all_other_modules_assets_and_packages(self):
        before = {"modules": {path: "old" for path in contract.MODULES} | {"app/auth.py": "unchanged"},
                  "metadata": {"mode": "same"}, "packages": [["opencv", "fixed"]], "models": {"weights": "fixed"}}
        patched = {path: b"reviewed" for path in contract.MODULES}
        after = copy.deepcopy(before)
        after["modules"].update({path: hashlib.sha256(body).hexdigest() for path, body in patched.items()})
        runtime.source_proof(before, after, patched)
        for key in ("metadata", "packages", "models"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                runtime.source_proof(before, {**after, key: "changed"}, patched)
        after["modules"]["app/auth.py"] = "changed"
        with self.assertRaises(ValueError):
            runtime.source_proof(before, after, patched)

    def test_clone_preserves_resources_mounts_and_environment_and_rejects_rawtherapee(self):
        item = original("face-search-worker")
        body = runtime.clone_body(item, "sha256:" + "c" * 64, "f" * 64)
        self.assertEqual(body["HostConfig"], item["HostConfig"])
        self.assertEqual(body["Env"], item["Config"]["Env"])
        self.assertEqual(body["Cmd"], item["Config"]["Cmd"])
        self.assertEqual(body["NetworkingConfig"]["EndpointsConfig"]["synthetic"]["Aliases"], ["face-search-worker"])
        item["Name"] = "/markina-gallery-preview-adjustment-worker-1"
        with self.assertRaises(ValueError):
            runtime.clone_body(item, "sha256:" + "c" * 64, "f" * 64)

    def test_workflow_preserves_production_review_and_sha_pin(self):
        source = Path(".github/workflows/facial-concurrency-0135-publication.yml").read_text(encoding="utf-8")
        for expected in ("environment: production", "cancel-in-progress: false", "github.run_attempt == 1",
                         "verify_main_ci_evidence.py", "StrictHostKeyChecking=yes", "-- backend frontend docker"):
            self.assertIn(expected, source)
        self.assertNotIn("environment: homolog", source)


class Journal:
    fingerprint = "f" * 64

    def __init__(self):
        self.rows = []

    def begin(self, plan):
        self.rows.append({"event": "prepared", "detail": plan})

    def record(self, event, detail):
        self.rows.append({"event": event, "detail": detail})

    def read(self):
        return self.rows


@unittest.skipIf(os.name == "nt", "publicador POSIX validado em Linux/CI")
class ApprovalTests(unittest.TestCase):
    def setUp(self):
        from scripts import facial_concurrency_0135_host as host

        self.module = host
        self.request = {"support_sha": "a" * 40, "run_id": 17, "token": "synthetic-test-only",
                        "operation": "publish", "release": "f" * 64, "approval": "f" * 64}

    def test_request_binds_operation_and_both_fingerprints(self):
        self.module.validate_request(self.request, "a" * 40)
        for change in ({"approval": "e" * 64}, {"operation": "prepare"}, {"operation": "unknown"},
                       {"support_sha": "b" * 40}, {"run_id": True}, {"extra": "unreviewed"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.module.validate_request(self.request | change, "a" * 40)

    def validated(self, *, run_change=None, reviewed=True):
        approval = self.module.Approval(self.request)
        run = {"head_sha": "a" * 40, "head_branch": "main",
               "head_repository": {"full_name": "conradodeita/markina-gallery"},
               "path": self.module.WORKFLOW, "event": "workflow_dispatch", "run_attempt": 1, "status": "in_progress",
               "display_title": "Facial concurrency 0135 publish " + "f" * 64 + " " + "f" * 64}
        run.update(run_change or {})
        def get(path):
            if path == "/actions/runs/17":
                return run
            if path == "/commits/main":
                return {"sha": "a" * 40}
            if path == "/environments/production":
                return {"id": 42, "protection_rules": [{"type": "required_reviewers", "reviewers": [
                    {"type": "User", "reviewer": {"id": 132176760}}]}]}
            if path == "/actions/runs/17/approvals":
                return ([{"state": "approved", "user": {"id": 132176760},
                          "environments": [{"id": 42, "name": "production"}]}] if reviewed else [])
            raise AssertionError("unexpected GitHub route")
        approval.get = get
        with patch.object(self.module, "git", return_value=b""), \
                patch.object(approval._ci, "verify_remote", return_value=None):
            approval.validate()
        return approval

    def test_human_review_exact_run_and_current_main_required(self):
        approval = self.validated()
        approval.check()
        with self.assertRaises(ValueError):
            approval.authorize("recover", "a" * 40, "f" * 64)
        approval.get = lambda _path: {"sha": "b" * 40}
        with self.assertRaises(ValueError):
            approval.check()
        for change in ({"head_sha": "b" * 40}, {"run_attempt": 2}, {"path": "another.yml"},
                       {"display_title": "unapproved fingerprints"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.validated(run_change=change)
        with self.assertRaises(ValueError):
            self.validated(reviewed=False)


class CutoverTests(unittest.TestCase):
    def setUp(self):
        self.items = {cid: original(role) for role, (cid, _image) in contract.ORIGINALS.items()}
        self.effects = []
        self.manifest = {role: {"image": "sha256:" + str(n) * 64, "base": image}
                         for n, (role, (_cid, image)) in enumerate(contract.ORIGINALS.items(), start=1)}
        self.plan = {"product": contract.PRODUCT,
                     "roles": {role: {"configuration": runtime.configuration(self.items[cid]),
                                      "original": cid, "base": image, "candidate": self.manifest[role]["image"],
                                      "restart_policy": self.items[cid]["HostConfig"]["RestartPolicy"]}
                               for role, (cid, image) in contract.ORIGINALS.items()},
                     "schema": "20261207_0135", "peers_digest": "peers", "peers_count": 84}
        self.host = object.__new__(runtime.Host)
        self.host.collect = lambda _manifest, _staged=(): self.plan
        self.host.check = lambda: None
        self.host.schema = lambda: None
        self.host.sql = lambda _query: "0"
        self.host.drained = lambda: self.effects.append("drained")
        self.host.finish = lambda **options: self.effects.append(("http_schema_verified", options))
        self.host.healthy = lambda _cid: None

    def inspect(self, cid):
        return copy.deepcopy(self.items[cid])

    def docker(self, *args):
        command, *arguments = args
        cid = arguments[-1]
        self.effects.append((command, cid))
        row = self.items.get(cid)
        if command == "update":
            row["HostConfig"]["RestartPolicy"]["Name"] = arguments[0].split("=", 1)[1]
        elif command == "kill":
            row["State"]["Running"] = False
            row["State"]["Status"] = "exited"
        elif command == "rename":
            self.items[arguments[0]]["Name"] = "/" + arguments[1]
        elif command == "start":
            row["State"]["Running"] = True
            row["State"]["Status"] = "running"
        return b""

    def create(self, name, body):
        cid = f"{len(self.items) + 1:064x}"
        role = next(role for role in contract.ORIGINALS if body["Image"] == self.manifest[role]["image"])
        row = original(role)
        row.update(Id=cid, Name="/" + name, Image=body["Image"])
        row["Config"] = {key: value for key, value in body.items() if key not in {"HostConfig", "NetworkingConfig"}}
        row["HostConfig"] = body["HostConfig"] | {"OomKillDisable": False}
        row["State"]["Running"] = False
        row["State"]["Status"] = "created"
        self.items[cid] = row
        self.effects.append(("create", cid))
        return cid

    def test_only_reviewed_targets_stop_and_api_returns_last(self):
        journal = Journal()
        journal.fingerprint = contract.digest(self.plan)
        with patch.object(runtime, "inspect", self.inspect), patch.object(runtime, "docker", self.docker), \
                patch.object(runtime, "active_items", lambda: copy.deepcopy(self.items)), \
                patch.object(runtime, "peer_digest", lambda *_args: "peers"), \
                patch.object(runtime, "create_container", self.create):
            receipt = self.host.publish(self.manifest, journal.fingerprint, journal)
        self.assertEqual(receipt["status"], "published_verified")
        killed = [
            item[1] for item in self.effects if isinstance(item, tuple) and item[0] == "kill"]
        self.assertEqual(killed, [contract.ORIGINALS[role][0] for role in runtime.STOP_ORDER])
        first_kill = self.effects.index(("kill", killed[0]))
        self.assertEqual({cid for action, cid in self.effects[:first_kill] if action == "create"},
                         set(receipt["candidates"].values()))
        starts = [item[1] for item in self.effects if isinstance(item, tuple) and item[0] == "start"]
        self.assertEqual(starts[-1], receipt["candidates"]["api"])
        self.assertEqual(journal.rows[-1]["event"], "published_verified")
        self.assertIn("drained", self.effects)

    def test_inventory_drift_prevents_any_service_effect(self):
        with self.assertRaisesRegex(ValueError, "inventory_changed"):
            self.host.publish(self.manifest, "0" * 64, Journal())
        self.assertEqual(self.effects, [])

    def test_work_arriving_during_preflight_blocks_all_stops(self):
        journal = Journal()
        journal.fingerprint = contract.digest(self.plan)

        def collect(_manifest, staged=()):
            if staged:
                raise ValueError("facial_work_in_progress")
            return self.plan

        self.host.collect = collect
        with patch.object(runtime, "inspect", self.inspect), patch.object(runtime, "docker", self.docker), \
                patch.object(runtime, "active_items", lambda: copy.deepcopy(self.items)), \
                patch.object(runtime, "peer_digest", lambda *_args: "peers"), \
                patch.object(runtime, "create_container", self.create), \
                self.assertRaisesRegex(ValueError, "facial_work_in_progress"):
            self.host.publish(self.manifest, journal.fingerprint, journal)
        self.assertEqual([action for action, _ in self.effects], ["create"] * 4)

    def test_real_candidate_drift_preserves_live_originals_and_allows_recovery(self):
        journal = Journal()
        journal.fingerprint = contract.digest(self.plan)

        def create_with_drift(name, body):
            cid = self.create(name, body)
            if "staged-api" in name:
                self.items[cid]["HostConfig"]["OomKillDisable"] = True
            return cid

        with patch.object(runtime, "inspect", self.inspect), patch.object(runtime, "docker", self.docker), \
                patch.object(runtime, "active_items", lambda: copy.deepcopy(self.items)), \
                patch.object(runtime, "peer_digest", lambda *_args: "peers"), \
                patch.object(runtime, "create_container", create_with_drift):
            with self.assertRaisesRegex(ValueError, "candidate_configuration_changed"):
                self.host.publish(self.manifest, journal.fingerprint, journal)
            self.assertEqual([action for action, _ in self.effects], ["create"] * 4)
            proof = self.host.recovery_inventory(journal)
            receipt = self.host.recover(journal, contract.digest(proof))
        self.assertEqual(receipt["status"], "restoration_verified")
        self.assertEqual([action for action, _ in self.effects[4:]], ["rename"] * 4 + ["http_schema_verified"])
        self.assertTrue(all(self.items[cid]["State"]["Running"] for cid, _base in contract.ORIGINALS.values()))

    def test_protected_verification_of_already_restored_legacy_journal_has_no_docker_effects(self):
        role = "face-search-worker"
        api = self.items[contract.ORIGINALS["api"][0]]
        api["HostConfig"]["OomKillDisable"] = False
        self.plan["roles"]["api"]["configuration"] = runtime.configuration(api, legacy=True)
        journal = Journal()
        journal.fingerprint = contract.digest(self.plan)
        journal.begin(self.plan)
        name = "markina-gallery-" + role + "-1"
        journal.record(role + "_create_intent", name)
        old = self.items[contract.ORIGINALS[role][0]]
        cid = self.create(name, runtime.clone_body(old, self.manifest[role]["image"], journal.fingerprint))
        journal.record(role + "_candidate", cid)
        self.items[cid]["Name"] = "/" + runtime.release_name(role, journal.fingerprint, "abandoned")
        self.effects.clear()
        with patch.object(runtime, "inspect", self.inspect), patch.object(runtime, "docker", self.docker), \
                patch.object(runtime, "active_items", lambda: copy.deepcopy(self.items)), \
                patch.object(runtime, "peer_digest", lambda *_args: "current-peers"):
            proof = self.host.recovery_inventory(journal)
            self.assertTrue(proof["already_restored"])
            receipt = self.host.recover(journal, contract.digest(proof))
        self.assertEqual(receipt["status"], "restoration_verified")
        self.assertEqual(self.effects, [("http_schema_verified", {"reload_proxy": False})])

    def test_stop_timeout_never_uses_sigkill_and_restores_restart_policy(self):
        cid = contract.ORIGINALS["api"][0]
        def never_stops(*args):
            if args[0] != "kill":
                return self.docker(*args)
            self.effects.append((args[0], args[-1]))
            return b""
        with patch.object(runtime, "inspect", self.inspect), patch.object(runtime, "docker", never_stops), \
                patch.object(runtime.time, "monotonic", side_effect=[0, 121]), \
                self.assertRaisesRegex(ValueError, "stop_timeout"):
            self.host.stop(cid, Journal(), "api")
        self.assertEqual(self.items[cid]["HostConfig"]["RestartPolicy"]["Name"], "unless-stopped")

    def test_recovery_after_http_failure_restores_originals_without_deleting_candidates(self):
        journal = Journal()
        journal.fingerprint = contract.digest(self.plan)
        def fail_http():
            raise ValueError("synthetic HTTP failure after cutover")
        self.host.finish = fail_http
        with patch.object(runtime, "inspect", self.inspect), patch.object(runtime, "docker", self.docker), \
                patch.object(runtime, "active_items", lambda: copy.deepcopy(self.items)), \
                patch.object(runtime, "peer_digest", lambda *_args: "peers"), \
                patch.object(runtime, "create_container", self.create):
            with self.assertRaisesRegex(ValueError, "HTTP failure"):
                self.host.publish(self.manifest, journal.fingerprint, journal)
            proof = self.host.recovery_inventory(journal)
            self.host.finish = lambda: None
            receipt = self.host.recover(journal, contract.digest(proof))
        self.assertEqual(receipt["status"], "recovered_verified")
        self.assertEqual(len(self.items), 8)
        for role, (cid, _base) in contract.ORIGINALS.items():
            self.assertEqual(self.items[cid]["Name"], "/markina-gallery-" + role + "-1")
            self.assertTrue(self.items[cid]["State"]["Running"])
        self.assertFalse(any(item[0] == "rm" for item in self.effects if isinstance(item, tuple)))

    def test_recovery_discovers_candidate_after_lost_create_response(self):
        journal = Journal()
        journal.fingerprint = contract.digest(self.plan)
        def lost_response(name, body):
            self.create(name, body)
            raise OSError("synthetic lost response")
        with patch.object(runtime, "inspect", self.inspect), patch.object(runtime, "docker", self.docker), \
                patch.object(runtime, "active_items", lambda: copy.deepcopy(self.items)), \
                patch.object(runtime, "peer_digest", lambda *_args: "peers"), \
                patch.object(runtime, "create_container", lost_response):
            with self.assertRaises(OSError):
                self.host.publish(self.manifest, journal.fingerprint, journal)
            proof = self.host.recovery_inventory(journal)
            self.assertEqual(sum(bool(row["candidate"]) for row in proof["roles"].values()), 1)
            with self.assertRaisesRegex(ValueError, "recovery_inventory_changed"):
                self.host.recover(journal, "0" * 64)
            self.host.recover(journal, contract.digest(proof))
        self.assertTrue(all(self.items[cid]["State"]["Running"] for cid, _base in contract.ORIGINALS.values()))


if __name__ == "__main__":
    unittest.main()
