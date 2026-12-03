"""Caller root B1: fonte Git pinada, aprovação remota e stdin efêmero."""
from __future__ import annotations

import importlib.abc
import importlib.util
import json
import os
import re
import socket
import subprocess
import sys
import time
import types
from contextlib import contextmanager
from pathlib import Path
from urllib.request import Request, build_opener

ROOT = Path("/opt/markina-gallery")
REPOSITORY = "conradodeita/markina-gallery"
API = "https://api.github.com/repos/" + REPOSITORY
WORKFLOW = ".github/workflows/global-postgresql-publication.yml"
COMPATIBILITY_WORKFLOW = ".github/workflows/global-postgresql-compatibility.yml"
OWNER = 132176760
MODULES = (
    "production_app_compose_bridge", "nginx_compose_provenance", "production_app_preflight_support",
    "verify_main_ci_evidence", "global_postgresql_backup_release", "global_postgresql_backup_runtime",
    "global_postgresql_writer_models", "global_postgresql_host_observation", "global_postgresql_host_drain",
    "global_postgresql_initial_quiescence", "global_postgresql_legacy_preview", "global_postgresql_quiescence",
    "global_postgresql_maintenance", "global_postgresql_maintenance_model", "global_postgresql_maintenance_executor",
    "global_postgresql_publication_models", "global_postgresql_publication_program",
    "global_postgresql_publication_executor", "global_postgresql_publication_state",
    "global_postgresql_facial_compatibility",
)
TOOLS = ("backend/app/global_postgresql_backup.py", "backend/backup-tools.lock", "backend/Dockerfile",
         "backend/requirements.txt", "scripts/smoke_backup_worker_tools.sh")


class CallerError(ValueError):
    pass


def require(value):
    if not value:
        raise CallerError("b1_protected_caller_refused")


def git(*args):
    result = subprocess.run(["/usr/bin/git", "-c", "safe.directory=" + str(ROOT), "-C", str(ROOT), *args],
        capture_output=True, check=False, timeout=30, env={"PATH": "/usr/bin:/bin", "HOME": "/root"})
    require(result.returncode == 0 and len(result.stdout) <= 2 * 1024 * 1024)
    return result.stdout


def hex_value(value, size=64):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{" + str(size) + "}", value) is not None


class PinnedScripts(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """No checkout imports, bytecode, arbitrary module names or disk writes."""

    def __init__(self, sha, read=git):
        require(hex_value(sha, 40))
        self.sources = {"scripts." + name: read("cat-file", "blob", sha + ":scripts/" + name + ".py")
                        for name in MODULES}
        require(all(0 < len(source) <= 2 * 1024 * 1024 for source in self.sources.values()))
        self.sha = sha

    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith("scripts."):
            require(fullname in self.sources)
            return importlib.util.spec_from_loader(fullname, self)
        return None

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        module.__file__ = str(ROOT / (module.__name__.replace(".", "/") + ".py"))
        code = compile(self.sources[module.__name__], "<pinned:" + self.sha + ":" + module.__name__ + ">", "exec")
        exec(code, module.__dict__)  # noqa: S102 -- fixed modules read from the approved Git SHA


@contextmanager
def pinned_scripts(sha, read=git):
    loader = PinnedScripts(sha, read)
    saved = {name: module for name, module in sys.modules.copy().items()
             if name == "scripts" or name.startswith("scripts.")}
    for name in saved:
        del sys.modules[name]
    package = types.ModuleType("scripts"); package.__path__ = []
    sys.modules["scripts"] = package
    sys.meta_path.insert(0, loader)
    try:
        yield
    finally:
        sys.meta_path.remove(loader)
        for name in list(sys.modules):
            if name == "scripts" or name.startswith("scripts."):
                del sys.modules[name]
        sys.modules.update(saved)


class GitHubApproval:
    """Authenticated API reads; no success-default authorization callback."""

    def __init__(self, request):
        from scripts import verify_main_ci_evidence as ci
        self._ci, self._request = ci, request
        self._deadline = time.monotonic() + 3600
        self._fingerprints = {} if "compatibility" in request else {"load-publication": request["program"]}
        self._sha = request["sha"]
        self._validated = False

    def __repr__(self):
        return "GitHubApproval(private_token=True)"

    def get(self, path):
        require(isinstance(path, str) and path.startswith("/") and not any(x in path for x in ("..", "#", ":")))
        request = Request(API + path, headers={"Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + self._request["token"], "X-GitHub-Api-Version": "2022-11-28"})
        with build_opener(self._ci.NoRedirect()).open(request, timeout=20) as response:
            require(response.geturl() == API + path)
            raw = response.read(4 * 1024 * 1024 + 1)
        require(len(raw) <= 4 * 1024 * 1024)
        return json.loads(raw)

    def _review(self, run_id, environment):
        policy = self.get("/environments/" + environment)
        require(any(rule.get("type") == "required_reviewers" and any(
            entry.get("type") == "User" and entry.get("reviewer", {}).get("id") == OWNER
            for entry in rule.get("reviewers", [])) for rule in policy.get("protection_rules", [])))
        reviews = self.get(f"/actions/runs/{run_id}/approvals")
        require(isinstance(reviews, list) and reviews)
        relevant = [review for review in reviews if any(env.get("id") == policy["id"]
                    and env.get("name") == environment for env in review.get("environments", []))]
        require(relevant and all(review.get("state") == "approved" for review in relevant)
                and any(review.get("user", {}).get("id") == OWNER for review in relevant))

    def validate(self):
        self._validated = False
        request = self._request
        self._ci.verify_remote(self._sha, request["token"])
        run = self.get(f"/actions/runs/{request['run_id']}")
        compatibility = "compatibility" in request
        workflow = COMPATIBILITY_WORKFLOW if compatibility else WORKFLOW
        title = ("B1 compatibility " + self._sha + " " + request["compatibility"]) if compatibility else (
            "B1 apply " + self._sha + " " + request["candidate"] + " " + request["program"])
        require(run.get("head_sha") == self._sha and run.get("head_branch") == "main"
                and run.get("head_repository", {}).get("full_name") == REPOSITORY
                and run.get("path") == workflow and run.get("event") == "workflow_dispatch"
                and run.get("run_attempt") == 1 and run.get("status") == "in_progress"
                and run.get("display_title") == title)
        self._review(request["run_id"], "global-backup-release")
        self._validated = True

    def _bundle(self, bundle_run):
        require(type(bundle_run) is int and bundle_run > 0)
        run = self.get(f"/actions/runs/{bundle_run}")
        require(run.get("head_sha") == self._sha and run.get("head_branch") == "main"
                and run.get("head_repository", {}).get("full_name") == REPOSITORY
                and run.get("path") == ".github/workflows/global-postgresql-backup-release.yml"
                and run.get("event") == "workflow_dispatch" and run.get("run_attempt") == 1
                and run.get("status") == "completed" and run.get("conclusion") == "success")
        self._review(bundle_run, "global-backup-release")

    def bind(self, executor):
        require(self._validated and executor._program.fingerprint == self._request["program"]
                and executor._program.payload["sha"] == self._sha)
        self._bundle(executor._program.payload["run_id"])
        fp = executor._program.fingerprint
        self._fingerprints.update(dict.fromkeys(("execute-publication", "apply-schema", "publish-services",
                                                "reopen-publication", "reverse-publication"), fp))
        self._fingerprints["apply"] = executor._maintenance.fingerprint
        self._fingerprints["quiesce"] = executor._drain.fingerprint

    def bind_compatibility(self, proof, bundle_run):
        require(self._validated and "compatibility" in self._request and proof.plan["sha"] == self._sha)
        self._bundle(bundle_run)
        self._fingerprints = dict.fromkeys(("prepare-compatibility", "prove-compatibility"), proof.fingerprint)

    def authorize(self, operation, sha, fingerprint):
        require(self._validated and sha == self._sha and self._fingerprints.get(operation) == fingerprint
                and time.monotonic() < self._deadline and self.get("/commits/main").get("sha") == sha)
        return True

    def authenticate(self, kind, evidence, sha):
        require(self._validated and sha == self._sha and kind in {"compatibility", "restore"} and evidence["status"] == "validated")
        provenance = evidence["provenance"]
        run_id, attempt, source = provenance["run_id"], provenance["attempt"], provenance["sha"]
        require(type(run_id) is int and run_id > 0 and type(attempt) is int and attempt > 0 and hex_value(source, 40))
        workflow = ".github/workflows/" + ("production-app-compose-bridge-install.yml" if kind == "restore"
                                         else "global-postgresql-compatibility.yml")
        job_name = "production-app-compose-bridge-install" if kind == "restore" else "b1-facial-schema-compatibility"
        run = self.get(f"/actions/runs/{run_id}")
        require(run.get("head_sha") == source and run.get("path") == workflow and run.get("head_branch") == "main"
                and run.get("head_repository", {}).get("full_name") == REPOSITORY
                and run.get("event") == "workflow_dispatch" and run.get("run_attempt") == attempt
                and run.get("status") == "completed" and run.get("conclusion") == "success")
        jobs = self._ci.paginate(f"actions/runs/{run_id}/attempts/{attempt}/jobs", "jobs", self._request["token"])
        matched = [job for job in jobs if job.get("name") == job_name]
        require(len(matched) == 1 and matched[0].get("status") == "completed" and matched[0].get("conclusion") == "success")
        self._review(run_id, "production" if kind == "restore" else "global-backup-release")
        if kind == "restore":
            from scripts.production_app_preflight_support import (
                _parse_global_postgresql_restore_receipt,
            )
            receipt = provenance["receipt"]
            _parse_global_postgresql_restore_receipt(json.dumps(receipt), run_id=str(run_id), attempt=str(attempt),
                                                    support_sha=source, cleanup=False, result_code=0)
            require(receipt["status"] == "validated" and receipt["cleanup"] == "verified"
                    and receipt["schema_head"] == evidence["schema_head"] == "20261113_0126")
            for path in TOOLS:
                require(git("rev-parse", source + ":" + path) == git("rev-parse", sha + ":" + path))
        else:
            require(source == sha and evidence["schema_head"] == "20261201_0133"
                    and evidence["cleanup"] == "verified")
        return True


def parse_request(raw):
    require(isinstance(raw, bytes) and 0 < len(raw) <= 32768)
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result); result[key] = value
        return result
    request = json.loads(raw, object_pairs_hook=unique)
    require(isinstance(request, dict) and hex_value(request.get("sha"), 40))
    if "compatibility" in request:
        require(set(request) == {"sha", "compatibility", "run_id", "attempt", "token"}
                and hex_value(request["compatibility"]))
    else:
        require(set(request) == {"sha", "candidate", "program", "run_id", "attempt", "token"}
                and hex_value(request["candidate"]) and hex_value(request["program"]))
    require(type(request["run_id"]) is int and request["run_id"] > 0
            and type(request["attempt"]) is int and request["attempt"] == 1
            and isinstance(request["token"], str) and 0 < len(request["token"]) <= 16384
            and not any(c.isspace() for c in request["token"]))
    return request


def execute_request(request):
    require(sys.platform == "linux" and os.geteuid() == os.getegid() == 0
            and socket.gethostname().split(".")[0] == "clearbudget-vnic" and Path.cwd().resolve() == ROOT)
    require(git("remote", "get-url", "origin").strip().decode() in {
        "https://github.com/" + REPOSITORY + ".git", "ssh://git@github.com/" + REPOSITORY + ".git",
        "ssh://github.com/" + REPOSITORY + ".git", "git@github.com:" + REPOSITORY + ".git"}
            and not git("status", "--porcelain").strip())
    with pinned_scripts(request["sha"]):
        from scripts.global_postgresql_publication_state import (
            load_prepared_publication,
        )
        approval = GitHubApproval(request)
        approval.validate()
        if "compatibility" in request:
            return execute_compatibility(request, approval)
        executor = load_prepared_publication(target_sha=request["sha"], candidate_sha256=request["candidate"],
                                             program_fingerprint=request["program"], authorize=approval.authorize)
        approval.bind(executor)
        evidences = {kind: json.loads(executor._maintenance._read(executor.directory / (kind + "-evidence.json")))
                     for kind in ("compatibility", "restore")}
        result = executor.execute(approval=request["program"], compatibility_evidence=evidences["compatibility"],
                                  restore_evidence=evidences["restore"], authenticate=approval.authenticate)
        require(result["phase"] == "published_verified")
        return {"phase": result["phase"], "sha": request["sha"], "fingerprint": request["program"]}


def execute_compatibility(request, approval):
    from scripts import global_postgresql_maintenance_executor as maintenance_module
    from scripts import global_postgresql_writer_models as private_files
    from scripts import production_app_compose_bridge as bridge
    from scripts.global_postgresql_backup_release import verify_release_bundle
    from scripts.global_postgresql_facial_compatibility import FacialCompatibility
    from scripts.nginx_compose_provenance import private_read

    root = maintenance_module.ROOT
    for directory in (root, root / "compatibility", root / "bundles"):
        private_files._private_directory(directory)
    context = json.loads(private_read(root / "compatibility" / (request["compatibility"] + ".json")))
    require(bridge.digest(context) == request["compatibility"] and context["sha"] == request["sha"]
            and hex_value(context["bundle_sha256"]))
    bundle = root / "bundles" / (context["bundle_sha256"] + ".bundle")
    bridge._validate_tree_no_symlink(bundle); bridge._root_metadata(bundle, mode=0o600)
    receipt = verify_release_bundle(bundle, expected_sha=request["sha"], run_id=context["bundle_run_id"],
        source_manifest_sha256=context["source_manifest_sha256"], expected_bundle_sha256=context["bundle_sha256"])
    maintenance = maintenance_module.MaintenanceExecutor(context["maintenance_plan"], authorize=approval.authorize)
    require(maintenance._plan["sha"] == request["sha"])
    proof = FacialCompatibility(maintenance, receipt, context["facials"], postgres_image=context["postgres_image"],
                                postgres_uid=context["postgres_uid"])
    approval.bind_compatibility(proof, receipt.run_id)
    if not proof.directory.exists():
        proof.install(approval=proof.fingerprint)
    result = proof.run(approval=proof.fingerprint)
    result["provenance"] = {"run_id": request["run_id"], "attempt": request["attempt"], "sha": request["sha"]}
    # Kept private on the host as well as sanitized workflow output. No existing
    # evidence is overwritten; a failed prior attempt must be reviewed.
    bridge._write_private_file(proof.directory / "evidence.json", json.dumps(result, sort_keys=True).encode())
    private_files._sync_directory(proof.directory)
    return result


def main():
    try:
        request = parse_request(sys.stdin.buffer.read(32769))
        require(len(sys.argv) == 2 and sys.argv[1] == request["sha"])
        result = execute_request(request)
    except (Exception, KeyboardInterrupt, SystemExit):  # noqa: BLE001 -- no token, remote response or private paths in logs
        print("b1_protected_publication_refused", file=sys.stderr)
        return 1
    marker = "b1_facial_compatibility_receipt=" if "compatibility" in request else "b1_publication_receipt="
    print(marker + json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
