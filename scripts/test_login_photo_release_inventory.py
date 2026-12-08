"""Exercise the limits of the read-only 0135 observation."""

from copy import deepcopy
from io import BytesIO

import pytest

pytest.importorskip("fcntl")

from scripts import login_photo_release_inventory as inventory
from scripts.login_photo_release_host import receive
from scripts.test_login_photo_release_contract import REVISION, BundleTests


def runtime():
    return {
        str(index) * 64: {
            "Id": str(index) * 64,
            "Image": "sha256:" + str(index) * 64,
            "Name": "/" + name,
            "Config": {"Labels": {
                "com.docker.compose.project": "markina-gallery-app-" + "a" * 32 if role in inventory.ROLES
                else "markina-gallery",
                "com.docker.compose.service": "nginx" if role == "proxy" else role,
            }, "Env": ["PRIVATE=fixture-must-not-be-exposed"]},
            "State": {"Running": True, "StartedAt": "started", "Status": "running", "Health": {"Status": "healthy"}},
            "RestartCount": 0,
        }
        for index, (role, name) in enumerate(inventory.NAMES.items(), 1)
    }


@pytest.mark.parametrize("schema, profile", [
    (inventory.INITIAL_SCHEMA, inventory.PROFILE),
    (inventory.TARGET_SCHEMA, inventory.API_WEB_PROFILE),
])
def test_inventory_binds_pair_schema_and_peers_without_exposing_env(monkeypatch, tmp_path, schema, profile):
    manifest = BundleTests().bundle(tmp_path)
    items = runtime()
    staged = {
        entry["tag"]: {"Id": entry["image_id"], "Os": "linux", "Architecture": "arm64", "Config": {"Labels": {
            "org.opencontainers.image.revision": REVISION, "com.markina-gallery.build-target": role,
        }}}
        for role, entry in manifest["images"].items()
    }
    monkeypatch.setattr(inventory, "containers", lambda: items)
    monkeypatch.setattr(inventory, "schema_revision", lambda _: schema)
    monkeypatch.setattr(inventory, "http_health", lambda: None)
    monkeypatch.setattr(inventory, "image", lambda ref: staged.get(ref, {}))
    monkeypatch.setattr(inventory, "lifecycle_configuration", lambda _: "fixture-lifecycle")
    monkeypatch.setattr(inventory, "prove_model", lambda *args: "model-" + args[1])
    plan, _ = inventory.observe(manifest, REVISION, 42, schema=schema)
    assert plan["schema"] == schema and plan["profile"] == profile
    assert set(plan["replace"]) == {"api", "web"}
    assert plan["peers_count"] == 2
    assert "fixture-must-not-be-exposed" not in repr(plan)
    baseline = plan["peers_digest"]
    items[plan["proxy"]]["State"]["StartedAt"] = "restarted"
    assert inventory.observe(manifest, REVISION, 42, schema=schema)[0]["peers_digest"] != baseline


def test_refuses_name_without_project_identity_and_wrong_schema(monkeypatch, tmp_path):
    items = runtime()
    invalid = deepcopy(items)
    invalid["1" * 64]["Config"]["Labels"]["com.docker.compose.project"] = "other"
    with pytest.raises(ValueError, match="container_labels_invalid_api"):
        inventory.select_runtime(invalid)
    manifest = BundleTests().bundle(tmp_path)
    monkeypatch.setattr(inventory, "containers", lambda: items)
    monkeypatch.setattr(inventory, "schema_revision", lambda _: inventory.TARGET_SCHEMA)
    with pytest.raises(ValueError, match="initial_schema_invalid"):
        inventory.observe(manifest, REVISION, 42)


def test_stage_verifies_entire_stream_before_import(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    manifest = BundleTests().bundle(source)
    payload = b"".join((source / f"{role}.tar.gz").read_bytes() for role in inventory.ROLES)
    for index, (data, criterion) in enumerate((
        (payload, None),
        (payload[:-1], "artifact_truncated"),
        (payload + b"extra", "artifact_trailing_data"),
        (bytes([payload[0] ^ 1]) + payload[1:], "archive_hash_invalid"),
    )):
        destination = tmp_path / str(index)
        destination.mkdir()
        if criterion is None:
            receive(BytesIO(data), destination, manifest)
        else:
            with pytest.raises(ValueError, match=criterion):
                receive(BytesIO(data), destination, manifest)
