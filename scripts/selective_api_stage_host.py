"""Authorize the non-routing stage of the selective recovery API release."""

import json
import os
import re
import sys

from scripts import global_postgresql_publication_caller as transport
from scripts.credit_catalog_0137_approval import matches_run
from scripts.selective_api_oracle_stage import prepare_candidates
from scripts.selective_api_stage_models import require
from scripts.selective_recovery_0138_inventory import SOURCE_SHA

WORKFLOW = ".github/workflows/selective-api-0138-stage.yml"
PRODUCT_CI = 51939947241


class Approval(transport.GitHubApproval):
    workflow = WORKFLOW
    operation = "stage"
    allowed_product_differences = frozenset()
    product_sha = SOURCE_SHA
    product_ci = PRODUCT_CI

    def __init__(self, request, support):
        require(isinstance(request, dict) and set(request) == {"sha", "fingerprint", "run_id", "token"},
                "stage_request_invalid")
        require(request["sha"] == support and type(request["run_id"]) is int and request["run_id"] > 0
                and isinstance(request["token"], str) and bool(request["token"])
                and isinstance(request["fingerprint"], str)
                and re.fullmatch(r"[0-9a-f]{64}", request["fingerprint"]), "stage_request_invalid")
        super().__init__({**request, "program": request["fingerprint"]})
        self.selection = request

    def validate(self):
        self._validated = False
        request = self.selection
        self._ci.verify_remote(self._sha, request["token"])
        source = self.get(f"/actions/runs/{self.product_ci}")
        require(source.get("head_sha") == self.product_sha and source.get("head_branch") == "main"
                and source.get("event") == "push" and source.get("conclusion") == "success",
                "stage_product_ci_unverified")
        transport.git("merge-base", "--is-ancestor", self.product_sha, self._sha)
        changed = transport.git("diff", "--name-only", self.product_sha, self._sha, "--",
                                "backend", "frontend", "docker").splitlines()
        require(set(changed) <= self.allowed_product_differences, "stage_product_changed")
        title = self.run_title()
        require(matches_run(self.get(f"/actions/runs/{request['run_id']}"), self._sha,
                            self.workflow, "in_progress", title), "stage_run_unverified")
        self._review(request["run_id"], "production")
        self._fingerprints = {self.operation: request["fingerprint"]}
        self._validated = True
        self.check()

    def run_title(self):
        return f"Selective API 0138 {self.operation} {self.selection['fingerprint']}"

    def check(self):
        self.authorize(self.operation, self._sha, self.selection["fingerprint"])


def main(support):
    try:
        os.umask(0o077)
        line = sys.stdin.buffer.readline(16385)
        require(line.endswith(b"\n") and len(line) <= 16384 and not sys.stdin.buffer.read(1),
                "stage_request_invalid")
        request = json.loads(line)
        approval = Approval(request, support)
        approval.validate()
        print(json.dumps(prepare_candidates(approval, request["fingerprint"]), sort_keys=True))
        return 0
    except Exception:  # noqa: BLE001 - host details and credentials are private.
        print('{"status":"refused","error":"selective_api_stage_failed"}')
        return 1
