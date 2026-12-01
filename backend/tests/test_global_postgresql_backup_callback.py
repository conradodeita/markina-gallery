from __future__ import annotations

import base64
import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import global_postgresql_backup_callback as callback
from app.auth import AdminUser, Base, GlobalPostgreSQLBackupOperation, GlobalPostgreSQLBackupRun

INSTANT = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)  # noqa: UP017 -- compatível com Python 3.10.
WORKFLOW_SHA = "b" * 40
WORKFLOW_RUN_ID = "918273645"
WORKFLOW_ATTEMPT = "1"
SNAPSHOT_ID = "aabbccddeeff0011"


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _token(private_key, claims: dict[str, object]) -> str:
    header = {"alg": "RS256", "typ": "JWT", "kid": "synthetic-test-key"}
    first = _b64url(json.dumps(header, separators=(",", ":")).encode())
    second = _b64url(json.dumps(claims, separators=(",", ":")).encode())
    signing_input = f"{first}.{second}".encode("ascii")
    signature = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{first}.{second}.{_b64url(signature)}"


def _claims(**overrides) -> dict[str, object]:
    epoch = int(INSTANT.timestamp())
    result: dict[str, object] = {
        "iss": callback.OIDC_ISSUER,
        "aud": callback.OIDC_AUDIENCE,
        "exp": epoch + 240,
        "iat": epoch - 30,
        "nbf": epoch - 30,
        "repository": callback.GITHUB_REPOSITORY,
        "event_name": "workflow_dispatch",
        "ref": "refs/heads/main",
        "workflow_ref": callback.GITHUB_WORKFLOW_REF,
        "environment": "production",
        "workflow_sha": WORKFLOW_SHA,
        "run_id": WORKFLOW_RUN_ID,
        "run_attempt": WORKFLOW_ATTEMPT,
    }
    result.update(overrides)
    return result


def _jwk(public_key) -> dict[str, str]:
    numbers = public_key.public_numbers()
    return {
        "kid": "synthetic-test-key",
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "n": _b64url(numbers.n.to_bytes((numbers.n.bit_length() + 7) // 8, "big")),
        "e": _b64url(numbers.e.to_bytes((numbers.e.bit_length() + 7) // 8, "big")),
    }


def _receipt(**overrides) -> dict[str, object]:
    result: dict[str, object] = {
        "run_id": WORKFLOW_RUN_ID,
        "attempt": WORKFLOW_ATTEMPT,
        "sha": WORKFLOW_SHA,
        "status": "validated",
        "error_code": "",
        "snapshot_id": SNAPSHOT_ID,
        "snapshot_created_at_utc": "2026-11-30T11:00:00.000Z",
        "archive_sha256": "a" * 64,
        "archive_size_bytes": 12345,
        "target_identity": f"pyp-global-pg-restore-{WORKFLOW_RUN_ID}-{WORKFLOW_ATTEMPT}",
        "started_at_utc": "2026-11-30T11:01:00.000Z",
        "completed_at_utc": "2026-11-30T11:02:00.000Z",
        "duration_ms": 60000,
        "postgres_version": "17.11",
        "schema_head": "20261130_0130",
        "cleanup": "verified",
    }
    result.update(overrides)
    return result


@pytest.fixture
def callback_client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(callback, "SessionLocal", factory)
    monkeypatch.setattr(callback, "now", lambda: INSTANT)
    monkeypatch.setattr(callback, "_fetch_jwks", lambda: {"keys": [_jwk(key.public_key())]})

    app = FastAPI()
    app.include_router(callback.router)
    with factory() as db:
        owner = AdminUser(
            email=f"restore-callback-{uuid4()}@example.test",
            password_hash="synthetic-hash",
            totp_secret="synthetic-totp",
            email_verified=True,
        )
        db.add(owner)
        db.flush()
        operation = GlobalPostgreSQLBackupOperation(
            actor_admin_id=owner.id,
            action="prepare_restore",
            idempotency_key=uuid4(),
            workflow_run_id=int(WORKFLOW_RUN_ID),
            workflow_run_attempt=int(WORKFLOW_ATTEMPT),
            status="running",
            started_at=INSTANT - timedelta(minutes=2),
        )
        backup_run = GlobalPostgreSQLBackupRun(
            scheduled_day=date(2026, 11, 30),
            status="validated",
            started_at=INSTANT - timedelta(hours=1),
            finished_at=INSTANT - timedelta(minutes=59),
            snapshot_id=SNAPSHOT_ID,
            dump_size_bytes=1000,
            duration_ms=500,
            verified=True,
            retention_status="complete",
        )
        db.add_all([operation, backup_run])
        db.commit()
        operation_id = operation.id
        backup_run_id = backup_run.id

    client = TestClient(app)
    try:
        yield client, factory, key, operation_id, backup_run_id
    finally:
        client.close()
        engine.dispose()


def _post(client, key, receipt: dict[str, object], *, claims=None):
    token = _token(key, _claims() if claims is None else claims)
    return client.post(
        f"/admin/platform/console{callback.CALLBACK_PATH}",
        headers={"Authorization": f"Bearer {token}"},
        json=receipt,
    )


def test_callback_persists_only_canonical_receipt_and_replay_conflict_fails_closed(callback_client):
    client, factory, key, operation_id, backup_run_id = callback_client
    receipt = _receipt()

    first = _post(client, key, receipt)
    assert first.status_code == 202
    assert first.json() == {"accepted": True, "status": "validated", "replayed": False}
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        saved_receipt = operation.restore_receipt_json
        saved_digest = operation.restore_receipt_sha256
        assert operation.backup_run_id == backup_run_id
        assert operation.workflow_run_id == int(WORKFLOW_RUN_ID)
        assert operation.error_code is None

    canonical = json.dumps(receipt, sort_keys=True, separators=(",", ":"))
    assert saved_receipt == canonical
    assert saved_digest == hashlib.sha256(canonical.encode()).hexdigest()

    replay = _post(client, key, receipt)
    assert replay.status_code == 202
    assert replay.json() == {"accepted": True, "status": "validated", "replayed": True}

    conflicting = _post(client, key, _receipt(duration_ms=60001))
    assert conflicting.status_code == 409
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        assert (operation.status, operation.error_code) == ("unknown", "restore_callback_conflict")
        assert operation.restore_receipt_json == canonical
        assert operation.restore_receipt_sha256 == saved_digest
        assert operation.backup_run_id is None


def test_malformed_replay_invalidates_prior_success_without_storing_body(callback_client):
    client, factory, key, operation_id, _backup_run_id = callback_client
    assert _post(client, key, _receipt()).status_code == 202
    token = _token(key, _claims())
    response = client.post(
        f"/admin/platform/console{callback.CALLBACK_PATH}",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        content=b"{not-json}",
    )
    assert response.status_code == 409
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        assert (operation.status, operation.error_code, operation.backup_run_id) == (
            "unknown", "restore_callback_conflict", None,
        )
        assert operation.restore_receipt_json == json.dumps(
            _receipt(), sort_keys=True, separators=(",", ":"),
        )
        assert b"not-json" not in operation.restore_receipt_json.encode()


def test_callback_replay_fails_closed_if_persisted_receipt_digest_is_inconsistent(callback_client):
    client, factory, key, operation_id, _backup_run_id = callback_client
    assert _post(client, key, _receipt()).status_code == 202
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        operation.restore_receipt_sha256 = "f" * 64
        db.commit()

    response = _post(client, key, _receipt())
    assert response.status_code == 202
    assert response.json() == {"accepted": False, "status": "unknown", "replayed": False}
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        assert (operation.status, operation.error_code, operation.backup_run_id) == (
            "unknown", "restore_callback_receipt_invalid", None,
        )


def test_callback_rejects_wrong_oidc_claims_without_mutating_ledger(callback_client):
    client, factory, key, operation_id, _backup_run_id = callback_client
    response = _post(client, key, _receipt(), claims=_claims(repository="other/repository"))
    assert response.status_code == 401
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        assert (operation.status, operation.error_code) == ("running", None)
        assert operation.restore_receipt_json is None


def test_callback_rejects_invalid_oidc_signature_without_mutating_ledger(callback_client):
    client, factory, _key, operation_id, _backup_run_id = callback_client
    unrelated_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = _token(unrelated_key, _claims())
    response = client.post(
        f"/admin/platform/console{callback.CALLBACK_PATH}",
        headers={"Authorization": f"Bearer {token}"},
        json=_receipt(),
    )
    assert response.status_code == 401
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        assert (operation.status, operation.error_code) == ("running", None)
        assert operation.restore_receipt_sha256 is None


def test_callback_invalid_receipt_never_marks_operation_validated(callback_client):
    client, factory, key, operation_id, _backup_run_id = callback_client
    response = _post(client, key, _receipt(sha="c" * 40))
    assert response.status_code == 202
    assert response.json() == {"accepted": False, "status": "unknown", "replayed": False}
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        assert (operation.status, operation.error_code) == (
            "unknown", "restore_callback_receipt_invalid",
        )
        assert operation.restore_receipt_json is None


def test_callback_missing_receipt_records_unknown_without_success(callback_client):
    client, factory, key, operation_id, _backup_run_id = callback_client
    token = _token(key, _claims())
    response = client.post(
        f"/admin/platform/console{callback.CALLBACK_PATH}",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        content=b"",
    )
    assert response.status_code == 202
    assert response.json() == {"accepted": False, "status": "unknown", "replayed": False}
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        assert (operation.status, operation.error_code) == (
            "unknown", "restore_callback_receipt_invalid",
        )
        assert operation.restore_receipt_sha256 is None


def test_callback_cleanup_failure_is_persisted_as_unknown(callback_client):
    client, factory, key, operation_id, _backup_run_id = callback_client
    response = _post(client, key, _receipt(
        status="unknown",
        error_code="restore_cleanup_unverified",
        cleanup="unverified",
    ))
    assert response.status_code == 202
    assert response.json() == {"accepted": True, "status": "unknown", "replayed": False}
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        assert operation.status == "unknown"
        assert operation.error_code == "restore_cleanup_unverified"
        assert '"cleanup":"unverified"' in operation.restore_receipt_json


def test_callback_cannot_validate_non_latest_snapshot(callback_client):
    client, factory, key, operation_id, _backup_run_id = callback_client
    with factory() as db:
        db.add(GlobalPostgreSQLBackupRun(
            scheduled_day=date(2026, 12, 1),
            status="validated",
            started_at=INSTANT,
            finished_at=INSTANT,
            snapshot_id="1122334455667788",
            dump_size_bytes=1000,
            duration_ms=500,
            verified=True,
            retention_status="complete",
        ))
        db.commit()

    response = _post(client, key, _receipt())
    assert response.status_code == 202
    assert response.json() == {"accepted": True, "status": "unknown", "replayed": False}
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        assert (operation.status, operation.error_code, operation.backup_run_id) == (
            "unknown", "restore_snapshot_not_latest", None,
        )


def test_callback_storage_migration_locks_before_guard_and_preserves_receipts():
    from pathlib import Path

    migration = (
        Path(__file__).resolve().parents[1]
        / "migrations/versions/20261130_0131_global_postgresql_backup_restore_receipt.py"
    ).read_text(encoding="utf-8")
    lock_position = migration.index("LOCK TABLE global_postgresql_backup_operation")
    guard_position = migration.index("SELECT EXISTS")
    assert lock_position < guard_position
    assert "ACCESS EXCLUSIVE MODE NOWAIT" in migration
    assert "restore_receipt_json IS NOT NULL OR restore_receipt_sha256 IS NOT NULL" in migration


def test_selective_oidc_requires_own_audience_and_workflow():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwks = lambda: {"keys": [_jwk(key.public_key())]}
    claims = _claims(
        aud="pick-your-pic:tenant-postgresql-recovery",
        workflow_ref=f"{callback.GITHUB_REPOSITORY}/.github/workflows/production-tenant-postgresql-recovery.yml@refs/heads/main",
    )
    assert callback._verify_oidc_token(_token(key, claims), instant=INSTANT, jwks_loader=jwks, selective=True) == claims
    with pytest.raises(callback.OIDCInvalid):
        callback._verify_oidc_token(_token(key, _claims()), instant=INSTANT, jwks_loader=jwks, selective=True)
    with pytest.raises(callback.OIDCInvalid):
        callback._verify_oidc_token(_token(key, claims), instant=INSTANT, jwks_loader=jwks)


def test_selective_http_callback_persists_authenticated_receipt_and_replay(callback_client):
    client, factory, key, operation_id, backup_run_id = callback_client
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        operation.selective_tenant_id = uuid4()
        operation.selective_snapshot_id = "a" * 64
        operation.selective_workflow_sha = WORKFLOW_SHA
        db.get(GlobalPostgreSQLBackupRun, backup_run_id).snapshot_id = "a" * 64
        db.commit()
    receipt = {
        "operation_id": str(operation_id), "workflow_run_id": int(WORKFLOW_RUN_ID),
        "workflow_attempt": 1, "workflow_sha": WORKFLOW_SHA, "snapshot_id": "a" * 64,
        "archive_sha256": "c" * 64, "database_cleanup": "verified", "isolator_cleanup": "verified",
    }
    url = "/admin/platform/console/tenant-postgresql-recovery/receipt"
    claims = _claims(
        aud="pick-your-pic:tenant-postgresql-recovery",
        workflow_ref=f"{callback.GITHUB_REPOSITORY}/.github/workflows/production-tenant-postgresql-recovery.yml@refs/heads/main",
    )
    headers = {"Authorization": f"Bearer {_token(key, claims)}"}
    assert client.post(url, json=receipt).status_code == 401
    first = client.post(url, json=receipt, headers=headers)
    assert first.status_code == 202, first.text
    assert first.json() == {"accepted": True, "replayed": False}
    assert client.post(url, json=receipt, headers=headers).json()["replayed"] is True
    # Um aviso tardio de incerteza não invalida o recibo íntegro já confirmado.
    late_unknown = client.post(url, json={"outcome": "unknown"}, headers=headers)
    assert late_unknown.status_code == 202
    assert late_unknown.json() == {"accepted": True, "replayed": True}
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        assert operation.status == "validated"
        assert operation.backup_run_id == backup_run_id
        assert operation.error_code is None
    assert client.post(url, json=receipt | {"isolator_cleanup": "unknown"}, headers=headers).status_code == 409
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        assert operation.status == "unknown"
        assert operation.error_code == "restore_callback_conflict"
        assert operation.backup_run_id is None
    # The original canonical receipt remains evidence but cannot restore success.
    assert client.post(url, json=receipt, headers=headers).status_code == 202
    with factory() as db:
        assert db.get(GlobalPostgreSQLBackupOperation, operation_id).status == "unknown"


def test_selective_failed_workflow_terminalizes_linked_operation(callback_client):
    client, factory, key, operation_id, _ = callback_client
    with factory() as db:
        op = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        op.selective_tenant_id = uuid4()
        op.selective_snapshot_id = "a" * 64
        op.selective_workflow_sha = WORKFLOW_SHA
        db.commit()
    claims = _claims(
        aud="pick-your-pic:tenant-postgresql-recovery",
        workflow_ref=f"{callback.GITHUB_REPOSITORY}/.github/workflows/production-tenant-postgresql-recovery.yml@refs/heads/main",
    )
    headers = {"Authorization": f"Bearer {_token(key, claims)}"}
    url = "/admin/platform/console/tenant-postgresql-recovery/receipt"
    assert client.post(url, json={"outcome": "unknown"}).status_code == 401
    assert client.post(url, json={"outcome": "unknown"}, headers=headers).status_code == 202
    assert client.post(url, json={"outcome": "unknown"}, headers=headers).json()["replayed"]
    with factory() as db:
        op = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        assert op.status == "unknown" and op.error_code == "restore_result_unknown"
        assert op.finished_at is not None and op.restore_receipt_json is None
