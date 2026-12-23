"""Protected API-only publication for the reviewed wildcard ingress fix."""

import json
import os
import sys
import time
from pathlib import Path

from scripts import global_postgresql_publication_caller as transport
from scripts.credit_catalog_0137_approval import matches_run
from scripts.credit_catalog_0137_contract import HEX
from scripts.credit_catalog_0137_inventory import (
    NAMES,
    binding,
    peers_digest,
    selected_runtime,
)
from scripts.credit_catalog_0137_runtime import networks
from scripts.login_photo_release_execute import ensure_root
from scripts.nginx_compose_provenance import (
    private_directory,
    private_read,
    private_write,
)
from scripts.owner_wallet_release_journal import ReleaseJournal
from scripts.owner_wallet_release_stage import git, image
from scripts.tenant_signup_0138_contract import FINAL, digest, require
from scripts.tenant_signup_0138_runtime import Runtime as SignupRuntime
from scripts.tenant_signup_0138_runtime import _flags_closed, verify_http
from scripts.tenant_wildcard_artifact import (
    BASE_IMAGE,
    PRODUCT,
    TAG,
    prepare,
    reviewed_sources,
    sha256,
)
from scripts.tenant_wildcard_rehearsal import NPM

WORKFLOW = ".github/workflows/tenant-wildcard-api-publication.yml"
PRODUCT_CI = 51343806805
STATE = Path("/var/lib/markina-gallery/deploy-state/tenant-wildcard-origin")
RECEIPT = STATE / "prepared.json"
PROVEN_IMAGE = "sha256:3c5de3036b08be654e6a37a3077ed6b6f267b8191cee2c7a58d665717e87625f"
PROVEN_RECEIPT_SHA = "b409c02d4497466a0e771f92688bdd6515ab0f406c204f7f144d21e730c3d5b1"
PROOF_DIR = STATE.parent / "tenant-wildcard-preflight-evidence"
OPERATIONS = {"inventory", "prepare", "publish"}
WEB_IMAGE = "sha256:5110a678727651b3a0718aabcf274affa66a7a12951a50b9a3feda6ab645566b"
PORTAL = "https://pickyourpic.com.br"
ENTRYPOINTS = {
    "/data/nginx/custom/http.conf": "5c503fd4e8504aaf004dd2931b0bd22d4fb8ab0eb0c3b141d1abae68b70e959c",
    "/data/nginx/custom/server_dead.conf": "196744f2d2d96e6f39b3a0ba3de76760bd9987246b431ee5a6817f5eb63f77dd",
}


class Approval(transport.GitHubApproval):
    def __init__(self, request, support):
        require(set(request) == {"sha", "operation", "fingerprint", "run_id", "token"}
                and request["sha"] == support and type(request["run_id"]) is int and request["run_id"] > 0
                and isinstance(request["token"], str) and request["token"], "invalid_request")
        operation, fingerprint = request["operation"], request["fingerprint"]
        require(isinstance(operation, str) and operation in OPERATIONS
                and isinstance(fingerprint, str)
                and (fingerprint == "none" if operation == "inventory" else HEX.fullmatch(fingerprint)),
                "invalid_operation")
        super().__init__({**request, "program": fingerprint})
        self.selection = request

    def validate(self):
        request = self.selection
        self._ci.verify_remote(self._sha, request["token"])
        source = self.get(f"/actions/runs/{PRODUCT_CI}")
        require(source.get("head_sha") == PRODUCT and source.get("head_branch") == "main"
                and source.get("status") == "completed" and source.get("conclusion") == "success"
                and source.get("event") == "push", "product_ci_invalid")
        git("merge-base", "--is-ancestor", PRODUCT, self._sha)
        require(not git("diff", "--name-only", PRODUCT, self._sha, "--", "backend", "frontend", "docker").strip(),
                "support_runtime_changed")
        title = f"Tenant wildcard API {request['operation']} {request['fingerprint']}"
        require(matches_run(self.get(f"/actions/runs/{request['run_id']}"), self._sha,
                            WORKFLOW, "in_progress", title), "workflow_run_invalid")
        self._review(request["run_id"], "production")
        self._fingerprints = {request["operation"]: request["fingerprint"]}
        self._validated = True
        self.check()

    def check(self):
        self.authorize(self.selection["operation"], self._sha, self.selection["fingerprint"])


class Runtime(SignupRuntime):
    def __init__(self, approval, support):
        super().__init__(approval, support)
        self.directory = STATE

    def validate_manifest(self, manifest):
        require(manifest == self.manifest and image(TAG)["Id"] == manifest["images"]["api"]["image"],
                "candidate_image_changed")

    def verify_edge(self, items):
        edge, = [entry for entry in items.values() if entry["Name"] == "/nginx-proxy-manager"]
        require(edge["Image"] == NPM and edge["State"]["Running"], "edge_runtime_changed")
        raw = self.run("exec", edge["Id"], "sha256sum", *ENTRYPOINTS)
        actual = {path: checksum for checksum, path in
                  (line.split() for line in raw.decode().splitlines())}
        require(actual == ENTRYPOINTS, "edge_configuration_changed")
        return edge["Id"]

    def collect_api(self, prepared=None, exclude=()):
        all_items = self.items()
        chosen = selected_runtime(all_items)
        api = chosen["api"]
        _flags_closed(api)
        require(api["Image"] == BASE_IMAGE and chosen["web"]["Image"] == WEB_IMAGE,
                "current_images_changed")
        self.database = chosen["db"]
        self.assert_signup_closed()
        edge = self.verify_edge(all_items)
        plan = {"product": PRODUCT, "support": self.support, "schema": FINAL,
                "roles": {"api": binding(api)}, "networks": {"api": networks(api)},
                "proxy": chosen["nginx"]["Id"], "web": chosen["web"]["Id"], "edge": edge,
                "peers": peers_digest(all_items, {api["Id"], *exclude}), "prepared": prepared}
        return plan, api

    def verify_api(self, plan, candidate):
        self.verify_live(plan, FINAL)
        limit = time.monotonic() + 35
        verify_http(PORTAL + "/photographer-signup", 200, limit, "portal")
        verify_http(PORTAL + "/api/auth/photographer-signup/config", 404, limit, "portal_signup", exact=True)
        verify_http("https://markina.pickyourpic.com.br/admin/settings", 200, limit, "settings")
        excluded = {plan["roles"]["api"]["id"], candidate}
        items = self.items()
        require(peers_digest(items, excluded) == plan["peers"]
                and self.verify_edge(items) == plan["edge"], "peer_changed")


def existing_receipt():
    try:
        private_directory(STATE)
        data = json.loads(private_read(RECEIPT))
    except FileNotFoundError:
        return None
    require(data.get("status") == "candidate_prepared" and digest(data["receipt"]) == data["fingerprint"]
            and data["receipt"]["product"] == PRODUCT and data["receipt"]["base"] == BASE_IMAGE,
            "receipt_invalid")
    return data


def require_rehearsal(receipt):
    proof = receipt["rehearsal"]
    require(proof == {"image": receipt["receipt"]["image"], "product": PRODUCT,
                      "admission": "verified", "cross_tenant": "verified", "signup": "closed",
                      "tls": "verified"}, "exact_image_rehearsal_missing")
    return digest(proof)


def reuse_rehearsal(result):
    require(result["receipt"]["image"] == PROVEN_IMAGE, "rehearsed_image_changed")
    private_directory(PROOF_DIR)
    raw = private_read(PROOF_DIR / ("evidence-" + PROVEN_IMAGE.removeprefix("sha256:") + ".json"))
    require(sha256(raw) == PROVEN_RECEIPT_SHA, "preflight_evidence_changed")
    evidence = json.loads(raw)
    require(evidence["manifest"] == result, "rehearsal_manifest_changed")
    prepared = {**result, "rehearsal": evidence["rehearsal"]}
    require_rehearsal(prepared)
    return prepared


def operate(runtime, operation, fingerprint):
    receipt = existing_receipt()
    plan, original = runtime.collect_api(receipt)
    if receipt is not None:
        plan["rehearsal"] = require_rehearsal(receipt)
    if operation == "inventory":
        reviewed_sources(git)
        return {"status": "inventory_verified", "plan": plan, "fingerprint": digest(plan)}
    require(fingerprint == digest(plan), "inventory_changed")
    if operation == "prepare":
        require(receipt is None, "candidate_already_prepared")
        result = prepare(runtime.run, image, git)
        result = reuse_rehearsal(result)
        ensure_root(STATE)
        require(runtime.collect_api()[0] == plan, "runtime_changed_during_prepare")
        private_write(RECEIPT, json.dumps(result, sort_keys=True).encode())
        return result
    require(receipt is not None, "candidate_not_prepared")
    require(runtime.approval.selection["operation"] == "publish", "publication_not_authorized")
    runtime.manifest = {"images": {"api": {"image": receipt["receipt"]["image"]}}}
    runtime.validate_manifest(runtime.manifest)
    journal = ReleaseJournal(STATE, fingerprint)
    journal.begin(plan)
    candidate = runtime.prepare_candidate("api", plan, original, runtime.manifest, journal)
    current, _ = runtime.collect_api(receipt, (candidate,))
    require({**current, "rehearsal": require_rehearsal(receipt)} == plan, "inventory_changed_at_cut")
    try:
        runtime.activate("api", plan, candidate, journal)
        runtime.verify_api(plan, candidate)
        require(runtime.inspect(candidate)["Name"] == "/" + NAMES["api"], "published_api_identity_invalid")
    except Exception:
        runtime.restore("api", plan, candidate, journal)
        runtime.verify_api(plan, candidate)
        journal.record("restored_verified")
        raise
    journal.record("published_verified", {"api": candidate, "image": receipt["receipt"]["image"]})
    return {"status": "published_verified", "api": candidate, "image": receipt["receipt"]["image"]}


def main(support):
    try:
        os.umask(0o077)
        line = sys.stdin.buffer.readline(16385)
        require(len(line) <= 16384 and line.endswith(b"\n") and not sys.stdin.buffer.read(1), "input_invalid")
        request = json.loads(line)
        approval = Approval(request, support)
        approval.validate()
        runtime = Runtime(approval, support)
        with runtime.lock_host.lock():
            runtime.check()
            result = operate(runtime, request["operation"], request["fingerprint"])
        print(json.dumps(result, sort_keys=True))
        return 0
    except Exception:  # noqa: BLE001 - do not disclose environment or credentials
        print('{"status":"refused","error":"tenant_wildcard_publication_failed"}')
        return 1
