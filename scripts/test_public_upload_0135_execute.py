from contextlib import nullcontext
from unittest.mock import Mock

import pytest

from scripts import public_upload_0135_execute as release


def configure(monkeypatch, *, index_healthy=True):
    calls = []
    roles = release.ORDER
    plan = {
        "revision": "1" * 40, "schema": release.TARGET_SCHEMA, "proxy": "proxy",
        "peers_count": 12, "replace": {role: {"model_digest": role} for role in roles},
    }
    selected = {role: {"Config": {"Labels": {}}, "Id": role} for role in (*roles, "db")}
    manifest = {
        "revision": plan["revision"],
        "images": {role: {"tag": role, "image_id": role} for role in release.APP_ROLES},
    }
    journal = Mock()
    monkeypatch.setattr(release, "ReleaseJournal", lambda *_: journal)
    monkeypatch.setattr(release, "ensure_root", lambda *_: None)
    monkeypatch.setattr(release, "collect", lambda _: (plan, selected, {}))
    monkeypatch.setattr(release, "same_peers", lambda *_: True)
    monkeypatch.setattr(release, "schema_revision", lambda _: release.TARGET_SCHEMA)
    monkeypatch.setattr(release, "verify_http", lambda: calls.append("http"))
    monkeypatch.setattr(release, "reload_existing_proxy", lambda _: calls.append("proxy"))
    monkeypatch.setattr(release, "check_drained", lambda _: calls.append("drained"))
    monkeypatch.setattr(release, "prepare_replacement", lambda *_: {"body": {
        "Labels": {release.RELEASE_LABEL: release.PROFILE},
    }})
    app = Mock()
    app.replace.side_effect = lambda name, *_: calls.append(name) or f"candidate-{name}"
    app.healthy.side_effect = lambda name, *_: calls.append(f"verified-{name}") or True
    monkeypatch.setattr(release, "WalletDockerEffects", lambda *a, **k: app)
    index = Mock()

    def replace_index(_source, _model, verify_drained):
        verify_drained()
        calls.append("index")
        return "candidate-index"

    index.replace_index.side_effect = replace_index
    index.healthy.side_effect = lambda *_: calls.append("verified-index") or index_healthy
    monkeypatch.setattr(release, "IndexEffects", lambda *a, **k: index)
    host = Mock()
    host.lock.side_effect = nullcontext
    return manifest, plan, host, journal, calls


def test_publish_checks_index_before_api_and_web(monkeypatch, tmp_path):
    manifest, plan, host, _, calls = configure(monkeypatch)
    receipt = release.publish(manifest, release.digest(plan), Mock(), host, tmp_path)
    assert receipt["schema"] == "20261207_0135"
    assert receipt["status"] == "published_verified"
    assert calls[:6] == ["drained", "index", "verified-index", "api", "verified-api", "web"]


def test_publish_stops_before_api_if_index_unhealthy(monkeypatch, tmp_path):
    manifest, plan, host, journal, calls = configure(monkeypatch, index_healthy=False)
    with pytest.raises(ValueError, match="index_candidate_unhealthy"):
        release.publish(manifest, release.digest(plan), Mock(), host, tmp_path)
    assert calls == ["drained", "index", "verified-index"]
    journal.record.assert_called_with("recovery_inventory_required")


def test_changed_inventory_requires_new_bound_approval(monkeypatch, tmp_path):
    manifest, _, host, journal, calls = configure(monkeypatch)
    with pytest.raises(ValueError, match="inventory_approval_changed"):
        release.publish(manifest, "1" * 64, Mock(), host, tmp_path)
    assert calls == []
    journal.begin.assert_not_called()
