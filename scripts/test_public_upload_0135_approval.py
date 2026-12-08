"""The sealed product may precede the current main release-support commit."""

import sys
from unittest.mock import Mock

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="O executor roda em Linux.")


def test_product_ci_is_bound_to_the_exact_successful_historical_push():
    from scripts.public_upload_0135_approval import verify_product_ci

    revision = "a" * 40
    ci = Mock()
    ci.paginate.side_effect = [[{"id": 12}], [{"name": "backend"}]]
    ci.select_run.return_value = {"id": 12, "run_attempt": 2}
    verify_product_ci(ci, revision, "synthetic-token")

    ci.paginate.assert_any_call("actions/workflows/ci.yml/runs", "workflow_runs", "synthetic-token",
                                {"event": "push", "branch": "main", "head_sha": revision})
    ci.select_run.assert_called_once_with([{"id": 12}], revision)
    ci.paginate.assert_any_call("actions/runs/12/attempts/2/jobs", "jobs", "synthetic-token")
    ci.verify_jobs.assert_called_once_with([{"name": "backend"}])
    ci.verify_remote.assert_not_called()
