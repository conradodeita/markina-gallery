"""Manutenção B1 local protegida; sem CLI ou autorização remota implícita."""
from __future__ import annotations

import hashlib
import ipaddress
import json
import math
import os
import re
import stat
import sys
import time
import uuid
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path

from scripts import global_postgresql_writer_models as private_files
from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_backup_runtime import WRITERS
from scripts.global_postgresql_host_observation import lifecycle_configuration
from scripts.global_postgresql_maintenance_model import (
    ROOT_TARGET,
    TARGETS,
    prove_nginx_model,
)
from scripts.nginx_compose_provenance import configuration_projection

ROOT = Path("/var/lib/markina-gallery/b1-maintenance")
LOCK = Path("/var/lib/markina-gallery/deploy-state/production-release.lock")
DOCKER = ["/usr/bin/docker", "--host", "unix:///var/run/docker.sock"]
HTTP_ORIGINS = ("http://127.0.0.1:8080", "https://markina.pickyourpic.com.br")
PHASES = {"prepared", "syntax_create_attempted", "syntax_start_attempted", "syntax_cleanup_attempted",
          "apply_stop_attempted", "apply_recreate_attempted", "reverse_stop_attempted",
          "reverse_recreate_attempted", "maintenance_verified", "restored_verified"}


class MaintenanceExecutionError(ValueError):
    def __init__(self, code, phase):
        self.receipt = {"status": "refused", "error_code": code, "phase": phase,
                        "migration_authorized": False}
        super().__init__(code)


def _require(condition):
    if not condition:
        raise ValueError("maintenance_evidence_invalid")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _binding(item):
    return bridge.adoption_runtime_binding({"nginx": item})["nginx"]


def _projection(item):
    value = configuration_projection(item)
    # Endpoint aliases include engine-generated IDs. Semantic proof and pinned
    # network IDs verify them separately rather than discarding unknown aliases.
    value.pop("networks")
    return _canonical_projection(value)


def _canonical_projection(value):
    value = deepcopy(value)
    if "MaskedPaths" in value["host"]:
        paths = value["host"]["MaskedPaths"]
        _require(isinstance(paths, list) and all(isinstance(path, str) for path in paths)
                 and len(paths) == len(set(paths)))
        value["host"]["MaskedPaths"] = sorted(paths)
    return value


def _syntax_hostnames(payload):
    """Resolve literal upstream names only in the isolated nginx -t container.

    No production DNS/network or candidate bytes are changed. Unsupported
    syntax still fails nginx -t rather than enabling network access.
    """
    text = payload.decode("utf-8")
    hosts = set(re.findall(r"\bproxy_pass\s+https?://([A-Za-z0-9][A-Za-z0-9_.-]{0,252})(?=[:/;\s])", text))
    hosts.update(re.findall(r"\bserver\s+([A-Za-z0-9][A-Za-z0-9_.-]{0,252})(?=[:;\s])", text))
    result = []
    for host in sorted(hosts):
        try:
            ipaddress.ip_address(host)
        except ValueError:
            result.append(host)
    _require(len(result) <= 32)
    return result


def maintenance_plan(sha, models, candidate, original, network_ids, file_sha256, peers):
    """Private plan only. The protected caller authenticates provenance/approval."""
    _require(isinstance(sha, str) and re.fullmatch(r"[a-f0-9]{40}", sha)
             and isinstance(network_ids, dict) and network_ids
             and set(file_sha256) == TARGETS
             and all(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value)
                     for value in [*file_sha256.values(), *network_ids.values()]))
    summary = models.summary
    _require(_binding(original)["configuration"] == summary["runtime_sha256"]
             and candidate.summary["candidate_sha256"] == summary["candidate_sha256"]
             and file_sha256[ROOT_TARGET] == summary["original_sha256"]
             and file_sha256["/etc/nginx/conf.d/default.conf"] == summary["server_sha256"]
             and _sha(models.original_payload) == summary["source_model_sha256"]
             and _sha(models.candidate_payload) == summary["candidate_model_sha256"]
             and set(network_ids) == set(original["NetworkSettings"]["Networks"])
             and all(original["NetworkSettings"]["Networks"][name]["NetworkID"] == ident
                     for name, ident in network_ids.items())
             and isinstance(peers, dict) and original["Id"] not in peers)
    return {"version": 1, "sha": sha, "binding": _binding(original),
            "projection": _projection(original), "networks": deepcopy(network_ids),
            "files": deepcopy(file_sha256), "models": summary, "peers": deepcopy(peers),
            "syntax_hosts": _syntax_hostnames(candidate.payload)}


class MaintenanceExecutor:
    """Root-only library with a trusted authorization boundary, not an SSH entrypoint.

    authorize(operation, sha, fingerprint) must validate real CI/main/environment
    approval in the protected caller; a user-provided JSON boolean is not proof.
    """

    def __init__(self, plan, *, authorize):
        self._plan = deepcopy(plan)
        self._authorize = authorize
        self.fingerprint = bridge.digest(plan)
        candidate = plan["models"]["candidate_sha256"]
        _require(re.fullmatch(r"[a-f0-9]{64}", candidate) is not None)
        execution_sha = plan["models"].get("execution_sha")
        _require(execution_sha is None or execution_sha == plan["sha"])
        self.directory = ROOT / (candidate + ("-" + execution_sha if execution_sha is not None else ""))
        self.phase = "not_started"
        self._lock_descriptor = None

    def __repr__(self):
        return "MaintenanceExecutor(private_plan=True)"

    def _run(self, args, *, input_text=None, timeout=45):
        return bridge._run(args, input_text=input_text, timeout=timeout,
                           max_output=8 * 1024 * 1024)

    def _docker(self, args, **options):
        self._check_lock()
        return self._run([*DOCKER, *args], **options)

    def _check_lock(self):
        _require(self._lock_descriptor is not None)
        actual = os.fstat(self._lock_descriptor)
        named = LOCK.lstat()
        _require(not stat.S_ISLNK(named.st_mode) and named.st_nlink == 1
                 and stat.S_IMODE(named.st_mode) == 0o600
                 and (actual.st_dev, actual.st_ino) == (named.st_dev, named.st_ino))

    @contextmanager
    def _guard(self, operation, approval, *, authorization_fingerprint=None):
        descriptor = None
        owns_lock = self._lock_descriptor is None
        try:
            _require(sys.platform == "linux" and os.geteuid() == os.getegid() == 0)
            expected_approval = authorization_fingerprint or self.fingerprint
            _require(approval == expected_approval)
            try:
                authorized = self._authorize(operation, self._plan["sha"], expected_approval)
            except Exception:  # noqa: BLE001 - authorization errors may contain private context
                authorized = False
            _require(authorized is True)
            if not owns_lock:
                self._check_lock()
                yield
                return
            import fcntl
            bridge._validate_tree_no_symlink(LOCK)
            metadata = LOCK.lstat()
            _require(stat.S_ISREG(metadata.st_mode) and metadata.st_nlink == 1
                     and stat.S_IMODE(metadata.st_mode) == 0o600
                     and metadata.st_uid in {0, bridge.PROJECT_ROOT.stat().st_uid})
            descriptor = os.open(LOCK, os.O_RDWR | os.O_NOFOLLOW)
            actual = os.fstat(descriptor)
            _require((actual.st_dev, actual.st_ino) == (metadata.st_dev, metadata.st_ino))
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            named = LOCK.lstat()
            _require((actual.st_dev, actual.st_ino) == (named.st_dev, named.st_ino))
            self._lock_descriptor = descriptor
            yield
        except (Exception, KeyboardInterrupt, SystemExit):  # noqa: BLE001 - sanitize every operational boundary
            raise MaintenanceExecutionError("b1_maintenance_execution_refused", self.phase) from None
        finally:
            if owns_lock:
                self._lock_descriptor = None
            if descriptor is not None:
                os.close(descriptor)

    def _read(self, path):
        bridge._validate_tree_no_symlink(path)
        named = bridge._root_metadata(path, mode=0o600)
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(descriptor, "rb") as stream:
            actual = os.fstat(stream.fileno())
            _require((actual.st_dev, actual.st_ino, actual.st_size) ==
                     (named.st_dev, named.st_ino, named.st_size) and actual.st_size <= 8 * 1024 * 1024)
            value = stream.read(8 * 1024 * 1024 + 1)
            _require(len(value) == actual.st_size)
            return value

    def _collect(self, *, changing_writers=None):
        ids = self._docker(["container", "ls", "--all", "--quiet", "--no-trunc"]).split()
        _require(ids and len(ids) <= 256 and len(set(ids)) == len(ids)
                 and all(re.fullmatch(r"[a-f0-9]{64}", cid) for cid in ids))
        items = json.loads(self._docker(["inspect", *ids]))
        _require(isinstance(items, list) and {item["Id"] for item in items} == set(ids))
        targets = [item for item in items if item["Config"].get("Labels", {}).get("com.docker.compose.project")
                   == "markina-gallery" and item["Config"].get("Labels", {}).get("com.docker.compose.service") == "nginx"]
        _require(len(targets) == 1)
        target = targets[0]
        peers = {item["Id"]: _binding(item) for item in items if item["Id"] != target["Id"]}
        ignored = set()
        if changing_writers is not None:
            _require(set(changing_writers) == WRITERS and len(set(changing_writers.values())) == len(WRITERS)
                     and set(changing_writers.values()) <= set(self._plan["peers"]))
            for role, cid in changing_writers.items():
                selected = [item for item in items if item["Id"] == cid]
                _require(len(selected) == 1)
                labels = selected[0]["Config"]["Labels"]
                _require(labels.get("com.docker.compose.service") == role
                         and re.fullmatch(r"markina-gallery(?:-[a-z0-9-]+)?",
                                          labels.get("com.docker.compose.project", "")))
            ignored = set(changing_writers.values())
        _require(set(peers) == set(self._plan["peers"])
                 and all(peers[cid] == expected for cid, expected in self._plan["peers"].items() if cid not in ignored))
        for name, ident in self._plan["networks"].items():
            network = json.loads(self._docker(["network", "inspect", name]))
            _require(len(network) == 1 and network[0]["Name"] == name and network[0]["Id"] == ident)
        endpoints = target["NetworkSettings"]["Networks"]
        _require(set(endpoints) == set(self._plan["networks"]))
        for name, endpoint in endpoints.items():
            _require(endpoint["NetworkID"] == self._plan["networks"][name]
                     or (not target["State"]["Running"] and endpoint["NetworkID"] == ""))
        return target

    def _resolve(self, payload):
        return json.loads(self._docker(["compose", "-p", "markina-gallery", "--project-directory",
                                       "/opt/markina-gallery", "-f", "-", "config", "--format", "json"],
                                      input_text=payload.decode()))

    def _verify(self, item, model, hashes, *, check_syntax=True):
        resolved = self._resolve(model)
        image = json.loads(self._docker(["image", "inspect", self._plan["binding"]["image_id"]]))[0]
        prove_nginx_model(resolved, item, image)
        _require(_projection(item) == _canonical_projection(self._plan["projection"]))
        for path, expected in hashes.items():
            value = self._docker(["exec", item["Id"], "sha256sum", path])
            _require(value.strip() == expected + "  " + path)
        if check_syntax:
            self._docker(["exec", item["Id"], "nginx", "-t"])

    def _sources(self, model, hashes):
        service = json.loads(model)["services"]["nginx"]
        for mount in service["volumes"]:
            path = Path(mount["source"])
            bridge._validate_tree_no_symlink(path)
            bridge._read_private_copy_source(path, hashes[mount["target"]], max_size=1024 * 1024)

    def _load(self):
        private_files._private_directory(ROOT)
        private_files._private_directory(self.directory)
        _require(json.loads(self._read(self.directory / "plan.json")) == self._plan)
        files = {name: self._read(self.directory / name) for name in
                 ("original.compose.json", "candidate.compose.json", "nginx.conf")}
        _require(_sha(files["original.compose.json"]) == self._plan["models"]["source_model_sha256"]
                 and _sha(files["candidate.compose.json"]) == self._plan["models"]["candidate_model_sha256"]
                 and _sha(files["nginx.conf"]) == self._plan["models"]["candidate_sha256"])
        journal = json.loads(self._read(self.directory / "journal.json"))
        _require(journal["fingerprint"] == self.fingerprint and journal["sha"] == self._plan["sha"]
                 and journal.get("phase") in PHASES)
        self.phase = journal["phase"]
        return files, journal

    def _record(self, phase, **values):
        self._check_lock()
        self.phase = phase
        receipt = {"phase": phase, "sha": self._plan["sha"], "fingerprint": self.fingerprint,
                   "migration_authorized": False, **values}
        temporary = self.directory / (".journal-" + uuid.uuid4().hex)
        bridge._write_private_file(temporary, json.dumps(receipt, sort_keys=True).encode())
        os.replace(temporary, self.directory / "journal.json")
        private_files._sync_directory(self.directory)
        return receipt

    def install(self, models, candidate, *, approval):
        with self._guard("install", approval):
            private_files._private_directory(ROOT)  # root provisioned separately
            item = self._collect()
            _require(_binding(item) == self._plan["binding"]
                     and models.summary == self._plan["models"])
            _require(_sha(models.original_payload) == self._plan["models"]["source_model_sha256"]
                     and _sha(models.candidate_payload) == self._plan["models"]["candidate_model_sha256"]
                     and _sha(candidate.payload) == self._plan["models"]["candidate_sha256"])
            self._verify(item, models.original_payload, self._plan["files"])
            self._sources(models.original_payload, self._plan["files"])
            _require(bridge.digest(self._resolve(models.candidate_payload))
                     == self._plan["models"]["candidate_resolved_sha256"])
            stage = ROOT / (".staging-" + uuid.uuid4().hex)
            stage.mkdir(mode=0o700)
            payloads = {"plan.json": json.dumps(self._plan, sort_keys=True).encode(),
                        "original.compose.json": models.original_payload,
                        "candidate.compose.json": models.candidate_payload, "nginx.conf": candidate.payload,
                        "journal.json": json.dumps({"phase": "prepared", "sha": self._plan["sha"],
                                                    "fingerprint": self.fingerprint,
                                                    "migration_authorized": False}).encode()}
            for name, value in payloads.items():
                bridge._write_private_file(stage / name, value)
                bridge._root_metadata(stage / name, mode=0o600)
            _require(_binding(self._collect()) == self._plan["binding"])
            private_files._sync_directory(stage)
            private_files._publish_no_replace(stage, self.directory)
            private_files._sync_directory(ROOT)
            self.phase = "prepared"
            return {"phase": "prepared", "fingerprint": self.fingerprint,
                    "installed": True, "services_modified": False}

    def _syntax(self):
        name = "pyp-b1-maintenance-check-" + uuid.uuid4().hex
        service = json.loads(self._read(self.directory / "candidate.compose.json"))["services"]["nginx"]
        args = ["create", "--name", name, "--label", "io.pickyourpic.b1-syntax=" + self.fingerprint,
                "--network", "none", "--read-only", "--cap-drop", "ALL", "--cap-add", "CHOWN",
                "--cap-add", "DAC_READ_SEARCH",
                "--security-opt", "no-new-privileges", "--memory", "64m", "--cpus", "0.5",
                "--pids-limit", "64", "--restart", "no", "--pull", "never", "--entrypoint", "nginx"]
        for path in ("/var/cache/nginx", "/var/run", "/var/log/nginx"):
            args += ["--tmpfs", path + ":rw,nosuid,noexec,size=16m"]
        hosts = self._plan["syntax_hosts"]
        _require(isinstance(hosts, list) and len(hosts) <= 32
                 and all(isinstance(host, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,252}", host)
                         for host in hosts))
        for host in hosts:
            args += ["--add-host", host + ":127.0.0.1"]
        for mount in service["volumes"]:
            _require("," not in mount["source"] and "," not in mount["target"])
            args += ["--mount", "type=bind,src=" + mount["source"] + ",dst=" + mount["target"] + ",readonly"]
        args += [self._plan["binding"]["image_id"], "-t"]
        self._record("syntax_create_attempted", syntax_name=name)
        cid = self._docker(args).strip()
        _require(re.fullmatch(r"[a-f0-9]{64}", cid) is not None)
        self._record("syntax_start_attempted", syntax_id=cid)
        self._docker(["start", "--attach", cid])
        item = json.loads(self._docker(["inspect", cid]))[0]
        _require(item["Id"] == cid and item["Name"] == "/" + name
                 and item["Config"]["Labels"]["io.pickyourpic.b1-syntax"] == self.fingerprint
                 and not item["State"]["Running"] and item["State"]["Status"] == "exited"
                 and item["State"]["ExitCode"] == 0 and not item["State"]["OOMKilled"])
        self._record("syntax_cleanup_attempted", syntax_id=cid)
        self._docker(["rm", cid])
        _require(not self._docker(["container", "ls", "--all", "--quiet", "--no-trunc",
                                  "--filter", "id=" + cid]).strip())

    def _http(self, maintenance):
        routes = (("/healthz", 200), ("/", 503), ("/api/admin/overview", 503)) if maintenance else (
            ("/healthz", 200), ("/", 200), ("/api/health", 200))
        for origin in HTTP_ORIGINS:
            for path, code in routes:
                actual = self._run(["/usr/bin/curl", "--silent", "--show-error", "--max-time", "15",
                                    "--output", "/dev/null", "--write-out", "%{http_code}", origin + path])
                _require(actual == str(code))

    def _active_for_writers(self, writer_ids):
        """Only the host drain adapter may use this scoped peer transition.

        That adapter must revalidate every changing writer through HostObservation;
        this is never a replacement approval for new containers or reverse().
        """
        files, journal = self._load()
        _require(self.phase == "maintenance_verified")
        item = self._collect(changing_writers=writer_ids)
        _require(_binding(item) == journal["binding"])
        # apply() already proved the candidate syntax while every upstream was
        # available. During drain, a stopped writer can make nginx -t fail only
        # because its static upstream name no longer resolves; keep checking the
        # exact model, files, hashes, binding and maintenance HTTP response.
        self._verify(item, files["candidate.compose.json"],
                     {**self._plan["files"], ROOT_TARGET: self._plan["models"]["candidate_sha256"]},
                     check_syntax=False)
        self._http(True)
        return True

    def _replace(self, maintenance, approval, timeout_seconds, *, publication=None, recovery=None):
        operation = "apply" if maintenance else "reverse"
        fingerprint = None
        collect = self._collect
        if publication is not None:
            from scripts.global_postgresql_publication_executor import (
                PublicationExecutor,
            )
            _require(not maintenance and isinstance(publication, PublicationExecutor)
                     and publication._maintenance is self
                     and publication._load()[1]["phase"] == "reopen_attempted")
            operation = "reverse-publication"
            fingerprint = publication._program.fingerprint
            def collect():
                target, peers = publication._publication_inventory(final=True)
                _require(peers == publication._load()[1]["final_peers"])
                return target
        if recovery is not None:
            from scripts.post_b1_ui_release import PostB1Executor

            executor, context, parked, approved_peers = recovery
            _require(publication is None and not maintenance and type(executor) is PostB1Executor
                     and executor._maintenance is self and bridge.digest(context) == approval)
            recovery_record = json.loads(self._read(executor.directory / "recovery.json"))
            _require(recovery_record["phase"] == "proxy_reverse_attempted"
                     and recovery_record["fingerprint"] == approval
                     and recovery_record["peer_digest"] == bridge.digest(approved_peers))
            operation, fingerprint = "reverse-recovery", approval

            def collect():
                target, peers = executor._recovered_peers(context, parked)
                _require(peers == approved_peers)
                return target
        with self._guard(operation, approval, authorization_fingerprint=fingerprint):
            _require(type(timeout_seconds) is int and 0 < timeout_seconds <= 300)
            files, journal = self._load()
            _require(self.phase == ("prepared" if maintenance else "maintenance_verified"))
            item = collect()
            expected = self._plan["binding"] if maintenance else journal["binding"]
            _require(_binding(item) == expected)
            old = files["original.compose.json" if maintenance else "candidate.compose.json"]
            new = files["candidate.compose.json" if maintenance else "original.compose.json"]
            original_hashes = self._plan["files"]
            candidate_hashes = {**original_hashes, ROOT_TARGET: self._plan["models"]["candidate_sha256"]}
            self._sources(files["original.compose.json"], original_hashes)
            self._sources(files["candidate.compose.json"], candidate_hashes)
            self._verify(item, old, original_hashes if maintenance else candidate_hashes)
            # Check both model resolutions and all hashes before any proxy stop.
            for name, key in (("original.compose.json", "original_resolved_sha256"),
                              ("candidate.compose.json", "candidate_resolved_sha256")):
                _require(bridge.digest(self._resolve(files[name])) == self._plan["models"][key])
            if maintenance:
                self._syntax()
            _require(_binding(collect()) == expected)
            stable = lifecycle_configuration(item)
            # Preserve the maintenance journal's existing phase vocabulary.
            journal_operation = "apply" if maintenance else "reverse"
            self._record(journal_operation + "_stop_attempted", binding=expected)
            self._docker(["stop", "--timeout", "-1", item["Id"]], timeout=timeout_seconds)
            stopped = collect()
            _require(stopped["Id"] == item["Id"] and lifecycle_configuration(stopped) == stable
                     and not stopped["State"]["Running"] and stopped["State"]["Status"] == "exited"
                     and stopped["State"]["ExitCode"] == 0 and not stopped["State"]["OOMKilled"]
                     and stopped["RestartCount"] == item["RestartCount"])
            self._record(journal_operation + "_recreate_attempted", binding=expected)
            self._docker(["compose", "-p", "markina-gallery", "--project-directory", "/opt/markina-gallery",
                          "-f", "-", "up", "-d", "--no-deps", "--no-build", "--pull", "never",
                          "--force-recreate", "nginx"], input_text=new.decode(), timeout=timeout_seconds)
            deadline, previous = time.monotonic() + timeout_seconds, None
            while True:
                current = collect()
                now = time.monotonic()
                _require(math.isfinite(now) and (previous is None or now >= previous) and now < deadline)
                previous = now
                state = current["State"]
                _require(current["Id"] != item["Id"] and state["Running"]
                         and not state.get("Paused") and not state.get("Restarting")
                         and not state["OOMKilled"] and current["RestartCount"] == 0)
                if state.get("Health", {}).get("Status") == "healthy":
                    break
                time.sleep(min(1.0, deadline - now))
            self._verify(current, new, candidate_hashes if maintenance else original_hashes)
            self._http(maintenance)
            _require(_binding(collect()) == _binding(current))
            return self._record("maintenance_verified" if maintenance else "restored_verified",
                                binding=_binding(current), maintenance_verified=maintenance)

    def apply(self, *, approval, timeout_seconds=120):
        return self._replace(True, approval, timeout_seconds)

    def reverse(self, *, approval, timeout_seconds=120):
        return self._replace(False, approval, timeout_seconds)

    def _reverse_for_publication(self, publication, *, approval, timeout_seconds=120):
        """Normal reverse stays strict; only this staged publication may replace peers."""
        return self._replace(False, approval, timeout_seconds, publication=publication)

    def _reverse_for_recovery(self, executor, context, parked, peers, *, approval, timeout_seconds):
        return self._replace(False, approval, timeout_seconds, recovery=(executor, context, parked, peers))
