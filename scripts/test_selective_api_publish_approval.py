from types import SimpleNamespace

import pytest


@pytest.mark.parametrize("operation", ["stage", "publish"])
def test_publish_approval_accepts_only_the_publication_run(monkeypatch, operation):
    pytest.importorskip("fcntl")
    from scripts import selective_api_stage_host as stage
    from scripts.selective_api_publish_approval import PublishApproval
    from scripts.selective_api_stage_models import StageError

    fingerprint = "b" * 64
    support = "a" * 40
    approval = object.__new__(PublishApproval)
    approval._sha = support
    approval.hostname = "synthetic-ready.pickyourpic.com.br"
    approval.selection = {"fingerprint": fingerprint, "run_id": 2, "token": "fixture"}
    approval._ci = SimpleNamespace(verify_remote=lambda *_args: None)
    events = []
    approval._review = lambda run, environment: events.append((run, environment))
    approval.authorize = lambda *args: events.append(args)
    monkeypatch.setattr(stage.transport, "git", lambda *_args: "")

    def get(path):
        if path == f"/actions/runs/{stage.PRODUCT_CI}":
            return {"head_sha": stage.SOURCE_SHA, "head_branch": "main",
                    "event": "push", "conclusion": "success"}
        assert path == "/actions/runs/2"
        return {
            "head_sha": support, "head_branch": "main", "path": f".github/workflows/selective-api-0138-{operation}.yml",
            "head_repository": {"full_name": stage.transport.REPOSITORY}, "event": "workflow_dispatch",
            "run_attempt": 1, "status": "in_progress",
            "display_title": f"Selective API 0138 {operation} {fingerprint} {approval.hostname}",
        }

    approval.get = get
    if operation == "stage":
        with pytest.raises(StageError, match="stage_run_unverified"):
            approval.validate()
        assert not approval._validated
        assert not events
    else:
        approval.validate()
        assert approval._validated
        assert events == [(2, "production"), ("publish", support, fingerprint)]
