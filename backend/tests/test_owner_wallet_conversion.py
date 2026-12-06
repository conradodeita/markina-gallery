"""Guardas sintéticas da conversão explícita da carteira própria."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.responses import Response

from app import main, owner_wallet_conversion, photographer_credits
from app.auth import (
    AuditEvent,
    PhotoCreditOperation,
    PhotographerCreditEntry,
    TenantAdmin,
    TenantCreditWallet,
)
from app.system_monitor.access import is_owner
from tests.schema_fixtures import create_test_schema
from tests.test_photographer_credits import create_accounts, create_photo
from tests.test_tenant_client_isolation import client_db as _client_db
from tests.test_tenant_credit_purchase_postgres import postgres_schema as _postgres_schema

client_db = _client_db
postgres_schema = _postgres_schema
SHA = "a" * 40


def test_conversion_preserves_owner_authority_and_is_idempotent(client_db):
    owner_tenant, tenant, owner, _photographer = create_accounts(client_db)
    request_id = uuid4()
    with pytest.raises(HTTPException) as not_quiesced:
        owner_wallet_conversion.convert_owner_wallet(
            client_db, actor_admin_id=owner.id, request_id=request_id,
            owner_writes_quiesced=False, candidate_sha=SHA,
        )
    assert not_quiesced.value.status_code == 409
    assert client_db.get(TenantCreditWallet, owner_tenant.id).mode == "unmetered"

    converted = owner_wallet_conversion.convert_owner_wallet(
        client_db, actor_admin_id=owner.id, request_id=request_id,
        owner_writes_quiesced=True, candidate_sha=SHA,
    )
    assert converted == owner_tenant.id
    assert owner_wallet_conversion.convert_owner_wallet(
        client_db, actor_admin_id=owner.id, request_id=request_id,
        owner_writes_quiesced=True, candidate_sha=SHA,
    ) == owner_tenant.id
    with pytest.raises(HTTPException) as changed_candidate:
        owner_wallet_conversion.convert_owner_wallet(
            client_db, actor_admin_id=owner.id, request_id=request_id,
            owner_writes_quiesced=True, candidate_sha="b" * 40,
        )
    assert changed_candidate.value.status_code == 409
    assert client_db.get(TenantCreditWallet, owner_tenant.id).mode == "finite"
    assert client_db.get(TenantCreditWallet, tenant.id).mode == "finite"
    assert is_owner(client_db, owner.id)
    assert client_db.get(AuditEvent, request_id).event == "credit.owner_wallet_converted"
    assert client_db.get(AuditEvent, request_id).subject.startswith(f"{owner.id}:{SHA}:")
    assert client_db.scalar(select(func.count(AuditEvent.id)).where(
        AuditEvent.event == "credit.owner_wallet_converted",
    )) == 1


def test_conversion_refuses_ambiguous_membership_and_open_upload(client_db):
    owner_tenant, tenant, owner, _photographer = create_accounts(client_db)
    extra = TenantAdmin(tenant_id=tenant.id, admin_user_id=owner.id, active=True)
    client_db.add(extra)
    client_db.flush()
    with pytest.raises(HTTPException) as ambiguous:
        owner_wallet_conversion.convert_owner_wallet(
            client_db, actor_admin_id=owner.id, request_id=uuid4(),
            owner_writes_quiesced=True, candidate_sha=SHA,
        )
    assert ambiguous.value.status_code == 409
    extra.active = False
    client_db.flush()

    photo = create_photo(client_db, owner_tenant.id)
    client_db.add(PhotoCreditOperation(
        tenant_id=owner_tenant.id, photo_asset_id=photo.id,
        photo_asset_id_snapshot=photo.id, storage_key_snapshot=photo.storage_key,
        payload_fingerprint="a" * 64, status="reconciliation_required",
    ))
    client_db.flush()
    with pytest.raises(HTTPException) as active:
        owner_wallet_conversion.convert_owner_wallet(
            client_db, actor_admin_id=owner.id, request_id=uuid4(),
            owner_writes_quiesced=True, candidate_sha=SHA,
        )
    assert active.value.status_code == 409
    assert client_db.get(TenantCreditWallet, owner_tenant.id).mode == "unmetered"


def test_historical_usage_wallet_payload_is_private(client_db, monkeypatch):
    owner_tenant, other_tenant, owner, photographer = create_accounts(client_db)
    create_photo(client_db, owner_tenant.id)
    owner_wallet_conversion.convert_owner_wallet(
        client_db, actor_admin_id=owner.id, request_id=uuid4(),
        owner_writes_quiesced=True, candidate_sha=SHA,
    )
    monkeypatch.setattr(
        main, "require_admin",
        lambda _request: SimpleNamespace(subject_id=owner.id, tenant_id=owner_tenant.id),
    )
    response = Response()
    wallet = main.admin_credit_wallet(object(), response, client_db)["wallet"]
    assert wallet["available_credits"] == 0
    assert wallet["historical_usage"]["equivalent_credits"] == 1
    assert response.headers["Cache-Control"] == "private, no-store"

    monkeypatch.setattr(
        main, "require_admin",
        lambda _request: SimpleNamespace(subject_id=photographer.id, tenant_id=other_tenant.id),
    )
    wallet = main.admin_credit_wallet(object(), Response(), client_db)["wallet"]
    assert "historical_usage" not in wallet


def test_conversion_postgres_rollback_and_replay(postgres_schema):
    create_test_schema(postgres_schema)
    with Session(postgres_schema, expire_on_commit=False) as db:
        owner_tenant, other_tenant, owner, _photographer = create_accounts(db)
        db.commit()
        request_id = uuid4()
        extra = TenantAdmin(tenant_id=other_tenant.id, admin_user_id=owner.id, active=True)
        db.add(extra)
        db.flush()
        with pytest.raises(HTTPException) as ambiguous:
            owner_wallet_conversion.convert_owner_wallet(
                db, actor_admin_id=owner.id, request_id=request_id,
                owner_writes_quiesced=True, candidate_sha=SHA,
            )
        assert ambiguous.value.status_code == 409
        extra.active = False
        photo_in_progress = create_photo(db, owner_tenant.id)
        active = PhotoCreditOperation(
            tenant_id=owner_tenant.id, photo_asset_id=photo_in_progress.id,
            photo_asset_id_snapshot=photo_in_progress.id,
            storage_key_snapshot=photo_in_progress.storage_key,
            payload_fingerprint="b" * 64, status="reconciliation_required",
        )
        db.add(active)
        db.flush()
        with pytest.raises(HTTPException) as pending:
            owner_wallet_conversion.convert_owner_wallet(
                db, actor_admin_id=owner.id, request_id=request_id,
                owner_writes_quiesced=True, candidate_sha=SHA,
            )
        assert pending.value.status_code == 409
        db.delete(active)
        db.flush()
        assert owner_wallet_conversion.convert_owner_wallet(
            db, actor_admin_id=owner.id, request_id=request_id,
            owner_writes_quiesced=True, candidate_sha=SHA,
        ) == owner_tenant.id
        db.rollback()
        assert db.get(TenantCreditWallet, owner_tenant.id).mode == "unmetered"
        assert db.get(AuditEvent, request_id) is None
        assert owner_wallet_conversion.historical_usage(db, owner_tenant.id) is None
        db.add(PhotographerCreditEntry(
            tenant_id=owner_tenant.id, entry_type="owner_grant", delta=1,
            global_owner_admin_id=owner.id, idempotency_key="legacy-positive",
            source_reference="synthetic", description="synthetic",
        ))
        db.flush()
        with pytest.raises(HTTPException, match="saldo zero"):
            owner_wallet_conversion.convert_owner_wallet(
                db, actor_admin_id=owner.id, request_id=request_id,
                owner_writes_quiesced=True, candidate_sha=SHA,
            )
        assert db.get(TenantCreditWallet, owner_tenant.id).mode == "unmetered"
        db.rollback()

        create_photo(db, owner_tenant.id)
        imported = create_photo(db, owner_tenant.id)
        imported.available = False
        unconfirmed = create_photo(db, owner_tenant.id)
        unconfirmed.available = False
        create_photo(db, owner_tenant.id, purpose="cover_assets")
        create_photo(db, other_tenant.id)
        for _ in range(2):
            db.add(AuditEvent(
                tenant_id=owner_tenant.id, event="photo_asset.imported", subject=str(imported.id),
            ))
        db.flush()

        owner_wallet_conversion.convert_owner_wallet(
            db, actor_admin_id=owner.id, request_id=request_id,
            owner_writes_quiesced=True, candidate_sha=SHA,
        )
        db.commit()
        assert owner_wallet_conversion.convert_owner_wallet(
            db, actor_admin_id=owner.id, request_id=request_id,
            owner_writes_quiesced=True, candidate_sha=SHA,
        ) == owner_tenant.id
        assert db.get(TenantCreditWallet, other_tenant.id).mode == "finite"
        assert db.get(AuditEvent, request_id).tenant_id == owner_tenant.id
        summary = owner_wallet_conversion.historical_usage(db, owner_tenant.id)
        assert summary == {
            "photo_count": 2,
            "equivalent_credits": 2,
            "unconfirmed_photo_count": 1,
            "cutoff_at": db.get(AuditEvent, request_id).created_at,
        }
        assert owner_wallet_conversion.historical_usage(db, other_tenant.id) is None
        assert photographer_credits.wallet_snapshot(db, owner_tenant.id)["available_credits"] == 0
        assert photographer_credits.list_entries(db, owner_tenant.id) == []
        new_photo = create_photo(db, owner_tenant.id)
        with pytest.raises(HTTPException, match="Saldo insuficiente"):
            photographer_credits.reserve_photo_credit(
                db, owner_tenant.id, new_photo.id, new_photo.storage_key, "a" * 64,
            )
        assert owner_wallet_conversion.historical_usage(db, owner_tenant.id) == summary
        photographer_credits.grant_credits(
            db, owner.id, owner_tenant.id, 1, "postgres-owner-grant", "synthetic",
        )
        photo = create_photo(db, owner_tenant.id)
        operation = photographer_credits.reserve_photo_credit(
            db, owner_tenant.id, photo.id, photo.storage_key, "a" * 64,
        )
        assert operation is not None
        assert photographer_credits.consume_photo_credit(
            db, owner_tenant.id, photo.id, "a" * 64,
        ).delta == -1
        assert photographer_credits.wallet_snapshot(db, owner_tenant.id)["available_credits"] == 0
        photographer_credits.grant_credits(
            db, owner.id, other_tenant.id, 2, "postgres-other-grant", "synthetic",
        )
        assert photographer_credits.wallet_snapshot(db, other_tenant.id)["available_credits"] == 2
        assert is_owner(db, owner.id)
