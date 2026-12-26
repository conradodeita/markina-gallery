"""Authorize only a separately reviewed selective API publication run."""

from scripts.selective_api_stage_host import Approval


class PublishApproval(Approval):
    workflow = ".github/workflows/selective-api-0138-publish.yml"
    operation = "publish"
