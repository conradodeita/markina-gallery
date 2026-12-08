"""Approval and artifact provenance for the upload release, preserving the production gate."""

from scripts import global_postgresql_publication_caller as transport
from scripts.login_photo_release_approval import (
    BUILD,
    LoginPhotoApproval,
    check_source,
    matches_run,
)
from scripts.owner_wallet_release_stage import git
from scripts.prepare_public_upload_index_overlay import PRODUCT
from scripts.public_upload_index_stage import require

WORKFLOW = ".github/workflows/public-upload-0135-publication.yml"


def check_product(revision, support):
    check_source(revision, support)
    git("merge-base", "--is-ancestor", PRODUCT, revision)
    git("diff", "--quiet", PRODUCT, revision, "--", "backend", "frontend", "docker")


def verify_product_ci(ci, revision, token):
    """Verify standard push/main CI for the sealed product ancestor."""
    runs = ci.paginate(
        "actions/workflows/ci.yml/runs", "workflow_runs", token,
        {"event": "push", "branch": "main", "head_sha": revision},
    )
    run = ci.select_run(runs, revision)
    jobs = ci.paginate(f"actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs", "jobs", token)
    ci.verify_jobs(jobs)


class PublicUploadApproval(LoginPhotoApproval):
    def validate(self):
        request = self.selection
        self._validated = False
        support = request["support_sha"]
        revision, build = request["manifest"]["revision"], request["manifest"]["build_run_id"]
        transport.retry_api_read(lambda: self._ci.verify_remote(support, request["token"]))
        transport.retry_api_read(lambda: verify_product_ci(self._ci, revision, request["token"]))
        check_product(revision, support)
        operation, release, approval = (request[p] for p in ("operation", "release", "approval"))
        run = self.get(f"/actions/runs/{request['run_id']}")
        title = f"Public upload 0135 {operation} {build} {release} {approval}"
        require(matches_run(run, support, WORKFLOW, "in_progress", title), "workflow_run_invalid")
        self._review(request["run_id"], "production")
        built = self.get(f"/actions/runs/{build}")
        require(matches_run(built, revision, BUILD, "completed", f"Login photo 0135 build {revision}")
                and built.get("conclusion") == "success", "build_run_invalid")
        results = self.get(f"/actions/runs/{build}/artifacts?per_page=100")
        artifacts = results.get("artifacts", [])
        require(results.get("total_count") == 1 and len(artifacts) == 1
                and artifacts[0].get("name") == f"login-photo-0135-{revision}-{build}"
                and artifacts[0].get("expired") is False, "artifact_invalid")
        self._fingerprints = {operation: approval}
        self._validated = True
        self.check()
