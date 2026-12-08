"""Bind the preview-only release and artifact to reviewed main runs."""

from scripts import global_postgresql_publication_caller as transport
from scripts.login_photo_release_approval import (
    LoginPhotoApproval,
    check_source,
    matches_run,
)
from scripts.login_photo_release_inventory import require
from scripts.owner_wallet_release_stage import git
from scripts.preview_adjustment_0135_contract import validate_manifest

BUILD = ".github/workflows/preview-adjustment-0135-artifact.yml"
WORKFLOW = ".github/workflows/preview-adjustment-0135-publication.yml"


class PreviewAdjustmentApproval(LoginPhotoApproval):
    def validate(self):
        self._validated = False
        request = self.selection
        support = request["support_sha"]
        manifest = validate_manifest(request["manifest"])
        product, build_support, build = (manifest[field] for field in ("product_sha", "support_sha", "build_run_id"))
        transport.retry_api_read(lambda: self._ci.verify_remote(support, request["token"]))
        check_source(product, build_support)
        git("merge-base", "--is-ancestor", build_support, support)
        git("diff", "--quiet", product, support, "--", "backend", "frontend", "docker")
        operation, release, approval = (request[field] for field in ("operation", "release", "approval"))
        run = self.get(f"/actions/runs/{request['run_id']}")
        title = f"Preview adjustment 0135 {operation} {build} {release} {approval}"
        require(matches_run(run, support, WORKFLOW, "in_progress", title), "preview_workflow_run_invalid")
        self._review(request["run_id"], "production")
        built = self.get(f"/actions/runs/{build}")
        require(matches_run(built, build_support, BUILD, "completed", f"Preview adjustment 0135 build {build_support}")
                and built.get("conclusion") == "success", "preview_build_run_invalid")
        results = self.get(f"/actions/runs/{build}/artifacts?per_page=100")
        artifacts = results.get("artifacts", [])
        require(results.get("total_count") == 1 and len(artifacts) == 1
                and artifacts[0].get("name") == f"preview-adjustment-0135-{product}-{build}"
                and artifacts[0].get("expired") is False, "preview_artifact_invalid")
        self._fingerprints = {operation: approval}
        self._validated = True
        self.check()
