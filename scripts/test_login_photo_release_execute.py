"""Verify ordering and fail-closed release boundaries with synthetic effects."""

import json
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

pytest.importorskip("fcntl")

from scripts import login_photo_release_execute as release
from scripts import login_photo_release_oneoff as oneoff
from scripts.test_login_photo_release_contract import BundleTests
from scripts.web_only_release_contract import digest

PEER = "d" * 64
PROXY = "e" * 64
ORIGINALS = {"api": "1" * 64, "web": "2" * 64}
IMAGES = {"api": "sha256:" + "3" * 64, "web": "sha256:" + "4" * 64}
CANDIDATES = {"api": "5" * 64, "web": "6" * 64}


def test_oneoff_database_binding_and_private_input():
    db = {"Name": "/markina-gallery-db-1", "Config": {"Env": ["POSTGRES_DB=synthetic"]},
          "NetworkSettings": {"Networks": {"owned": {"Aliases": ["db"], "IPAddress": "172.20.0.6"}}}}
    api = {"Config": {"Env": ["DATABASE_URL=postgresql+psycopg://account:fake%40pass@db/synthetic"]},
           "NetworkSettings": {"Networks": {"owned": {}}}}
    private = oneoff.database_input(api, db)
    assert json.loads(private) == {"database_url": "postgresql+psycopg://account:fake%40pass@127.0.0.1:5432/synthetic"}
    body = oneoff.command_body("migration", IMAGES["api"], PEER, "a" * 64)
    assert "fake" not in repr(body)
    assert body["HostConfig"]["NetworkMode"] == "container:" + PEER
    assert body["HostConfig"]["ReadonlyRootfs"] and not body["HostConfig"].get("Mounts")
    api["Config"]["Env"][0] += "?host=other"
    with pytest.raises(ValueError, match="database_binding_invalid"):
        oneoff.database_input(api, db)


def fixture(monkeypatch, tmp_path):
    staging = tmp_path / "staging"
    staging.mkdir()
    manifest = BundleTests().bundle(staging)
    sources = {role: {"original": {"container_id": ORIGINALS[role]}, "model_digest": "model"}
               for role in release.ROLES}
    plan = {"backup": {"image": IMAGES["api"]}, "replace": sources, "proxy": PROXY, "peers_count": 2}
    chosen = {role: {"Config": {"Labels": {release.RELEASE_LABEL: "old-marker"}}} for role in release.ROLES}
    chosen["db"] = {"Id": PEER}
    events = []
    monkeypatch.setattr(release, "publication_plan", lambda _, **kwargs: (plan, chosen))
    monkeypatch.setattr(release, "ensure_root", lambda _: None)
    monkeypatch.setattr(release, "database_input", lambda *_: b"private")
    monkeypatch.setattr(release, "containers", dict)
    monkeypatch.setattr(release, "same_peers", lambda *_: True)
    monkeypatch.setattr(release, "verify_http", lambda: events.append("http_verified"))
    monkeypatch.setattr(release, "schema_revision", lambda _: release.TARGET_SCHEMA)
    monkeypatch.setattr(release, "image", lambda _: {"Config": {}})
    monkeypatch.setattr(release, "reload_existing_proxy", lambda _: events.append("proxy_reload"))
    monkeypatch.setattr(release, "prepare_replacement", lambda role, *_: {
        "name": release.NAMES[role], "body": {"Labels": {release.RELEASE_LABEL: "generated"}},
    })

    class Journal:
        def __init__(self, root, fingerprint):
            self.fingerprint = fingerprint

        def begin(self, plan):
            events.append("began")

        def record(self, event, detail):
            events.append(event)

    class Effects:
        def __init__(self, *_args, **_kwargs):
            pass

        def _no_container(self, name):
            assert name.startswith("pyp-login-photo-retained-")

        def replace(self, role, source, prepared):
            assert prepared["body"]["Labels"][release.RELEASE_LABEL] == "old-marker"
            events.append("replace_" + role)
            return CANDIDATES[role]

        def healthy(self, role, *_args):
            events.append("healthy_" + role)
            return True

        def inspect(self, cid):
            role = next(role for role, original in ORIGINALS.items() if original == cid)
            return {"Name": "/" + release.retained_name(role, digest(plan)), "State": {"Running": False}}

    monkeypatch.setattr(release, "ReleaseJournal", Journal)
    monkeypatch.setattr(release, "WalletDockerEffects", Effects)
    host = SimpleNamespace(lock=nullcontext, _assert_locked=lambda: None)
    auth = SimpleNamespace(check=lambda: None)
    return manifest, plan, events, host, auth


def test_publish_requires_verified_backup_then_expansion_then_pair(monkeypatch, tmp_path):
    manifest, plan, events, host, auth = fixture(monkeypatch, tmp_path)

    def oneoff_fixture(kind, *_args):
        events.append(kind)
        return {"snapshot_id": "a" * 64}

    monkeypatch.setattr(release, "run_oneoff", oneoff_fixture)
    result = release.publish(manifest, digest(plan), auth, host, tmp_path)
    assert result["status"] == "published_verified"
    assert events == ["began", "backup", "migration", "replace_api", "healthy_api", "replace_web", "healthy_web",
                      "proxy_reload_attempted", "proxy_reload", "proxy_reloaded", "healthy_api", "healthy_web",
                      "http_verified", "published_verified"]


def test_current_schema_publication_only_replaces_app_pair(monkeypatch, tmp_path):
    manifest, plan, events, host, auth = fixture(monkeypatch, tmp_path)
    plan.pop("backup")

    def forbidden(*args):
        pytest.fail("The API/web profile must not access backup or migration.")

    monkeypatch.setattr(release, "run_oneoff", forbidden)
    monkeypatch.setattr(release, "database_input", forbidden)
    result = release.publish(manifest, digest(plan), auth, host, tmp_path, schema=release.TARGET_SCHEMA)
    assert result["schema"] == release.TARGET_SCHEMA
    assert result["candidates"] == CANDIDATES
    assert result["backup"] is None
    assert [event for event in events if event.startswith("replace_")] == ["replace_api", "replace_web"]
    assert events[-2:] == ["http_verified", "published_verified"]


def test_unapproved_inventory_or_unverified_backup_cannot_expand(monkeypatch, tmp_path):
    manifest, plan, events, host, auth = fixture(monkeypatch, tmp_path)

    def oneoff_fixture(kind, *_args):
        events.append(kind)
        raise ValueError("backup_unverified")

    monkeypatch.setattr(release, "run_oneoff", oneoff_fixture)
    with pytest.raises(ValueError, match="approval_inventory_changed"):
        release.publish(manifest, "a" * 64, auth, host, tmp_path)
    assert not events
    with pytest.raises(ValueError, match="backup_unverified"):
        release.publish(manifest, digest(plan), auth, host, tmp_path)
    assert events == ["began", "backup"]


@pytest.mark.parametrize("created", [False, True])
def test_recovery_uses_known_originals_and_rejects_uncertain_create(monkeypatch, tmp_path, created):
    manifest = BundleTests().bundle(tmp_path)
    plan = {"profile": "login-photo-0135-v1", "manifest_digest": digest(manifest), "replace": {}, "peers_digest": "pinned", "database": PEER}
    for role in release.ROLES:
        plan["replace"][role] = {"original": {"container_id": ORIGINALS[role], "image_id": IMAGES[role]},
                                 "candidate_image": IMAGES[role], "original_lifecycle": "stable"}
    fingerprint = digest(plan)
    journal = release.ReleaseJournal(tmp_path, fingerprint)
    journal.begin(plan)
    journal.record("api_stop_attempted", ORIGINALS["api"])
    if created:
        journal.record("api_create_attempted", release.NAMES["api"])
    items = {PEER: {"Id": PEER, "Name": "/" + release.NAMES["db"]}}
    for role in release.ROLES:
        cid = ORIGINALS[role]
        items[cid] = {"Name": "/" + release.NAMES[role], "Id": cid, "Image": IMAGES[role],
                      "State": {"Running": role == "web"}}
    monkeypatch.setattr(release, "containers", lambda: items)
    monkeypatch.setattr(release, "same_peers", lambda *_: True)
    monkeypatch.setattr(release, "lifecycle_configuration", lambda _: "stable")
    monkeypatch.setattr(release, "schema_revision", lambda _: release.TARGET_SCHEMA)
    if created:
        with pytest.raises(ValueError, match="candidate_outcome_unknown_api"):
            release.recovery_inventory(manifest, fingerprint, tmp_path)
    else:
        proof, _, _, candidates = release.recovery_inventory(manifest, fingerprint, tmp_path)
        assert proof["schema"] == release.TARGET_SCHEMA
        assert proof["actions"] == {"api": [("start_original", ORIGINALS["api"])], "web": []}
        assert candidates == {}
