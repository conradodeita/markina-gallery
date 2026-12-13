"""Dispatch the fixed 0138 operations under the existing protected host lock."""

import json
import os
import sys

from scripts import global_postgresql_publication_caller as transport
from scripts.credit_catalog_0137_approval import Approval as CatalogApproval
from scripts.credit_catalog_0137_approval import matches_run
from scripts.credit_catalog_0137_contract import Refusal as CatalogRefusal
from scripts.login_photo_release_execute import ensure_root
from scripts.nginx_compose_provenance import (
    private_directory,
    private_read,
    private_write,
)
from scripts.owner_wallet_release_journal import ReleaseJournal
from scripts.owner_wallet_release_stage import image
from scripts.tenant_signup_0138_artifacts import build_native
from scripts.tenant_signup_0138_contract import (
    FINAL,
    PREPARED_SUPPORT,
    PRODUCT,
    Refusal,
    digest,
    require,
    validate_request,
    verify_source,
)
from scripts.tenant_signup_0138_execute import publish, recover
from scripts.tenant_signup_0138_runtime import STATE, Runtime

WORKFLOW = ".github/workflows/tenant-signup-0138-publication.yml"
MANIFEST = STATE / (PRODUCT + ".json")


class Approval(CatalogApproval):
    def validate(self):
        self._validated = False
        request = self.selection
        validate_request(request, self._sha)
        transport.retry_api_read(lambda: self._ci.verify_remote(self._sha, request["token"]))
        verify_source(self._sha)
        title = f"Tenant signup 0138 {request['operation']} {request['release']} {request['approval']}"
        require(matches_run(self.get(f"/actions/runs/{request['run_id']}"), self._sha,
                            WORKFLOW, "in_progress", title), "workflow_run_invalid")
        self._review(request["run_id"], "production")
        self._fingerprints = {request["operation"]: request["approval"]}
        self._validated = True
        self.check()


def _read_manifest(runtime):
    try:
        private_directory(STATE)
        return runtime.validate_manifest(json.loads(private_read(MANIFEST)))
    except FileNotFoundError:
        return None


def _binding(request, runtime):
    plan = runtime.binding_inventory(runtime.manifest)
    approval = request["approval"]
    if request["operation"] == "binding-inventory":
        owner = runtime.binding_data(plan, {})
        combined = {**plan, "owner": owner}
        return {"status": "binding_inventory_verified", "schema": FINAL, "hostname": owner["hostname"],
                "owner_mapping": owner["state"], "fingerprint": digest(combined)}
    runtime.require_exact_image_evidence(runtime.manifest)
    directory = STATE / "owner-binding"
    ensure_root(directory)
    journal = ReleaseJournal(directory, approval)
    if journal.path.exists():
        previous = journal.read()[0]["detail"]
        require(previous == {**plan, "owner": previous["owner"]} and digest(previous) == approval,
                "binding_inventory_changed")
        owner = previous["owner"]
    else:
        owner = runtime.binding_data(plan, {})
        approved = {**plan, "owner": owner}
        require(digest(approved) == approval and owner["state"] == "fallback", "binding_inventory_changed")
        journal.begin(approved)
    require(runtime.binding_inventory(runtime.manifest) == plan, "binding_inventory_changed")
    result = runtime.binding_data(plan, {"owner": owner, "receipt": approval})
    require(result == {**owner, "state": "bound"}, "binding_postcondition_failed")
    require(runtime.binding_inventory(runtime.manifest) == plan, "binding_runtime_changed")
    receipt = {"status": "owner_hostname_bound", "hostname": result["hostname"], "receipt": approval}
    if journal.read()[-1]["event"] != "owner_hostname_bound":
        journal.record("owner_hostname_bound", receipt)
    return receipt


def dispatch(request, runtime):
    op = request["operation"]
    runtime.manifest = _read_manifest(runtime)
    if op == "resume-inventory":
        require(runtime.manifest is not None, "manifest_missing")
        runtime.require_exact_image_evidence(runtime.manifest)
        plan, _, activity = runtime.collect_resume(runtime.manifest, request["release"])
        return {"status": "resume_inventory_verified", "inventory": plan, "activity": activity,
                "fingerprint": digest(plan)}
    if op == "inventory":
        plan, _, activity = runtime.collect(runtime.manifest)
        return {"status": "inventory_verified", "inventory": plan, "activity": activity,
                "fingerprint": digest(plan)}
    if op == "prepare":
        require(runtime.support == PREPARED_SUPPORT, "prepare_revision_retired")
        require(runtime.manifest is None, "manifest_already_prepared")
        runtime.assert_no_pending_journal()
        plan, _, activity = runtime.collect()
        require(digest(plan) == request["approval"], "prepare_inventory_changed")
        require(activity["disk_free_bytes"] >= 8 * 1024 ** 3, "prepare_disk_headroom_insufficient")
        manifest = build_native(runtime.run, image, runtime.support)
        runtime.revalidate(plan)
        ensure_root(STATE)
        private_write(MANIFEST, json.dumps(manifest, sort_keys=True).encode())
        return {"status": "prepared_verified", "manifest": manifest, "fingerprint": digest(manifest)}

    require(runtime.manifest is not None, "manifest_missing")
    if op in {"binding-inventory", "bind-owner-host"}:
        return _binding(request, runtime)
    if op == "resume":
        journal = ReleaseJournal(STATE, request["approval"])
        require(not journal.path.exists(), "previous_attempt_requires_reconciliation")
        return publish(runtime, runtime.manifest, request["approval"], journal,
                       previous_release=request["release"])
    journal = ReleaseJournal(STATE, request["release"])
    if op == "publish":
        require(not journal.path.exists(), "previous_attempt_requires_reconciliation")
        return publish(runtime, runtime.manifest, request["approval"], journal)
    if op == "recovery-inventory":
        proof, _, _ = runtime.recovery_inventory(journal)
        return {"status": "recovery_inventory_verified", "inventory": proof, "fingerprint": digest(proof)}
    require(op == "recover", "operation_invalid")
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
            receipt = dispatch(request, runtime)
        print(json.dumps(receipt, sort_keys=True))
        return 0
    except Exception as error:  # noqa: BLE001 - omit credentials, environment and host details
        code = str(error) if isinstance(error, (Refusal, CatalogRefusal)) else "signup_0138_host_failed"
        print(json.dumps({"status": "refused", "error": code}))
        return 1
