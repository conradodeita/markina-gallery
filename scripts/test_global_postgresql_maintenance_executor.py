"""POSIX real para arquivos/lock; Docker/HTTP são fronteiras sintéticas."""
import hashlib
import json
import os
import stat
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

import pytest

from scripts import global_postgresql_maintenance_executor as execution
from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_maintenance_executor import (
    MaintenanceExecutionError,
    MaintenanceExecutor,
    maintenance_plan,
)
from scripts.global_postgresql_maintenance_model import prepare_maintenance_models
from scripts.test_global_postgresql_maintenance_model import fixture

pytestmark = pytest.mark.skipif(sys.platform != "linux" or os.geteuid() != 0, reason="root Linux metadata/flock")


def sha(value):
    return hashlib.sha256(value).hexdigest()


def test_masked_paths_permutation_preserves_legacy_plan_and_raw_binding(host):
    host.install()
    legacy = deepcopy(host.plan["projection"])
    legacy["host"]["MaskedPaths"].reverse()
    host.executor._plan["projection"] = legacy
    original = deepcopy(legacy)
    item = deepcopy(host.item)
    before = execution._binding(item)
    item["HostConfig"]["MaskedPaths"].reverse()
    assert execution._binding(item) != before  # inventory proof stays byte-sensitive
    with host.executor._guard("readonly", host.executor.fingerprint):
        host.executor._verify(item, host.models.original_payload, host.plan["files"])
    assert host.executor._plan["projection"] == original
    assert not any(call[3:4] in (["stop"], ["create"], ["start"]) for call in host.calls)


@pytest.mark.parametrize("change", ["missing", "extra", "duplicate", "invalid"])
def test_masked_path_changes_still_refuse_semantic_verification(host, change):
    host.install()
    item = deepcopy(host.item)
    paths = item["HostConfig"]["MaskedPaths"]
    if change == "missing": paths.pop()
    if change == "extra": paths.append("/synthetic-extra")
    if change == "duplicate": paths.append(paths[0])
    if change == "invalid": item["HostConfig"]["MaskedPaths"] = None
    with host.executor._guard("readonly", host.executor.fingerprint), pytest.raises((ValueError, TypeError)):
        host.executor._verify(item, host.models.original_payload, host.plan["files"])


def test_syntax_literal_upstreams_are_private_loopback_mappings_only():
    candidate = b"upstream backend { server api:8000; server 127.0.0.1:8001; } server { location / { proxy_pass http://web:3000; } }"
    before = bytes(candidate)
    assert execution._syntax_hostnames(candidate) == ["api", "web"]
    assert candidate == before


class Host:
    def __init__(self, base, monkeypatch):
        self.base, self.calls, self.maintenance, self.counter = base, [], False, 0
        self.authorized, self.http_bad, self.stop_error, self.peer_changed = True, False, False, False
        self.abnormal_exit, self.syntax_error, self.replace_lock = None, False, False
        document, self.item, self.image, self.candidate = fixture()
        self.item["HostConfig"]["MaskedPaths"] = [
            "/proc/asound", "/proc/acpi", "/proc/interrupts", "/proc/kcore", "/proc/keys",
            "/proc/latency_stats", "/proc/timer_list", "/proc/timer_stats", "/proc/sched_debug",
            "/proc/scsi", "/sys/firmware", "/sys/devices/virtual/powercap",
        ]
        self.item.update(RestartCount=0)
        self.item["State"].update(Status="running", Paused=False, Restarting=False, OOMKilled=False, ExitCode=0)
        self.item["NetworkSettings"]["Networks"]["markina-gallery_internal"]["NetworkID"] = "1" * 64
        self.files = {"/etc/nginx/nginx.conf": b"synthetic-original-root", "/etc/nginx/mime.types": b"types {}",
                      "/etc/nginx/conf.d/default.conf": b"synthetic-original-server"}
        # Use the actual approved bytes from the common maintenance fixture.
        from scripts.test_global_postgresql_maintenance import ROOT, SERVER
        self.files["/etc/nginx/nginx.conf"], self.files["/etc/nginx/conf.d/default.conf"] = ROOT, SERVER
        for index, mount in enumerate(document["services"]["nginx"]["volumes"]):
            path = base / ("source-" + str(index))
            path.write_bytes(self.files[mount["target"]]); path.chmod(0o600)
            mount["source"] = str(path)
            self.item["Mounts"][index]["Source"] = str(path)
        raw = json.dumps(document).encode()
        self.models = prepare_maintenance_models(raw, self.candidate, self.image,
            expected_container_id=self.item["Id"], expected_image_id=self.item["Image"],
            expected_runtime_sha256=execution._binding(self.item)["configuration"],
            expected_model_sha256=sha(raw), observe=lambda: deepcopy(self.item),
            resolve_compose=lambda text: bridge._decode_compose_literals(json.loads(text)))
        self.peer = deepcopy(self.item)
        self.peer["Id"] = "e" * 64
        self.peer["Config"]["Labels"]["com.docker.compose.service"] = "api"
        self.plan = maintenance_plan("a" * 40, self.models, self.candidate, self.item,
                                    {"markina-gallery_internal": "1" * 64},
                                    {path: sha(value) for path, value in self.files.items()},
                                    {self.peer["Id"]: execution._binding(self.peer)})
        self.executor = MaintenanceExecutor(self.plan, authorize=lambda *_: self.authorized)
        monkeypatch.setattr(self.executor, "_run", self.run)

    def record(self):
        return json.loads((self.executor.directory / "journal.json").read_text())

    def run(self, args, input_text=None, timeout=45):
        self.calls.append(args)
        if args[0] == "/usr/bin/curl":
            if self.http_bad:
                return "200"
            return "200" if args[-1].endswith("/healthz") or not self.maintenance else "503"
        assert args[:3] == execution.DOCKER
        command = args[3:]
        if command[:2] == ["container", "ls"]:
            if "--filter" in command:
                assert command[-1] == "id=" + "f" * 64
                return ""
            return self.item["Id"] + "\n" + self.peer["Id"]
        if command[0] == "inspect":
            if len(command) == 2 and command[1] == "f" * 64:
                return json.dumps([self.syntax])
            if self.peer_changed:
                self.peer["Config"]["Env"].append("OTHER=changed")
                self.peer_changed = False
            return json.dumps([self.item, self.peer])
        if command[:2] == ["network", "inspect"]:
            return json.dumps([{"Name": "markina-gallery_internal", "Id": "1" * 64}])
        if command[:2] == ["image", "inspect"]:
            return json.dumps([self.image])
        if command[0] == "exec":
            if command[2] == "sha256sum":
                value = self.candidate.payload if self.maintenance and command[3] == execution.ROOT_TARGET else self.files[command[3]]
                return sha(value) + "  " + command[3] + "\n"
            assert command[2:] == ["nginx", "-t"]
            if self.maintenance and not self.peer["State"]["Running"]:
                raise ValueError("synthetic-upstream-api-unresolvable")
            return ""
        if command[0] == "create":
            assert self.record()["phase"] == "syntax_create_attempted"
            capabilities = {command[index + 1] for index, arg in enumerate(command) if arg == "--cap-add"}
            assert capabilities == {"CHOWN", "DAC_READ_SEARCH"}
            assert command[command.index("--network") + 1] == "none" and "--read-only" in command
            assert command[command.index("--cap-drop") + 1] == "ALL"
            name = command[command.index("--name") + 1]
            self.syntax = {"Id": "f" * 64, "Name": "/" + name,
                           "Config": {"Labels": {"io.pickyourpic.b1-syntax": self.executor.fingerprint}},
                           "State": {"Running": False, "Status": "exited", "ExitCode": 0, "OOMKilled": False}}
            return "f" * 64
        if command[0] == "start":
            assert self.record()["phase"] == "syntax_start_attempted"
            assert command == ["start", "--attach", "f" * 64]
            if self.syntax_error:
                raise ValueError("synthetic-private-syntax-error")
            return ""
        if command[0] == "rm":
            assert self.record()["phase"] == "syntax_cleanup_attempted"
            assert command == ["rm", "f" * 64]
            if self.replace_lock:
                execution.LOCK.rename(execution.LOCK.with_suffix(".old"))
                execution.LOCK.touch(mode=0o600)
            return ""
        if command[0] == "stop":
            assert self.record()["phase"].endswith("_stop_attempted")
            assert command == ["stop", "--timeout", "-1", self.item["Id"]]
            if self.stop_error:
                raise ValueError("synthetic-private-secret")
            self.item["State"].update(Running=False, Status="exited")
            if self.abnormal_exit == "oom": self.item["State"]["OOMKilled"] = True
            if self.abnormal_exit == "exit": self.item["State"]["ExitCode"] = 137
            if self.abnormal_exit == "restart": self.item["RestartCount"] = 1
            self.item["NetworkSettings"]["Networks"]["markina-gallery_internal"]["NetworkID"] = ""
            return self.item["Id"]
        if command[0] == "compose":
            assert command[1:7] == ["-p", "markina-gallery", "--project-directory", "/opt/markina-gallery", "-f", "-"]
            document = json.loads(input_text)
            if command[7:] == ["config", "--format", "json"]:
                return json.dumps(bridge._decode_compose_literals(document))
            assert command[7:] == ["up", "-d", "--no-deps", "--no-build", "--pull", "never", "--force-recreate", "nginx"]
            assert self.record()["phase"].endswith("_recreate_attempted")
            self.counter += 1
            self.item["Id"] = str(self.counter) * 64
            self.item["Config"]["Hostname"] = document["services"]["nginx"].get("hostname", self.item["Id"][:12])
            self.item["State"].update(Running=True, Status="running")
            self.item["NetworkSettings"]["Networks"]["markina-gallery_internal"]["NetworkID"] = "1" * 64
            for index, mount in enumerate(document["services"]["nginx"]["volumes"]):
                self.item["Mounts"][index]["Source"] = mount["source"]
            self.maintenance = self.counter % 2 == 1
            return ""
        pytest.fail("unexpected command: " + command[0])

    def install(self):
        return self.executor.install(self.models, self.candidate, approval=self.executor.fingerprint)


@pytest.fixture
def host(monkeypatch):
    # Real root-owned ancestors; /tmp would deliberately fail the contract.
    base = Path(tempfile.mkdtemp(prefix="pyp-maintenance-fixture-", dir="/root"))
    base.chmod(0o700)
    root = base / "b1-maintenance"; root.mkdir(mode=0o700)
    lock = base / "production-release.lock"; lock.touch(mode=0o600)
    monkeypatch.setattr(execution, "ROOT", root)
    monkeypatch.setattr(execution, "LOCK", lock)
    monkeypatch.setattr(bridge, "PROJECT_ROOT", base)
    # The production path is part of the model contract. Remap only its fixture
    # location in source reads, not the approved model or the asserted commands.
    original_sources = MaintenanceExecutor._sources

    def sources(self, model, hashes):
        document = json.loads(model)
        for mount in document["services"]["nginx"]["volumes"]:
            if mount["source"].startswith("/var/lib/markina-gallery/b1-maintenance/"):
                mount["source"] = str(self.directory / "nginx.conf")
        return original_sources(self, json.dumps(document).encode(), hashes)
    monkeypatch.setattr(MaintenanceExecutor, "_sources", sources)
    yield Host(base, monkeypatch)
    import shutil
    assert base.parent == Path("/root") and base.name.startswith("pyp-maintenance-fixture-")
    shutil.rmtree(base)


def test_private_install_and_apply_reverse_roundtrip_with_attempts_before_commands(host):
    receipt = host.install()
    assert receipt["installed"] and receipt["services_modified"] is False
    assert stat.S_IMODE(host.executor.directory.stat().st_mode) == 0o700
    for file in host.executor.directory.iterdir():
        info = file.stat()
        assert stat.S_IMODE(info.st_mode) == 0o600 and info.st_uid == info.st_gid == 0 and info.st_nlink == 1
    result = host.executor.apply(approval=host.executor.fingerprint)
    assert result["maintenance_verified"] is True and result["migration_authorized"] is False
    result = host.executor.reverse(approval=host.executor.fingerprint)
    assert result["phase"] == "restored_verified" and result["maintenance_verified"] is False
    assert host.counter == 2


def test_drain_recheck_uses_prior_syntax_proof_after_api_upstream_stops(host, monkeypatch):
    host.install()
    host.executor.apply(approval=host.executor.fingerprint)
    assert any(call[3] == "exec" and call[-2:] == ["nginx", "-t"] for call in host.calls)

    host.calls.clear()
    host.peer["State"].update(Running=False, Status="exited")
    monkeypatch.setattr(host.executor, "_collect", lambda **_: host.item)
    original_verify = host.executor._verify
    syntax_modes = []

    def verify(item, model, hashes, *, check_syntax=True):
        syntax_modes.append(check_syntax)
        return original_verify(item, model, hashes, check_syntax=check_syntax)

    monkeypatch.setattr(host.executor, "_verify", verify)
    with host.executor._guard("quiesce", host.executor.fingerprint):
        assert host.executor._active_for_writers({"api": host.peer["Id"]}) is True

    assert syntax_modes == [False]
    assert not any(call[3] == "exec" and call[-2:] == ["nginx", "-t"] for call in host.calls)
    assert any(call[3] == "exec" and call[5] == "sha256sum" for call in host.calls)
    assert any(call[0] == "/usr/bin/curl" for call in host.calls)


def test_uncertain_stop_cannot_be_retried_and_does_not_recreate(host):
    host.install(); host.stop_error = True
    with pytest.raises(MaintenanceExecutionError) as error:
        host.executor.apply(approval=host.executor.fingerprint)
    assert error.value.receipt["phase"] == "apply_stop_attempted"
    assert "synthetic-private" not in str(error.value)
    assert host.counter == 0
    with pytest.raises(MaintenanceExecutionError):
        host.executor.apply(approval=host.executor.fingerprint)
    assert len([call for call in host.calls if call[3:4] == ["stop"]]) == 1


def test_public_503_missing_refuses_success_and_no_automatic_reversal(host):
    host.install(); host.http_bad = True
    with pytest.raises(MaintenanceExecutionError):
        host.executor.apply(approval=host.executor.fingerprint)
    assert host.record()["phase"] == "apply_recreate_attempted" and host.counter == 1
    with pytest.raises(MaintenanceExecutionError):
        host.executor.reverse(approval=host.executor.fingerprint)
    assert host.counter == 1


@pytest.mark.parametrize("kind", ["fingerprint", "denied", "occupied_lock", "tamper", "link", "peer", "source"])
def test_invalid_preconditions_never_stop_the_proxy(host, kind):
    host.install()
    approval = host.executor.fingerprint
    descriptor = None
    if kind == "fingerprint": approval = "0" * 64
    if kind == "denied": host.authorized = False
    if kind == "occupied_lock":
        import fcntl
        descriptor = os.open(execution.LOCK, os.O_RDWR)
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if kind == "tamper": (host.executor.directory / "nginx.conf").write_bytes(b"changed")
    if kind == "link":
        path = host.executor.directory / "nginx.conf"
        path.rename(path.with_suffix(".saved")); path.symlink_to(path.with_suffix(".saved"))
    if kind == "peer": host.peer_changed = True
    if kind == "source": (host.base / "source-0").write_bytes(b"changed")
    try:
        with pytest.raises(MaintenanceExecutionError):
            host.executor.apply(approval=approval)
    finally:
        if descriptor is not None: os.close(descriptor)
    assert not any(call[3:4] == ["stop"] for call in host.calls)


def test_existing_installation_is_never_overwritten(host):
    host.install()
    before = (host.executor.directory / "plan.json").read_bytes()
    with pytest.raises(MaintenanceExecutionError): host.install()
    assert (host.executor.directory / "plan.json").read_bytes() == before


def test_migration_and_writers_are_absent_from_commands(host):
    host.install(); host.executor.apply(approval=host.executor.fingerprint)
    for command in host.calls:
        assert not any(word in command for word in ("kill", "restart", "down", "migrate", "--force"))


@pytest.mark.parametrize("kind", ["oom", "exit", "restart"])
def test_abnormal_proxy_exit_never_recreates(host, kind):
    host.install(); host.abnormal_exit = kind
    with pytest.raises(MaintenanceExecutionError):
        host.executor.apply(approval=host.executor.fingerprint)
    assert host.record()["phase"] == "apply_stop_attempted" and host.counter == 0


@pytest.mark.parametrize("kind", ["syntax", "lock_replaced"])
def test_syntax_failure_or_lock_replacement_prevents_real_proxy_stop(host, kind):
    host.install()
    host.syntax_error = kind == "syntax"
    host.replace_lock = kind == "lock_replaced"
    with pytest.raises(MaintenanceExecutionError):
        host.executor.apply(approval=host.executor.fingerprint)
    assert not any(call[3:4] == ["stop"] for call in host.calls)


def test_journal_write_failure_prevents_command(host, monkeypatch):
    host.install()
    original = bridge._write_private_file

    def fail(path, value):
        if path.name.startswith(".journal-"):
            raise OSError("synthetic-private-error")
        return original(path, value)
    monkeypatch.setattr(bridge, "_write_private_file", fail)
    with pytest.raises(MaintenanceExecutionError):
        host.executor.apply(approval=host.executor.fingerprint)
    assert not any(call[3:4] in (["create"], ["stop"]) for call in host.calls)


def test_same_executor_nested_guard_preserves_outer_lock_through_roundtrip(host):
    with host.executor._guard("publication", host.executor.fingerprint):
        descriptor = host.executor._lock_descriptor
        host.install()
        host.executor.apply(approval=host.executor.fingerprint)
        host.executor.reverse(approval=host.executor.fingerprint)
        assert host.executor._lock_descriptor == descriptor
        host.executor._check_lock()
    assert host.executor._lock_descriptor is None
