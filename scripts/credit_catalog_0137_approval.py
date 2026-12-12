"""Exact manual operation, integrated main CI and owner environment approval."""

from scripts import global_postgresql_publication_caller as transport
from scripts.credit_catalog_0137_contract import (
    HEX,
    SHA,
    require,
    verify_compatibility,
    verify_source,
)

WORKFLOW = ".github/workflows/credit-catalog-0137-publication.yml"
OPERATIONS = {"inventory", "prepare", "publish", "recovery-inventory", "recover"}


def matches_run(run, revision, path, status, title):
    return (
        run.get("head_sha") == revision
        and run.get("head_branch") == "main"
        and run.get("head_repository", {}).get("full_name") == transport.REPOSITORY
        and run.get("path") == path
        and run.get("event") == "workflow_dispatch"
        and run.get("run_attempt") == 1
        and run.get("status") == status
        and run.get("display_title") == title
    )


def validate_request(request, support):
    require(isinstance(request, dict) and set(request) == {
        "support_sha", "run_id", "token", "operation", "release", "approval"}, "request_fields_invalid")
    require(isinstance(support, str) and SHA.fullmatch(support) and request["support_sha"] == support
            and type(request["run_id"]) is int and request["run_id"] > 0
            and isinstance(request["token"], str) and request["token"]
            and isinstance(request["operation"], str) and request["operation"] in OPERATIONS,
            "request_invalid")
    operation, release, approval = (request[key] for key in ("operation", "release", "approval"))
    require(isinstance(release, str) and isinstance(approval, str), "fingerprint_invalid")
    if operation == "inventory":
        valid = release == approval == "none"
    elif operation in {"prepare", "publish"}:
        valid = HEX.fullmatch(release) and release == approval
    elif operation == "recovery-inventory":
        valid = HEX.fullmatch(release) and approval == "none"
    else:
        valid = HEX.fullmatch(release) and HEX.fullmatch(approval) and release != approval
    require(valid, "operation_approval_invalid")


class Approval(transport.GitHubApproval):
    def __init__(self, request):
        super().__init__({"sha": request["support_sha"], "program": request["approval"],
                          "run_id": request["run_id"], "token": request["token"]})
        self.selection = request

    def validate(self):
        self._validated = False
        request = self.selection
        validate_request(request, self._sha)
        transport.retry_api_read(lambda: self._ci.verify_remote(self._sha, request["token"]))
        verify_source(self._sha)
        if request["operation"] == "publish":
            verify_compatibility(self._sha)
        title = f"Credit catalog 0137 {request['operation']} {request['release']} {request['approval']}"
        require(matches_run(self.get(f"/actions/runs/{request['run_id']}"), self._sha,
                            WORKFLOW, "in_progress", title), "workflow_run_invalid")
        self._review(request["run_id"], "production")
        self._fingerprints = {request["operation"]: request["approval"]}
        self._validated = True
        self.check()

    def check(self):
        self.authorize(self.selection["operation"], self._sha, self.selection["approval"])
