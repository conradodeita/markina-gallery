from contextlib import contextmanager

import pytest

from scripts.selective_api_stage_models import StageError


def test_executor_refuses_inventory_drift_before_opening_publication(monkeypatch):
    pytest.importorskip('fcntl')
    from scripts import selective_api_oracle_publish as executor

    events = []

    class Host:
        def __init__(self, *_args):
            pass

        @contextmanager
        def lock(self):
            events.append("lock")
            yield
            events.append("unlock")

        def _assert_locked(self):
            assert events[0] == "lock"

    class Approval:
        selection = {"sha": "a" * 40}

        def check(self):
            events.append("approval")

    def unexpected(*_args, **_kwargs):
        pytest.fail("publication reached after inventory drift")

    monkeypatch.setattr(executor, "WalletDockerHost", Host)
    monkeypatch.setattr(executor, "capture", lambda _: [])
    monkeypatch.setattr(executor, "inventory", lambda *_args: {"fingerprint": "diverged"})
    monkeypatch.setattr(executor, "ReleaseJournal", unexpected)
    with pytest.raises(StageError, match="selective_publish_inventory_changed"):
        executor.publish_on_oracle(Approval(), "expected", npm_token="synthetic",
                                   webhook_source=b"# fixture", verify_ingress=unexpected)
    assert events == ["lock", "approval"]
