"""Authenticated support/product/build evidence and protected web-only approval."""

from scripts import global_postgresql_publication_caller as transport
from scripts.web_only_release_contract import require

WORKFLOW = ".github/workflows/production-web-only-release.yml"


class WebApproval(transport.GitHubApproval):
    def __init__(self, request):
        super().__init__({"sha": request["support_sha"], "program": request["approval"],
                          "run_id": request["run_id"], "token": request["token"]})
        self.selection = request

    def validate(self):
        self._validated = False
        request = self.selection
        for sha in {request["support_sha"], request["manifest"]["product_sha"], request["manifest"]["support_sha"]}:
            transport.retry_api_read(lambda sha=sha: self._ci.verify_remote(sha, request["token"]))
        run = self.get(f"/actions/runs/{request['run_id']}")
        self._run(run, request["support_sha"], "in_progress")
        require(run.get("display_title") == (
            f"Web only {request['operation']} {request['manifest']['product_sha']} {request['approval']}"
        ), "approval_title_invalid")
        self._review(request["run_id"], "production")
        manifest = request["manifest"]
        build = self.get(f"/actions/runs/{manifest['build_run_id']}")
        self._run(build, manifest["support_sha"], "completed")
        require(build.get("conclusion") == "success" and build.get("display_title") == (
            f"Web only build {manifest['product_sha']} none"
        ), "build_run_invalid")
        artifacts = self.get(f"/actions/runs/{manifest['build_run_id']}/artifacts?per_page=100")
        expected = f"web-only-{manifest['product_sha']}-{manifest['build_run_id']}"
        require(artifacts.get("total_count") == 1 and len(artifacts.get("artifacts", [])) == 1
                and artifacts["artifacts"][0].get("name") == expected
                and artifacts["artifacts"][0].get("expired") is False, "build_artifact_invalid")
        require(self.get("/commits/main").get("sha") == request["support_sha"], "main_changed")
        self._fingerprints = {request["operation"]: request["approval"]}
        self._validated = True

    @staticmethod
    def _run(run, sha, status):
        require(run.get("head_sha") == sha and run.get("head_branch") == "main"
                and run.get("head_repository", {}).get("full_name") == transport.REPOSITORY
                and run.get("path") == WORKFLOW and run.get("event") == "workflow_dispatch"
                and run.get("run_attempt") == 1 and run.get("status") == status, "approval_run_invalid")

    def check(self):
        self.authorize(self.selection["operation"], self.selection["support_sha"], self.selection["approval"])
