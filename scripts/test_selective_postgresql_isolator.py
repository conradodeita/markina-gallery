import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import selective_postgresql_isolator as isolator


def container_record():
    return {
        "Id": "a" * 64,
        "Name": "/fixture",
        "Image": "sha256:" + "b" * 64,
        "Config": {"Labels": {"run": "fixture"}},
        "HostConfig": {
            "NetworkMode": "none",
            "PortBindings": None,
            "Privileged": False,
            "Tmpfs": {
                "/var/lib/postgresql/data": isolator.TEMPFS_SPEC.split(":", 1)[1]
            },
        },
        "Mounts": [{"Type": "volume", "Name": "fixture", "Destination": "/pyp-socket"}],
    }


@pytest.mark.parametrize(
    "field,value",
    [
        ("NetworkMode", "host"),
        ("PortBindings", {"5432/tcp": [{"HostPort": "5432"}]}),
        ("Privileged", True),
        ("Tmpfs", {}),
    ],
)
def test_isolator_refuses_changed_security_boundary(monkeypatch, field, value):
    record = container_record()
    record["HostConfig"][field] = value
    monkeypatch.setattr(isolator, "_inspect", lambda *_: record)
    with pytest.raises(isolator.RestoreError, match="selective_isolator_unverified"):
        isolator._verify_container(
            "a" * 64, "fixture", {"run": "fixture"}, "sha256:" + "b" * 64
        )


def test_isolator_refuses_foreign_volume_mount(monkeypatch):
    record = container_record()
    record["Mounts"][0]["Name"] = "foreign"
    monkeypatch.setattr(isolator, "_inspect", lambda *_: record)
    with pytest.raises(isolator.RestoreError, match="selective_isolator_unverified"):
        isolator._verify_container(
            "a" * 64, "fixture", {"run": "fixture"}, "sha256:" + "b" * 64
        )


def test_isolator_accepts_exact_owned_container(monkeypatch):
    monkeypatch.setattr(isolator, "_inspect", lambda *_: container_record())
    isolator._verify_container(
        "a" * 64, "fixture", {"run": "fixture"}, "sha256:" + "b" * 64
    )


def test_existing_resource_is_preserved_before_any_creation(monkeypatch):
    from uuid import uuid4

    monkeypatch.setattr(isolator, "_names", lambda *_: {"existing"})
    monkeypatch.setattr(
        isolator,
        "_ensure_postgres_image",
        lambda: pytest.fail("inspected image on collision"),
    )
    with (
        pytest.raises(
            isolator.RestoreError, match="selective_resource_identity_conflict"
        ),
        isolator.provision_selective_postgres("12", "1", operation_id=uuid4()),
    ):
        pytest.fail("yielded an existing resource")


def test_cleanup_absent_resources_never_inspects_image_or_removes(monkeypatch):
    monkeypatch.setattr(isolator, "_names", lambda *_: set())
    monkeypatch.setattr(
        isolator, "_docker_text", lambda *_: pytest.fail("unexpected Docker mutation")
    )
    isolator.cleanup_selective_postgres("12", "1")


def test_cleanup_refuses_foreign_container_without_removal(monkeypatch):
    monkeypatch.setattr(isolator, "_names", lambda *_: {"pyp-tenant-pg-12-1"})
    monkeypatch.setattr(isolator, "_docker_text", lambda *_: "sha256:" + "b" * 64)
    record = container_record()
    record["Name"] = "/pyp-tenant-pg-12-1"
    record["Config"]["Labels"] = {"foreign": "fixture"}
    monkeypatch.setattr(isolator, "_inspect", lambda *_: record)
    monkeypatch.setattr(
        isolator, "_docker", lambda *_: pytest.fail("removed a foreign resource")
    )
    with pytest.raises(isolator.RestoreError, match="selective_isolator_unverified"):
        isolator.cleanup_selective_postgres("12", "1")
