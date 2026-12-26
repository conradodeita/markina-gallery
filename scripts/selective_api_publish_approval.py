"""Authorize only a separately reviewed selective API publication run."""

from scripts.selective_api_stage_host import Approval


class PublishApproval(Approval):
    workflow = ".github/workflows/selective-api-0138-publish.yml"
    operation = "publish"


    def __init__(self, request, support, hostname):
        super().__init__(request, support)
        self.hostname = hostname

    def run_title(self):
        return f"{super().run_title()} {self.hostname}"


class ReadOnlyApproval(PublishApproval):
    workflow = ".github/workflows/selective-api-0138-validate.yml"
    operation = "validate"
    # This GET-only workflow checks the live service, not the candidate's test files.
    allowed_product_differences = frozenset({b"backend/tests/test_photographer_signup.py"})
