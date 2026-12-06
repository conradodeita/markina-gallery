"""Exercise the GitHub run/review gate without calling GitHub."""

import pytest

from scripts.owner_wallet_release_approval import WORKFLOW, WalletPublicationApproval
from scripts.owner_wallet_release_preflight import PreflightError


@pytest.mark.parametrize("different_title", [False, True])
def test_approval_binds_main_workflow_review_and_application_sha(monkeypatch, different_title):
    support, target, fingerprint = "a" * 40, "b" * 40, "c" * 64
    approval = WalletPublicationApproval(support, target, 123, fingerprint, "synthetic")
    calls = []
    monkeypatch.setattr(approval._ci, "verify_remote", lambda sha, token: calls.append(("ci", sha)))
    monkeypatch.setattr(approval, "_review", lambda run, env: calls.append(("review", run, env)))
    run = {"head_sha": support, "head_branch": "main", "head_repository": {"full_name": "conradodeita/markina-gallery"},
           "path": WORKFLOW, "event": "workflow_dispatch", "run_attempt": 1, "status": "in_progress",
           "display_title": f"Owner wallet publish {target} {fingerprint if not different_title else 'wrong'}"}
    monkeypatch.setattr(approval, "get", lambda path: run if path.startswith("/actions/") else {"sha": support})
    if different_title:
        with pytest.raises(PreflightError, match="wallet_release_approval_run_mismatch"):
            approval.validate()
        assert calls == [("ci", support)]
    else:
        approval.validate()
        assert approval.authorize("publish-owner-wallet", target, fingerprint) is True
        with pytest.raises(PreflightError, match="wallet_release_application_revision_changed"):
            approval.authorize("publish-owner-wallet", support, fingerprint)
        assert calls == [("ci", support), ("review", 123, "production")]


def test_workflow_gates_production_and_checks_exact_bootstrap_blob():
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / WORKFLOW
    workflow = path.read_text(encoding="utf-8-sig")
    assert "on:\n  workflow_dispatch:" in workflow
    assert "github.ref == 'refs/heads/main'" in workflow
    assert "github.run_attempt == 1" in workflow
    assert "needs: [verify]" in workflow
    assert "environment: production" in workflow
    assert "git merge-base --is-ancestor" in workflow
    assert 'git cat-file blob' in workflow
    assert workflow.count('verify_main_ci_evidence.py --sha "$GITHUB_SHA"') == 2
