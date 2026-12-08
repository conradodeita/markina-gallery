"""Bind each protected 0135 action to the approved run and immutable build."""

from scripts import global_postgresql_publication_caller as transport
from scripts.login_photo_release_inventory import require
from scripts.owner_wallet_release_stage import git

BUILD = ".github/workflows/login-photo-0135-artifact.yml"
WORKFLOW = ".github/workflows/login-photo-0135-publication.yml"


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


def check_source(revision, support):
    git("merge-base", "--is-ancestor", "efa76b9485bf6da009c496ab459d1856bc3511b2", revision)
    git("merge-base", "--is-ancestor", revision, support)
    git("diff", "--quiet", revision, support, "--", "backend", "frontend", "docker")


class LoginPhotoApproval(transport.GitHubApproval):
    def __init__(self, request):
        super().__init__({"sha": request["support_sha"], "program": request["approval"],
                          "run_id": request["run_id"], "token": request["token"]})
        self.selection = request

    def validate(self):
        self._validated = False
        request = self.selection
        support = request["support_sha"]
        manifest = request["manifest"]
        revision, build = manifest["revision"], manifest["build_run_id"]
        transport.retry_api_read(lambda: self._ci.verify_remote(support, request["token"]))
        check_source(revision, support)
        run_id = request["run_id"]
        operation = request["operation"]
        approval = request["approval"]
        release = request["release"]
        run = self.get(f"/actions/runs/{run_id}")
        require(matches_run(run, support, WORKFLOW, "in_progress",
                            f"Login photo 0135 {request['profile']} {operation} {build} {release} {approval}"), "workflow_run_invalid")
        self._review(run_id, "production")
        build_run = self.get(f"/actions/runs/{build}")
        require(matches_run(build_run, revision, BUILD, "completed", f"Login photo 0135 build {revision}")
                and build_run.get("conclusion") == "success", "build_run_invalid")
        artifacts = self.get(f"/actions/runs/{build}/artifacts?per_page=100")
        results = artifacts.get("artifacts", [])
        require(artifacts.get("total_count") == 1 and len(results) == 1
                and results[0].get("name") == f"login-photo-0135-{revision}-{build}"
                and results[0].get("expired") is False, "build_artifact_invalid")
        self._fingerprints = {operation: approval}
        self._validated = True
        self.check()

    def check(self):
        request = self.selection
        self.authorize(request["operation"], request["support_sha"], request["approval"])
