"""Seleção e roteamento de provider com registros tenant-scoped sintéticos."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session

from app.auth import (
    AdminUser,
    MediaArchiveCoordinator,
    MediaArchiveCycle,
    MediaArchiveEvent,
    MediaArchiveObject,
    MediaArchiveOperation,
    MediaArchiveProviderBinding,
    MediaArchiveProviderCredentialRef,
    ParentGallery,
    PhotoFolder,
    Tenant,
    TenantAdmin,
    now,
)
from app.media_archive_manifest import (
    MediaArchiveManifestError,
    build_archive_manifest,
    build_archive_manifest_v2,
    canonical_manifest_bytes,
    parse_canonical_manifest,
)
from app.media_archive_provider_bindings import (
    MediaArchiveProviderBindingError,
    ProviderStorageRouter,
    resolve_object_provider,
    select_cycle_provider_and_queue_archive,
)
from tests.schema_fixtures import create_test_schema


class _ProviderAdapter:
    def upload_object(self, **_kwargs):
        raise AssertionError("Resolver de teste não deve executar transporte.")

    def read_object(self, **_kwargs):
        raise AssertionError("Resolver de teste não deve executar transporte.")

    def download_object(self, **_kwargs):
        raise AssertionError("Resolver de teste não deve executar transporte.")

    def delete_object(self, **_kwargs):
        raise AssertionError("Resolver de teste não deve executar transporte.")


@pytest.fixture
def client_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'provider-bindings.sqlite'}")

    @event.listens_for(engine, "connect")
    def enable_fk(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    create_test_schema(engine)
    try:
        with Session(engine, expire_on_commit=False) as db:
            yield db
    finally:
        engine.dispose()


def _context(db, *, with_credential: bool = True):
    tenant = Tenant()
    db.add(tenant)
    db.flush()
    photographer = AdminUser(
        email="photographer@example.test",
        password_hash="synthetic",
        totp_secret="synthetic",
        email_verified=True,
    )
    db.add(photographer)
    db.flush()
    db.add(TenantAdmin(tenant_id=tenant.id, admin_user_id=photographer.id, active=True))
    db.add(MediaArchiveCoordinator(id=1))
    gallery = ParentGallery(tenant_id=tenant.id, name="Galeria sintética")
    db.add(gallery)
    db.flush()
    folder = PhotoFolder(
        tenant_id=tenant.id,
        parent_gallery_id=gallery.id,
        name="Pasta sintética",
        purpose="content",
        status="released",
        position=1,
        released_at=now() - timedelta(days=90),
        access_duration_days=30,
        access_expires_at=now() - timedelta(days=60),
    )
    db.add(folder)
    db.flush()
    cycle = MediaArchiveCycle(
        tenant_id=tenant.id,
        parent_gallery_id=gallery.id,
        folder_id=folder.id,
        cycle_number=1,
        state="local",
    )
    provider = MediaArchiveProviderBinding(
        tenant_id=tenant.id,
        provider_kind="rclone_crypt",
        provider_identity_fingerprint="a" * 64,
        fingerprint_key_version=1,
        destination_identity="synthetic-local-root:tenant-a",
        status="active",
    )
    db.add_all([cycle, provider])
    db.flush()
    if with_credential:
        db.add(MediaArchiveProviderCredentialRef(
            tenant_id=tenant.id,
            provider_id=provider.id,
            credential_version=1,
            secret_ref="synthetic-secret-ref://provider-a/v1",
            status="current",
        ))
        db.flush()
    return tenant, photographer, folder, cycle, provider


def test_explicit_provider_selection_queues_once_and_is_idempotent(client_db):
    tenant, photographer, _photo, cycle, provider = _context(client_db)
    from app.media_archive_scheduler import enqueue_eligible_archive_operations

    assert enqueue_eligible_archive_operations(client_db, at=now()) == 0
    assert cycle.provider_id is None
    assert client_db.scalar(select(func.count(MediaArchiveOperation.id))) == 0

    first = select_cycle_provider_and_queue_archive(
        client_db,
        tenant_id=tenant.id,
        actor_admin_id=photographer.id,
        cycle_id=cycle.id,
        provider_id=provider.id,
        idempotency_key="synthetic-archive-select-001",
    )
    replay = select_cycle_provider_and_queue_archive(
        client_db,
        tenant_id=tenant.id,
        actor_admin_id=photographer.id,
        cycle_id=cycle.id,
        provider_id=provider.id,
        idempotency_key="synthetic-archive-select-001",
    )

    assert cycle.provider_id == provider.id
    assert first.id == replay.id
    assert first.status == "queued"
    assert first.details == {"provider_id": str(provider.id)}
    assert client_db.scalar(select(func.count(MediaArchiveOperation.id))) == 1
    assert client_db.scalar(select(func.count(MediaArchiveEvent.id))) == 1

    alternate = MediaArchiveProviderBinding(
        tenant_id=tenant.id,
        provider_kind="google_drive",
        provider_identity_fingerprint="e" * 64,
        fingerprint_key_version=1,
        destination_identity="synthetic-drive-root:tenant-a",
        status="active",
    )
    client_db.add(alternate)
    client_db.flush()
    client_db.add(MediaArchiveProviderCredentialRef(
        tenant_id=tenant.id,
        provider_id=alternate.id,
        credential_version=1,
        secret_ref="synthetic-secret-ref://drive/v1",
        status="current",
    ))
    client_db.flush()
    with pytest.raises(MediaArchiveProviderBindingError) as immutable:
        select_cycle_provider_and_queue_archive(
            client_db,
            tenant_id=tenant.id,
            actor_admin_id=photographer.id,
            cycle_id=cycle.id,
            provider_id=alternate.id,
            idempotency_key="synthetic-archive-select-002",
        )
    assert immutable.value.code == "cycle_provider_immutable"
    assert client_db.scalar(select(func.count(MediaArchiveOperation.id))) == 1


@pytest.mark.parametrize("failure", ["missing_binding", "missing_credential", "cross_tenant"])
def test_provider_selection_fails_closed_before_queue(client_db, failure):
    tenant, photographer, _photo, cycle, provider = _context(
        client_db,
        with_credential=failure not in {"missing_credential", "missing_binding"},
    )
    requested_provider_id = provider.id
    if failure == "missing_binding":
        client_db.delete(provider)
        client_db.flush()
    elif failure == "cross_tenant":
        other_tenant = Tenant()
        client_db.add(other_tenant)
        client_db.flush()
        other_provider = MediaArchiveProviderBinding(
            tenant_id=other_tenant.id,
            provider_kind="rclone_crypt",
            provider_identity_fingerprint="b" * 64,
            fingerprint_key_version=1,
            destination_identity="synthetic-local-root:tenant-b",
            status="active",
        )
        client_db.add(other_provider)
        client_db.flush()
        client_db.add(MediaArchiveProviderCredentialRef(
            tenant_id=other_tenant.id,
            provider_id=other_provider.id,
            credential_version=1,
            secret_ref="synthetic-secret-ref://provider-b/v1",
            status="current",
        ))
        client_db.flush()
        requested_provider_id = other_provider.id

    with pytest.raises(MediaArchiveProviderBindingError):
        select_cycle_provider_and_queue_archive(
            client_db,
            tenant_id=tenant.id,
            actor_admin_id=photographer.id,
            cycle_id=cycle.id,
            provider_id=requested_provider_id,
            idempotency_key=f"synthetic-archive-select-{failure}",
        )

    assert cycle.provider_id is None
    assert client_db.scalar(select(func.count(MediaArchiveOperation.id))) == 0
    assert client_db.scalar(select(func.count(MediaArchiveEvent.id))) == 0


def test_provider_identity_fields_are_immutable_but_binding_can_be_retired(client_db):
    _tenant, _photographer, _photo, _cycle, provider = _context(client_db)
    provider.status = "retired"
    provider.retired_at = now()
    client_db.flush()
    assert provider.status == "retired"
    provider.destination_identity = "synthetic-local-root:changed"
    with pytest.raises(ValueError, match="imutável"):
        client_db.flush()
    client_db.rollback()


def test_cycle_and_object_provider_ids_are_write_once(client_db):
    tenant, _photographer, _photo, cycle, provider = _context(client_db)
    cycle.provider_id = provider.id
    client_db.flush()
    cycle.provider_id = None
    with pytest.raises(ValueError, match="imutável"):
        client_db.flush()
    client_db.rollback()

    tenant, _photographer, _photo, cycle, provider = _context(client_db)
    cycle.provider_id = provider.id
    db_object = MediaArchiveObject(
        tenant_id=tenant.id,
        cycle_id=cycle.id,
        provider_id=provider.id,
        source_ref=f"photo:{uuid4()}:original",
        object_type="source",
        mime_type="image/jpeg",
        size_bytes=1,
        sha256="f" * 64,
    )
    client_db.add(db_object)
    client_db.flush()
    db_object.provider_id = None
    with pytest.raises(ValueError, match="imutável"):
        client_db.flush()
    client_db.rollback()


def test_resolver_accepts_exact_v2_binding_and_rejects_unproved_v1(client_db):
    tenant, _photographer, folder, cycle, provider = _context(client_db)
    operation = MediaArchiveOperation(
        tenant_id=tenant.id,
        cycle_id=cycle.id,
        operation_type="archive",
        status="completed",
        idempotency_key=str(uuid4()),
        details={"provider_id": str(provider.id)},
    )
    cycle.provider_id = provider.id
    provider.status = "retired"
    provider.retired_at = now()
    db_object = MediaArchiveObject(
        tenant_id=tenant.id,
        cycle_id=cycle.id,
        provider_id=provider.id,
        source_ref=f"photo:{uuid4()}:original",
        object_type="source",
        mime_type="image/jpeg",
        size_bytes=17,
        sha256="c" * 64,
        remote_object_id="syntheticRemoteId",
    )
    second_cycle_object = MediaArchiveObject(
        tenant_id=tenant.id,
        cycle_id=cycle.id,
        provider_id=provider.id,
        source_ref=f"derivative:{uuid4()}",
        object_type="derivative",
        mime_type="image/jpeg",
        size_bytes=19,
        sha256="e" * 64,
        remote_object_id="syntheticRemoteObjectA2",
    )
    client_db.add_all([operation, db_object, second_cycle_object])
    client_db.flush()

    _manifest, _encoded, _digest = build_archive_manifest_v2(
        cycle=cycle,
        operation=operation,
        objects=sorted([db_object, second_cycle_object], key=lambda row: str(row.id)),
        created_at=datetime(2026, 11, 30, tzinfo=UTC),
    )
    client_db.flush()

    resolved = resolve_object_provider(
        client_db,
        tenant_id=tenant.id,
        cycle_id=cycle.id,
        object_id=db_object.id,
    )
    assert resolved.provider_id == provider.id
    assert resolved.provider_kind == "rclone_crypt"
    second_folder = PhotoFolder(
        tenant_id=tenant.id,
        parent_gallery_id=folder.parent_gallery_id,
        name="Outra pasta sintética",
        purpose="content",
        status="released",
        position=2,
        released_at=now() - timedelta(days=90),
        access_duration_days=30,
        access_expires_at=now() - timedelta(days=60),
    )
    second_provider = MediaArchiveProviderBinding(
        tenant_id=tenant.id,
        provider_kind="google_drive",
        provider_identity_fingerprint="b" * 64,
        fingerprint_key_version=1,
        destination_identity="synthetic-drive-root:tenant-a",
        status="active",
    )
    client_db.add_all([second_folder, second_provider])
    client_db.flush()
    client_db.add(MediaArchiveProviderCredentialRef(
        tenant_id=tenant.id,
        provider_id=second_provider.id,
        credential_version=1,
        secret_ref="synthetic-secret-ref://provider-b/v1",
        status="current",
    ))
    second_cycle = MediaArchiveCycle(
        tenant_id=tenant.id,
        parent_gallery_id=folder.parent_gallery_id,
        folder_id=second_folder.id,
        cycle_number=1,
        state="archived",
        provider_id=second_provider.id,
    )
    client_db.add(second_cycle)
    client_db.flush()
    second_operation = MediaArchiveOperation(
        tenant_id=tenant.id,
        cycle_id=second_cycle.id,
        operation_type="archive",
        status="completed",
        idempotency_key=str(uuid4()),
        details={"provider_id": str(second_provider.id)},
    )
    second_object = MediaArchiveObject(
        tenant_id=tenant.id,
        cycle_id=second_cycle.id,
        provider_id=second_provider.id,
        source_ref=f"photo:{uuid4()}:original",
        object_type="source",
        mime_type="image/jpeg",
        size_bytes=23,
        sha256="d" * 64,
        remote_object_id="syntheticRemoteObjectB",
    )
    client_db.add_all([second_operation, second_object])
    client_db.flush()
    build_archive_manifest_v2(
        cycle=second_cycle,
        operation=second_operation,
        objects=[second_object],
        created_at=datetime(2026, 11, 30, tzinfo=UTC),
    )
    client_db.flush()

    adapter = _ProviderAdapter()
    second_adapter = _ProviderAdapter()
    router = ProviderStorageRouter({provider.id: adapter, second_provider.id: second_adapter})
    for action in ("archive", "restore", "delete_remote"):
        assert router.resolve(
            client_db,
            tenant_id=tenant.id,
            cycle_id=cycle.id,
            object_id=db_object.id,
            action=action,
        ) is adapter
    assert router.resolve(
        client_db,
        tenant_id=tenant.id,
        cycle_id=cycle.id,
        object_id=second_cycle_object.id,
        action="restore",
    ) is adapter
    assert router.resolve(
        client_db,
        tenant_id=tenant.id,
        cycle_id=second_cycle.id,
        object_id=second_object.id,
        action="restore",
    ) is second_adapter

    unavailable_router = ProviderStorageRouter({uuid4(): _ProviderAdapter()})
    with pytest.raises(MediaArchiveProviderBindingError) as missing_adapter:
        unavailable_router.resolve(
            client_db,
            tenant_id=tenant.id,
            cycle_id=cycle.id,
            object_id=db_object.id,
            action="restore",
        )
    assert missing_adapter.value.code == "provider_storage_unavailable"

    cycle.manifest_version = 1
    with pytest.raises(MediaArchiveProviderBindingError) as unavailable:
        resolve_object_provider(
            client_db,
            tenant_id=tenant.id,
            cycle_id=cycle.id,
            object_id=db_object.id,
        )
    assert unavailable.value.code == "legacy_binding_unavailable"
    with pytest.raises(MediaArchiveProviderBindingError) as legacy_route:
        router.resolve(
            client_db,
            tenant_id=tenant.id,
            cycle_id=cycle.id,
            object_id=db_object.id,
            action="restore",
        )
    assert legacy_route.value.code == "legacy_binding_unavailable"


def test_provider_router_rejects_foreign_tenant_object_before_adapter(client_db):
    tenant, _photographer, _folder, cycle, provider = _context(client_db)
    cycle.provider_id = provider.id
    foreign_tenant = Tenant()
    client_db.add(foreign_tenant)
    client_db.flush()
    db_object = MediaArchiveObject(
        tenant_id=tenant.id,
        cycle_id=cycle.id,
        provider_id=provider.id,
        source_ref=f"photo:{uuid4()}:original",
        object_type="source",
        mime_type="image/jpeg",
        size_bytes=17,
        sha256="c" * 64,
    )
    client_db.add(db_object)
    client_db.flush()
    router = ProviderStorageRouter({provider.id: _ProviderAdapter()})

    with pytest.raises(MediaArchiveProviderBindingError) as error:
        router.resolve(
            client_db,
            tenant_id=foreign_tenant.id,
            cycle_id=cycle.id,
            object_id=db_object.id,
            action="restore",
        )

    assert error.value.code == "archive_object_unavailable"


def test_v1_manifest_with_mixed_object_providers_fails_before_adapter(client_db):
    tenant, _photographer, _folder, cycle, provider = _context(client_db)
    alternate_provider = MediaArchiveProviderBinding(
        tenant_id=tenant.id,
        provider_kind="google_drive",
        provider_identity_fingerprint="b" * 64,
        fingerprint_key_version=1,
        destination_identity="synthetic-drive-root:tenant-a",
        status="active",
    )
    client_db.add(alternate_provider)
    client_db.flush()
    cycle.provider_id = provider.id
    operation = MediaArchiveOperation(
        id=uuid4(),
        tenant_id=tenant.id,
        cycle_id=cycle.id,
        operation_type="archive",
        status="completed",
        idempotency_key="synthetic-v1-mixed-provider",
        details={"provider_id": str(provider.id)},
    )
    first_object = MediaArchiveObject(
        id=uuid4(),
        tenant_id=tenant.id,
        cycle_id=cycle.id,
        provider_id=provider.id,
        source_ref=f"photo:{uuid4()}:original",
        object_type="source",
        mime_type="image/jpeg",
        size_bytes=17,
        sha256="a" * 64,
        remote_object_id="syntheticV1ObjectA",
    )
    mixed_object = MediaArchiveObject(
        id=uuid4(),
        tenant_id=tenant.id,
        cycle_id=cycle.id,
        provider_id=alternate_provider.id,
        source_ref=f"derivative:{uuid4()}",
        object_type="derivative",
        mime_type="image/jpeg",
        size_bytes=19,
        sha256="b" * 64,
        remote_object_id="syntheticV1ObjectB",
    )
    manifest, _encoded, _digest = build_archive_manifest(
        cycle=cycle,
        operation=operation,
        objects=[first_object, mixed_object],
        created_at=datetime(2026, 11, 30, tzinfo=UTC),
    )
    assert cycle.manifest_version == 1
    assert "provider_id" not in manifest
    assert first_object.provider_id != mixed_object.provider_id

    class SyntheticRouterLookup:
        def __init__(self, *rows):
            self.rows = list(rows)
            self.calls = 0

        def scalar(self, _statement):
            self.calls += 1
            if not self.rows:
                raise AssertionError("Router avançou além da validação V1.")
            return self.rows.pop(0)

    lookup = SyntheticRouterLookup(mixed_object, cycle, mixed_object)
    router = ProviderStorageRouter({
        provider.id: _ProviderAdapter(),
        alternate_provider.id: _ProviderAdapter(),
    })
    with pytest.raises(MediaArchiveProviderBindingError) as error:
        router.resolve(
            lookup,
            tenant_id=tenant.id,
            cycle_id=cycle.id,
            object_id=mixed_object.id,
            action="restore",
        )

    assert error.value.code == "legacy_binding_unavailable"
    assert lookup.calls == 3 and lookup.rows == []


def test_manifest_v2_requires_same_provider_in_header_and_every_object():
    provider_id = str(UUID("00000000-0000-4000-8000-000000000031"))
    manifest = {
        "schema_version": 2,
        "tenant_id": "00000000-0000-4000-8000-000000000001",
        "parent_gallery_id": "00000000-0000-4000-8000-000000000002",
        "folder_id": "00000000-0000-4000-8000-000000000003",
        "cycle_id": "00000000-0000-4000-8000-000000000004",
        "provider_id": provider_id,
        "operation_id": "00000000-0000-4000-8000-000000000005",
        "created_at": "2026-11-30T00:00:00.000000Z",
        "object_count": 1,
        "total_bytes": 12,
        "objects": [{
            "object_id": "00000000-0000-4000-8000-000000000006",
            "provider_id": provider_id,
            "source_ref": "photo:00000000-0000-4000-8000-000000000007:original",
            "object_type": "source",
            "mime_type": "image/jpeg",
            "size_bytes": 12,
            "sha256": "d" * 64,
            "remote_object_id": "syntheticRemoteId",
        }],
    }
    canonical, _digest = canonical_manifest_bytes(manifest)
    parsed, _parsed_digest = parse_canonical_manifest(canonical)
    assert parsed == manifest

    manifest["objects"][0]["provider_id"] = "00000000-0000-4000-8000-000000000099"
    with pytest.raises(MediaArchiveManifestError, match="Provider do objeto"):
        canonical_manifest_bytes(manifest)
