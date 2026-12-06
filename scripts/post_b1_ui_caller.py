"""Transport/protected approval for the fixed post-B1 profile, no token in argv."""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import types
from pathlib import Path

ROOT = Path("/opt/markina-gallery")
WORKFLOW = ".github/workflows/post-b1-ui-publication.yml"
BUNDLE_WORKFLOW = ".github/workflows/post-b1-ui-bundle.yml"
COMPATIBILITY_WORKFLOW = ".github/workflows/post-b1-ui-compatibility.yml"
RECOVERY_WORKFLOW = ".github/workflows/post-b1-ui-recovery.yml"


def parse_post_b1_request(raw, transport):
    transport.require(isinstance(raw, bytes) and 0 < len(raw) <= 32768)

    def unique(pairs):
        parsed = dict(pairs)
        transport.require(len(parsed) == len(pairs))
        return parsed

    request = json.loads(raw, object_pairs_hook=unique)
    transport.require(isinstance(request, dict))
    if "recovery_mode" not in request:
        return transport.parse_request(raw)
    mode = request.pop("recovery_mode")
    failed_run = request.pop("failed_run_id", None)
    fingerprint = request.pop("recovery_fingerprint", None)
    transport.require(mode in {"inventory", "apply"} and type(failed_run) is int and failed_run > 0
                      and ((mode == "inventory" and fingerprint is None)
                           or (mode == "apply" and transport.hex_value(fingerprint))))
    transport.require("preflight" not in request and "compatibility" not in request)
    common = transport.parse_request(json.dumps(request).encode())
    return common | {"recovery_mode": mode, "failed_run_id": failed_run,
                     "recovery_fingerprint": fingerprint}


def approval_for(request):
    from scripts import global_postgresql_publication_caller as transport
    from scripts import post_b1_ui_release as post

    class Approval(transport.GitHubApproval):
        def validate(self):
            self._validated = False
            transport.retry_api_read(lambda: self._ci.verify_remote(self._sha, request["token"]))
            run = self.get(f"/actions/runs/{request['run_id']}")
            compatibility = "compatibility" in request
            title = ("Post-B1 compatibility " + self._sha + " " + request["compatibility"]) if compatibility else (
                "Post-B1 " + ("preflight" if request.get("preflight") else "apply") + " " + self._sha
                + " " + request["candidate"] + " " + request["program"])
            workflow = COMPATIBILITY_WORKFLOW if compatibility else WORKFLOW
            if "recovery_mode" in request:
                mode, failed, fingerprint = (request[k] for k in ("recovery_mode", "failed_run_id", "recovery_fingerprint"))
                workflow = RECOVERY_WORKFLOW
                title = (f"Post-B1 recovery {mode} {self._sha} {request['candidate']} "
                         f"{request['program']} {failed} {fingerprint or 'none'}")
            transport.require(run.get("head_sha") == self._sha and run.get("head_branch") == "main"
                and run.get("head_repository", {}).get("full_name") == transport.REPOSITORY
                and run.get("path") == workflow
                and run.get("event") == "workflow_dispatch" and run.get("run_attempt") == 1
                and run.get("status") == "in_progress" and run.get("display_title") == title)
            self._review(request["run_id"], "production")
            self._validated = True

        def bind_recovery(self, executor):
            self.bind(executor)
            incident = request["failed_run_id"]
            journal = executor._load()[1]
            run = self.get(f"/actions/runs/{incident}")
            transport.require(journal.get("publication_run_id") == incident
                and run.get("head_sha") == self._sha and run.get("path") == WORKFLOW
                and run.get("head_branch") == "main" and run.get("event") == "workflow_dispatch"
                and run.get("head_repository", {}).get("full_name") == transport.REPOSITORY
                and run.get("run_attempt") == 1 and run.get("status") == "completed"
                and run.get("conclusion") == "failure"
                and run.get("display_title") == f"Post-B1 apply {self._sha} {request['candidate']} {request['program']}")
            self._review(incident, "production")
            self._fingerprints = {}
            if request["recovery_mode"] == "inventory":
                self._fingerprints["inventory-recovery"] = request["program"]
            else:
                fingerprint = request["recovery_fingerprint"]
                self._fingerprints.update(dict.fromkeys(("apply-recovery", "reverse-recovery"), fingerprint))

        def _bundle(self, run_id):
            transport.require(type(run_id) is int and run_id > 0)
            run = self.get(f"/actions/runs/{run_id}")
            transport.require(run.get("head_sha") == self._sha and run.get("head_branch") == "main"
                and run.get("head_repository", {}).get("full_name") == transport.REPOSITORY
                and run.get("path") == BUNDLE_WORKFLOW and run.get("event") == "workflow_dispatch"
                and run.get("status") == "completed" and run.get("conclusion") == "success"
                and run.get("run_attempt") == 1)
            self._review(run_id, "global-backup-release")

        def bind(self, executor):
            transport.require(type(executor) is post.PostB1Executor)
            source = executor._program.payload["published_source"]
            run = self.get(f"/actions/runs/{source['run_id']}")
            transport.require(self._validated and run.get("head_sha") == post.PUBLISHED_B1_SHA
                and run.get("path") == transport.WORKFLOW and run.get("head_branch") == "main"
                and run.get("head_repository", {}).get("full_name") == transport.REPOSITORY
                and run.get("event") == "workflow_dispatch" and run.get("run_attempt") == 1
                and run.get("status") == "completed" and run.get("conclusion") == "success"
                and run.get("display_title") == "B1 apply " + source["sha"] + " " + source["candidate"] + " " + source["program"])
            self._review(source["run_id"], "production")
            if "recovery_mode" in request:
                transport.require(executor._program.fingerprint == request["program"]
                                  and executor._program.payload["sha"] == self._sha)
                self._bundle(executor._program.payload["run_id"])
            else:
                super().bind(executor)

        def authenticate(self, kind, evidence, sha):
            # The protected root-only evidence, complete receipt and remote run
            # must agree. A successful generic CI cannot satisfy either proof.
            transport.require(self._validated and sha == self._sha and kind in {"compatibility", "restore"}
                              and evidence["status"] == "validated" and evidence["cleanup"] == "verified")
            provenance = evidence["provenance"]
            run_id, attempt = provenance["run_id"], provenance["attempt"]
            transport.require(type(run_id) is int and run_id > 0 and type(attempt) is int and attempt == 1
                              and provenance["sha"] == sha)
            run = self.get(f"/actions/runs/{run_id}")
            workflow = COMPATIBILITY_WORKFLOW if kind == "compatibility" else ".github/workflows/production-app-compose-bridge-install.yml"
            job_name = "post-b1-schema-compatibility" if kind == "compatibility" else "production-app-compose-bridge-install"
            transport.require(run.get("head_sha") == sha and run.get("path") == workflow
                and run.get("head_branch") == "main" and run.get("event") == "workflow_dispatch"
                and run.get("head_repository", {}).get("full_name") == transport.REPOSITORY
                and run.get("run_attempt") == attempt and run.get("status") == "completed"
                and run.get("conclusion") == "success")
            jobs = transport.retry_api_read(lambda: self._ci.paginate(
                f"actions/runs/{run_id}/attempts/{attempt}/jobs", "jobs", request["token"]))
            matched = [job for job in jobs if job.get("name") == job_name]
            transport.require(len(matched) == 1 and matched[0].get("status") == "completed"
                              and matched[0].get("conclusion") == "success")
            self._review(run_id, "production")
            if kind == "compatibility":
                transport.require(evidence["schema_head"] == post.SCHEMA_FINAL)
            else:
                # The historical 0126 receipt is retained but cannot pass here.
                # A compatible restore path must produce the existing closed
                # receipt contract at 0133 before this operation is eligible.
                from scripts.production_app_preflight_support import (
                    _parse_global_postgresql_restore_receipt,
                )
                receipt = provenance["receipt"]
                _parse_global_postgresql_restore_receipt(json.dumps(receipt), run_id=str(run_id),
                    attempt=str(attempt), support_sha=sha, cleanup=False, result_code=0)
                transport.require(receipt["schema_head"] == evidence["schema_head"] == post.SCHEMA_START)
            return True

    return Approval(request)


def execute_request(request):
    from scripts import global_postgresql_publication_caller as transport
    from scripts.post_b1_ui_release import load_prepared_post_b1
    transport.require(sys.platform == "linux" and os.geteuid() == os.getegid() == 0
                      and socket.gethostname().split(".")[0] == "clearbudget-vnic" and Path.cwd().resolve() == ROOT)
    approval = approval_for(request)
    approval.validate()
    if "compatibility" in request:
        return execute_compatibility(request, approval)
    recovering = "recovery_mode" in request
    loader = {"recovery": True} if recovering else {}
    executor = load_prepared_post_b1(target_sha=request["sha"], candidate_sha256=request["candidate"],
        program_fingerprint=request["program"], authorize=approval.authorize, **loader)
    if recovering:
        approval.bind_recovery(executor)
        if request["recovery_mode"] == "inventory":
            result = executor.recovery_inventory(approval=request["program"])
        else:
            result = executor.recover(approval=request["recovery_fingerprint"])
        return result | {"provenance": {k: request[k] for k in ("sha", "run_id", "attempt")}}
    approval.bind(executor)
    evidence = {kind: json.loads(executor._maintenance._read(executor.directory / (kind + "-evidence.json")))
                for kind in ("compatibility", "restore")}
    args = {"approval": request["program"], "compatibility_evidence": evidence["compatibility"],
            "restore_evidence": evidence["restore"], "authenticate": approval.authenticate}
    result = executor.preflight(**args)
    transport.require(result["phase"] == "preflight_verified")
    if not request.get("preflight"):
        executor._publication_run_id = request["run_id"]
        result = executor.execute(**args)
        transport.require(result["phase"] == "published_verified")
    return {"phase": result["phase"], "sha": request["sha"], "fingerprint": request["program"],
            "provenance": {"sha": request["sha"], "run_id": request["run_id"], "attempt": request["attempt"]}}


def execute_compatibility(request, approval):
    from scripts import global_postgresql_maintenance_executor as maintenance
    from scripts import global_postgresql_writer_models as files
    from scripts import production_app_compose_bridge as bridge
    from scripts.global_postgresql_backup_release import verify_release_bundle
    from scripts.global_postgresql_publication_program import require
    from scripts.nginx_compose_provenance import private_read
    from scripts.post_b1_ui_compatibility import PostB1Compatibility
    from scripts.post_b1_ui_release import PROFILE

    root = maintenance.ROOT
    for directory in (root, root / "post-b1-compatibility", root / "bundles"):
        files._private_directory(directory)
    context = json.loads(private_read(root / "post-b1-compatibility" / (request["compatibility"] + ".json")))
    require(bridge.digest(context) == request["compatibility"] and context["sha"] == request["sha"]
            and context["profile"] == PROFILE
            and isinstance(context["bundle_sha256"], str) and re.fullmatch(r"[a-f0-9]{64}", context["bundle_sha256"]))
    bundle = root / "bundles" / (context["bundle_sha256"] + ".bundle")
    bridge._validate_tree_no_symlink(bundle)
    bridge._root_metadata(bundle, mode=0o600)
    receipt = verify_release_bundle(bundle, expected_sha=request["sha"], run_id=context["bundle_run_id"],
        source_manifest_sha256=context["source_manifest_sha256"], expected_bundle_sha256=context["bundle_sha256"])
    state = maintenance.MaintenanceExecutor(context["maintenance_plan"], authorize=approval.authorize)
    require(state._plan["sha"] == request["sha"])
    proof = PostB1Compatibility(state, receipt, context["facials"], postgres_image=context["postgres_image"],
                                postgres_uid=context["postgres_uid"])
    approval.bind_compatibility(proof, receipt.run_id)
    if not proof.directory.exists():
        proof.install(approval=proof.fingerprint)
    result = proof.run(approval=proof.fingerprint)
    result.update(sha=request["sha"], provenance={"sha": request["sha"], "run_id": request["run_id"], "attempt": request["attempt"]})
    bridge._write_private_file(proof.directory / "evidence.json", json.dumps(result, sort_keys=True).encode())
    files._sync_directory(proof.directory)
    return result


def execute_pinned(transport, sha, request, git):
    # Reuse the fixed transport loader/context without modifying the historical
    # caller or its pinned blobs. The new loader accepts only these four extras.
    loader = transport.PinnedScripts(sha, read=git)
    for name in ("global_postgresql_publication_caller", "post_b1_ui_release",
                 "post_b1_ui_compatibility", "post_b1_ui_caller"):
        source = git("cat-file", "blob", sha + ":scripts/" + name + ".py")
        transport.require(0 < len(source) <= 2 * 1024 * 1024)
        loader.sources["scripts." + name] = source
    with transport.pinned_scripts(sha, read=git):
        sys.meta_path.insert(0, loader)
        try:
            from scripts.post_b1_ui_caller import execute_request as execute
            return execute(request)
        finally:
            sys.meta_path.remove(loader)


def main():
    try:
        if (len(sys.argv) != 2 or not re.fullmatch(r"[a-f0-9]{40}", sys.argv[1])
                or sys.platform != "linux" or os.geteuid() != 0 or Path.cwd().resolve() != ROOT):
            raise ValueError("post_b1_host_refused")
        sha = sys.argv[1]
        def git(*args):
            return subprocess.run(["/usr/bin/git", "-c", "safe.directory=" + str(ROOT), "-C", str(ROOT), *args],
                check=True, capture_output=True, timeout=45).stdout
        source = git("cat-file", "blob", sha + ":scripts/global_postgresql_publication_caller.py")
        transport = types.ModuleType("pinned_post_b1_transport")
        exec(compile(source, "<pinned-post-b1-transport>", "exec"), transport.__dict__)  # noqa: S102
        request = parse_post_b1_request(sys.stdin.buffer.read(32769), transport)
        transport.require(request["sha"] == sha and not git("status", "--porcelain").strip())
        result = execute_pinned(transport, sha, request, git)
    except (Exception, KeyboardInterrupt, SystemExit):  # noqa: BLE001 -- no secrets in output
        print("post_b1_ui_operation_refused", file=sys.stderr)
        return 1
    print("post_b1_ui_receipt=" + json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
