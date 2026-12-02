"""Ensaio local integrado: PostgreSQL/Restic e mídia crypt→local, sem produção.

Executar exclusivamente no harness descartável de prove_global_postgresql_tenant_recovery.
O próprio harness exige container com interface loopback apenas e banco vazio.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import time
from datetime import timedelta
from pathlib import Path
from uuid import UUID, uuid4

from app import media_archive_billing as billing
from app import photographer_credits as credits
from app.auth import (
    AdminUser,
    MediaArchiveCoordinator,
    MediaArchiveCycle,
    MediaArchiveObject,
    MediaArchiveOperation,
    MediaArchiveProviderBinding,
    MediaArchiveProviderCredentialRef,
    MediaArchiveRecoveryCreditReservation,
    MediaArchiveRecoveryPricing,
    ParentGallery,
    PhotoAsset,
    PhotoFolder,
    PhotographerCreditEntry,
    TenantAdmin,
    TenantCreditWallet,
    now,
)
from app.media_archive_executor import (
    execute_archive_operation,
    execute_restore_operation,
)
from app.media_archive_manifest import (
    build_archive_manifest_v2,
    validate_stored_archive_manifest,
)
from app.media_archive_provider_bindings import (
    MediaArchiveProviderBindingError,
    ProviderStorageRouter,
    resolve_object_provider,
    select_cycle_provider_and_queue_archive,
)
from app.media_archive_worker import claim_next_operation
from app.owner_wallet_conversion import convert_owner_wallet
from app.rclone_media_archive_storage import (
    RcloneMediaArchiveConfig,
    RcloneMediaArchiveStorage,
)
from app.system_monitor.access import is_owner
from app.system_monitor.models import PlatformOwner
from app.totp_crypto import TotpSecretCipher
from prove_global_postgresql_tenant_recovery import main
from sqlalchemy import select
from sqlalchemy.orm import Session


def _storage(root: Path, tenant: UUID, provider: UUID):
    executable = Path(shutil.which("rclone") or "missing")
    private = root / "media-config" / tenant.hex
    private.mkdir(parents=True, mode=0o700)
    backing = private / "encrypted"
    backing.mkdir()
    config = private / "rclone.conf"
    config.touch(mode=0o600)
    env = {"PATH": os.environ["PATH"], "HOME": str(private)}
    passwords = [subprocess.check_output(
        [str(executable), "--config", str(config), "obscure", uuid4().hex], env=env, text=True,
    ).strip() for _ in range(2)]
    config.write_text(
        f"[base]\ntype = local\n[media]\ntype = crypt\nremote = base:{backing}\n"
        f"filename_encryption = standard\npassword = {passwords[0]}\npassword2 = {passwords[1]}\n",
        encoding="utf-8",
    )
    return RcloneMediaArchiveStorage(config=RcloneMediaArchiveConfig(
        executable=executable, config_file=config, remote_name="media", media_root="objects",
        tenant_id=tenant, provider_id=provider, chunk_bytes=65536, max_object_bytes=8 * 1024**2,
        timeout_seconds=30, max_read_attempts=2,
    ))


def _authenticated_request(engine, db, actor, tenant, cycle):
    from contextlib import closing

    from app import auth
    from app import main as api
    from fastapi import Response
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import sessionmaker

    db.get(AdminUser, actor).email_verified = True
    token = auth.create_session(db, Response(), auth.Role.ADMIN, actor, tenant_id=tenant)
    db.commit()
    original_auth, original_api = auth.SessionLocal, api.SessionLocal
    original_override = api.app.dependency_overrides.get(api.db_session)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    auth.SessionLocal = api.SessionLocal = factory
    def session_override():
        yield db
    api.app.dependency_overrides[api.db_session] = session_override
    try:
        with closing(TestClient(api.app, raise_server_exceptions=True)) as client:
            route = f"/admin/media-archive/cycles/{cycle.id}/recovery"
            payload = {"duration_days": 30, "idempotency_key": f"integrated-restore-{cycle.id}"}
            assert client.post(route, json=payload).status_code == 403
            client.cookies.set("markina_session", token)
            response = client.post(route, json=payload)
            assert response.status_code == 202, response.text
            replay = client.post(route, json=payload)
            assert replay.status_code == 202 and replay.json()["operation_id"] == response.json()["operation_id"]
            return response.json()
    finally:
        auth.SessionLocal, api.SessionLocal = original_auth, original_api
        if original_override is None:
            api.app.dependency_overrides.pop(api.db_session, None)
        else:
            api.app.dependency_overrides[api.db_session] = original_override


def exercise_media(engine, tenant_a: UUID, tenant_b: UUID, root: Path):
    # O harness de backup cria atores sem login; o fluxo ORM exige envelope válido.
    cipher = TotpSecretCipher.from_environment()
    started = time.monotonic()
    drive_evidence = []
    with engine.begin() as connection:
        for admin_id in connection.scalars(select(AdminUser.__table__.c.id)):
            connection.execute(AdminUser.__table__.update().where(AdminUser.__table__.c.id == admin_id).values(
                totp_secret_envelope=cipher.encrypt("synthetic-proof-only", admin_id=admin_id)))
    source = root / "media-source"
    staging = root / "media-staging"
    for key, path in (("MEDIA_SOURCE_ROOT", source), ("MEDIA_DERIVATIVES_ROOT", root / "derivatives"),
                      ("MEDIA_HISTORY_ROOT", root / "history")):
        os.environ[key] = str(path)
        path.mkdir()
    staging.mkdir(mode=0o700)
    evidence = []
    with Session(engine, expire_on_commit=False) as db:
        owner_id = db.get(PlatformOwner, 1).admin_user_id
        db.get(AdminUser, owner_id).email_verified = True
        db.commit()
        convert_owner_wallet(db, actor_admin_id=owner_id, request_id=uuid4(),
                             owner_writes_quiesced=True, candidate_sha="a" * 40)
        if db.get(MediaArchiveCoordinator, 1) is None:
            db.add(MediaArchiveCoordinator(id=1))
        pricing = db.get(MediaArchiveRecoveryPricing, 1)
        if pricing is None:
            db.add(MediaArchiveRecoveryPricing(id=1, recovery_fee_credits=2, updated_by_admin_id=owner_id))
        else:
            pricing.recovery_fee_credits, pricing.updated_by_admin_id = 2, owner_id
        db.commit()

        for tenant in (tenant_a, tenant_b):
            actor = db.scalar(select(TenantAdmin.admin_user_id).where(TenantAdmin.tenant_id == tenant))
            credits.grant_credits(db, owner_id, tenant, 3, f"integrated-{tenant}", "synthetic")
            parent = ParentGallery(tenant_id=tenant, name="Synthetic integrated", payment_required=False)
            db.add(parent)
            db.flush()
            folder = PhotoFolder(tenant_id=tenant, parent_gallery_id=parent.id, name="Synthetic folder",
                                 status="released", released_at=now() - timedelta(days=90),
                                 access_duration_days=30, access_expires_at=now() - timedelta(days=60))
            db.add(folder)
            db.flush()
            payload = b"synthetic-image-bytes-" + tenant.bytes
            photo_id = uuid4()
            photo = PhotoAsset(id=photo_id, tenant_id=tenant, parent_gallery_id=parent.id,
                               folder_id=folder.id, filename="synthetic.jpg",
                               storage_key=f"tenants/{tenant}/photos/{photo_id}/original.jpg")
            db.add(photo)
            provider = MediaArchiveProviderBinding(
                tenant_id=tenant, provider_kind="rclone_crypt", provider_identity_fingerprint="a" * 64,
                fingerprint_key_version=1, destination_identity=f"synthetic-local:{tenant}", status="active")
            db.add(provider)
            db.flush()
            db.add(MediaArchiveProviderCredentialRef(
                tenant_id=tenant, provider_id=provider.id, credential_version=1,
                secret_ref=f"synthetic://{tenant}/v1", status="current"))
            cycle = MediaArchiveCycle(tenant_id=tenant, parent_gallery_id=parent.id, folder_id=folder.id,
                                      cycle_number=1, state="local")
            db.add(cycle)
            db.flush()
            path = source / photo.storage_key
            path.parent.mkdir(parents=True)
            path.write_bytes(payload)
            operation = select_cycle_provider_and_queue_archive(
                db, tenant_id=tenant, cycle_id=cycle.id, provider_id=provider.id,
                actor_admin_id=actor, idempotency_key=f"integrated-archive-{cycle.id}")
            db.commit()
            storage = _storage(root, tenant, provider.id)
            router = ProviderStorageRouter({provider.id: storage})
            claim = claim_next_operation(db, eligible_provider_ids={provider.id})
            assert claim is not None and claim.operation_id == operation.id
            assert execute_archive_operation(db, claim, storage_resolver=router.resolve).status == "completed"
            assert not path.exists()
            request = _authenticated_request(engine, db, actor, tenant, cycle)
            assert request["owner_exempt"] is False
            request_id = UUID(request["operation_id"])
            db.commit()
            claim = claim_next_operation(db, eligible_provider_ids={provider.id})
            assert claim is not None and claim.operation_id == request_id
            # Docker's /dev/shm is a separate small tmpfs. Exercise the real
            # capacity guard, release and retry without mocking the filesystem.
            low_space = Path("/dev/shm/pyp-restore")
            low_space.mkdir(mode=0o700, exist_ok=True)
            failure = execute_restore_operation(db, claim, storage_resolver=router.resolve,
                                                staging_root=low_space)
            assert failure.status == "failed" and failure.error_code == "insufficient_space"
            assert credits.wallet_snapshot(db, tenant)["available_credits"] == 3
            reservation = db.scalar(select(MediaArchiveRecoveryCreditReservation).where(
                MediaArchiveRecoveryCreditReservation.operation_id == request_id))
            assert reservation.status == "released"
            assert not list(db.scalars(select(PhotographerCreditEntry).where(
                PhotographerCreditEntry.archive_operation_id == request_id)))
            retried = billing.request_recovery(
                db, tenant_id=tenant, actor_admin_id=owner_id, cycle_id=cycle.id, duration_days=30,
                idempotency_key=f"integrated-retry-{cycle.id}", retry_of_operation_id=request_id)
            request_id = UUID(retried["operation_id"])
            db.commit()
            claim = claim_next_operation(db, eligible_provider_ids={provider.id})
            assert claim is not None and claim.operation_id == request_id
            result = execute_restore_operation(db, claim, storage_resolver=router.resolve,
                                               staging_root=staging)
            assert result.status == "completed", result
            assert path.read_bytes() == payload
            entries = list(db.scalars(select(PhotographerCreditEntry).where(
                PhotographerCreditEntry.archive_operation_id == request_id)))
            assert len(entries) == 1 and entries[0].delta == -2
            assert credits.wallet_snapshot(db, tenant)["available_credits"] == 1
            db.refresh(cycle)
            assert cycle.manifest_version == 2 and cycle.provider_id == provider.id
            obj = db.scalar(select(MediaArchiveObject).where(
                MediaArchiveObject.cycle_id == cycle.id, MediaArchiveObject.object_type != "manifest"))
            foreign = tenant_b if tenant == tenant_a else tenant_a
            try:
                resolve_object_provider(db, tenant_id=foreign, cycle_id=cycle.id, object_id=obj.id)
                raise AssertionError("cross-tenant catalog lookup accepted")
            except MediaArchiveProviderBindingError:
                pass
            evidence.append((tenant, provider.id, cycle.id, hashlib.sha256(payload).hexdigest()))
            # Exact-object deletion is exercised outside the live cycle catalog.
            from io import BytesIO
            probe_key = "/".join(str(value) for value in (tenant, parent.id, folder.id, uuid4(), uuid4()))
            probe = storage.upload_object(object_key=probe_key, mime_type="image/jpeg",
                                          size_bytes=len(payload), sha256=hashlib.sha256(payload).hexdigest(),
                                          stream=BytesIO(payload))
            storage.delete_object(remote_id=probe.remote_id)
            storage.delete_object(remote_id=probe.remote_id)
            assert storage.read_object(remote_id=probe.remote_id) is None

            # Drive identity/catalog preservation only: no Google API or credential.
            drive = MediaArchiveProviderBinding(
                tenant_id=tenant, provider_kind="google_drive", provider_identity_fingerprint="d" * 64,
                fingerprint_key_version=1, destination_identity=f"synthetic-drive:{tenant}", status="active")
            db.add(drive)
            db.flush()
            drive_cycle = MediaArchiveCycle(tenant_id=tenant, parent_gallery_id=parent.id, folder_id=folder.id,
                                            cycle_number=2, state="archived", provider_id=drive.id,
                                            archived_at=now())
            db.add(drive_cycle)
            db.flush()
            drive_obj = MediaArchiveObject(tenant_id=tenant, cycle_id=drive_cycle.id, provider_id=drive.id,
                                           object_type="source", source_ref=f"photo:{photo.id}:original",
                                           mime_type="image/jpeg", size_bytes=len(payload),
                                           sha256=hashlib.sha256(payload).hexdigest(),
                                           remote_object_id=f"synthetic-drive-{uuid4().hex}")
            db.add(drive_obj)
            db.flush()
            drive_op = MediaArchiveOperation(id=uuid4(), tenant_id=tenant, cycle_id=drive_cycle.id,
                                             operation_type="archive", status="completed", actor_type="system",
                                             idempotency_key=f"synthetic-drive-{drive_cycle.id}",
                                             details={"provider_id": str(drive.id)})
            db.add(drive_op)
            build_archive_manifest_v2(cycle=drive_cycle, operation=drive_op, objects=[drive_obj])
            db.commit()
            drive_evidence.append((tenant, drive.id, drive_cycle.id, drive_obj.id, drive_obj.remote_object_id))
        assert is_owner(db, owner_id)
    print(f"PASS: cold media engine, failure/release/retry, exact deletion, cross-tenant denial ({time.monotonic()-started:.1f}s)", flush=True)

    def verify(target):
        with Session(target) as db:
            for tenant, provider, cycle_id, _checksum in evidence:
                assert db.get(TenantCreditWallet, tenant).mode == "finite"
                assert credits.wallet_snapshot(db, tenant)["available_credits"] == 1
                assert db.get(MediaArchiveProviderBinding, provider).tenant_id == tenant
                cycle = db.get(MediaArchiveCycle, cycle_id)
                assert cycle.provider_id == provider and cycle.manifest_version == 2
                objects = list(db.scalars(select(MediaArchiveObject).where(
                    MediaArchiveObject.tenant_id == tenant, MediaArchiveObject.cycle_id == cycle_id)))
                assert objects and all(obj.provider_id == provider for obj in objects)
            for tenant, provider, cycle_id, object_id, remote_id in drive_evidence:
                assert db.get(MediaArchiveProviderBinding, provider).tenant_id == tenant
                cycle = db.get(MediaArchiveCycle, cycle_id)
                obj = db.get(MediaArchiveObject, object_id)
                manifest, _ = validate_stored_archive_manifest(cycle)
                assert cycle.provider_id == provider and obj.provider_id == provider
                assert obj.remote_object_id == remote_id
                assert manifest["objects"][0]["remote_object_id"] == remote_id
                try:
                    resolve_object_provider(db, tenant_id=tenant, cycle_id=cycle_id, object_id=object_id)
                    raise AssertionError("Drive metadata without credential became resolvable")
                except MediaArchiveProviderBindingError as exc:
                    assert exc.code == "provider_credential_unavailable"
        print("PASS: both finite tenants, crypt/local archive+restore, one debit, provider bindings restored", flush=True)
    return verify


if __name__ == "__main__":
    started = time.monotonic()
    for tool in ("restic", "rclone", "pg_dump"):
        print(subprocess.check_output([tool, "--version" if tool == "pg_dump" else "version"],
                                      text=True).splitlines()[0], flush=True)
    main(prepare_fixture=exercise_media)
    print(f"PASS: integrated exercise finished ({time.monotonic()-started:.1f}s)", flush=True)
