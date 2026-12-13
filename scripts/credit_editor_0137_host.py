"""Apply the selected credit editor operation through the existing protected lock."""

import json
import os
import sys

from scripts import global_postgresql_publication_caller as transport
from scripts.credit_catalog_0137_approval import Approval as CatalogApproval
from scripts.credit_catalog_0137_approval import matches_run, validate_request
from scripts.credit_catalog_0137_contract import FINAL, digest
from scripts.credit_catalog_0137_contract import Refusal as CatalogRefusal
from scripts.credit_editor_0137_artifacts import build_native
from scripts.credit_editor_0137_contract import (
    PRODUCT,
    Refusal,
    builder_binding,
    require,
    validate_manifest,
    verify_evidence,
    verify_source,
)
from scripts.credit_editor_0137_execute import publish, recover
from scripts.credit_editor_0137_runtime import STATE, Runtime

WORKFLOW = ".github/workflows/credit-editor-0137-publication.yml"
MANIFEST_PATH = STATE / (PRODUCT + ".json")


class Approval(CatalogApproval):
    def validate(self):
        self._validated = False
        request = self.selection
        validate_request(request, self._sha)
        transport.retry_api_read(lambda: self._ci.verify_remote(self._sha, request["token"]))
        verify_source(self._sha)
        title = f"Credit editor 0137 {request['operation']} {request['release']} {request['approval']}"
        require(matches_run(self.get(f"/actions/runs/{request['run_id']}"), self._sha,
                            WORKFLOW, "in_progress", title), "workflow_run_invalid")
        self._review(request["run_id"], "production")
        self._fingerprints = {request["operation"]: request["approval"]}
        self._validated = True
        self.check()


def read_manifest(support):
    from scripts.nginx_compose_provenance import private_directory, private_read

    try:
        private_directory(STATE)
        manifest = validate_manifest(json.loads(private_read(MANIFEST_PATH)))
    except FileNotFoundError:
        return None
    require(manifest["builder"] == builder_binding(support), "builder_changed")
    return manifest


def dispatch(request, runtime):
    from scripts.login_photo_release_execute import ensure_root
    from scripts.nginx_compose_provenance import private_write
    from scripts.owner_wallet_release_journal import ReleaseJournal
    from scripts.owner_wallet_release_stage import image

    operation, support = request["operation"], request["support_sha"]
    runtime.manifest = read_manifest(support)
    if operation == "inventory":
        plan, _, activity = runtime.collect(runtime.manifest)
        return {"status": "inventory_verified", "inventory": plan, "activity": activity,
                "fingerprint": digest(plan)}
    if operation == "prepare":
        require(runtime.manifest is None, "manifest_already_prepared")
        runtime.assert_no_pending_journal()
        plan, originals, activity = runtime.collect()
        require(plan["schema"] == FINAL and digest(plan) == request["approval"], "prepare_inventory_changed")
        require(activity["disk_free_bytes"] >= 8 * 1024 ** 3, "prepare_disk_headroom_insufficient")
        runtime.check()
        manifest = build_native(runtime.run, image, originals, support, request["run_id"])
        runtime.revalidate(plan)
        runtime.check()
        ensure_root(STATE)
        private_write(MANIFEST_PATH, json.dumps(manifest, sort_keys=True).encode())
        return {"status": "prepared_verified", "manifest": manifest, "fingerprint": digest(manifest)}

    require(runtime.manifest is not None, "manifest_missing")
    journal = ReleaseJournal(STATE, request["release"])
    if operation == "publish":
        verify_evidence(support, runtime.manifest)
        if journal.path.exists():
            return runtime.verify_published(journal)
        return publish(runtime, runtime.manifest, request["approval"], journal)
    if operation == "recovery-inventory":
        proof, _, _ = runtime.recovery_inventory(journal)
        return {"status": "recovery_inventory_verified", "recovery": proof, "fingerprint": digest(proof)}
    require(operation == "recover", "operation_invalid")
    return recover(runtime, request["approval"], journal)


def main(support):
    try:
        os.umask(0o077)
        line = sys.stdin.buffer.readline(16385)
        require(len(line) <= 16384 and line.endswith(b"\n") and not sys.stdin.buffer.read(1), "input_invalid")
        request = json.loads(line)
        validate_request(request, support)
        approval = Approval(request)
        approval.validate()
        runtime = Runtime(approval, support)
        with runtime.lock_host.lock():
            runtime.check()
            result = dispatch(request, runtime)
        print(json.dumps(result, sort_keys=True))
        return 0
    except Exception as error:  # noqa: BLE001 - host details and credentials stay private
        code = str(error) if isinstance(error, (CatalogRefusal, Refusal)) else "credit_editor_0137_host_failed"
        print(json.dumps({"status": "refused", "error": code}))
        return 1
