"""Authenticate the exact GitHub run and review for a wallet release window."""

from __future__ import annotations

from scripts import global_postgresql_publication_caller as transport
from scripts.owner_wallet_release_preflight import HEX64, SHA, _require

WORKFLOW = ".github/workflows/owner-wallet-api-web-publication.yml"


class WalletPublicationApproval(transport.GitHubApproval):
    """Use the existing production reviewer identity and main CI verification."""

    def __init__(self, support_sha, target_sha, run_id, fingerprint, token, operation="publish"):
        _require(SHA.fullmatch(support_sha) and SHA.fullmatch(target_sha) and HEX64.fullmatch(fingerprint)
                 and type(run_id) is int and run_id > 0 and bool(token) and operation in {"preflight", "publish", "recovery-inventory", "recover"},
                 "wallet_release_approval_request_invalid")
        super().__init__({"sha": support_sha, "program": fingerprint, "run_id": run_id, "token": token})
        self._target = target_sha
        self._operation = operation
        self._fingerprint = fingerprint

    def validate(self):
        self._validated = False
        request = self._request
        transport.retry_api_read(lambda: self._ci.verify_remote(self._sha, request["token"]))
        run = self.get(f"/actions/runs/{request['run_id']}")
        expected_title = f"Owner wallet {self._operation} {self._target} {self._fingerprint}"
        _require(run.get("head_sha") == self._sha and run.get("head_branch") == "main"
                 and run.get("head_repository", {}).get("full_name") == transport.REPOSITORY
                 and run.get("path") == WORKFLOW and run.get("event") == "workflow_dispatch"
                 and run.get("run_attempt") == 1 and run.get("status") == "in_progress"
                 and run.get("display_title") == expected_title,
                 "wallet_release_approval_run_mismatch")
        self._review(request["run_id"], "production")
        self._fingerprints = {f"{self._operation}-owner-wallet": self._fingerprint}
        self._validated = True

    def authorize(self, operation, sha, fingerprint):
        _require(sha == self._target, "wallet_release_application_revision_changed")
        return super().authorize(operation, self._sha, fingerprint)
