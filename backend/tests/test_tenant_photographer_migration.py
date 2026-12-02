"""Cadeia Alembic e rollback da transição, somente em bancos sintéticos próprios."""

import importlib.util
import os
import re
import subprocess
import sys
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app import auth
from app.ownership_schema import SHARED_TABLES
from tests.tenant_fixtures import FIXTURE_TENANT_ID
from tests.tenant_fixtures import insert_legacy_model as insert_model
from tests.test_integration_secrets import secret_keyring  # noqa: F401

BACKEND = Path(__file__).resolve().parents[1]
FOUNDATION = "20260929_0069"
TRANSITION = "20260930_0070"
# Head corrente usado nos cenários de catálogo; as revisões históricas abaixo
# continuam explicitamente pinadas às versões que estão testando.
CURRENT_SCHEMA = "20261201_0133"
POST_TRANSITION_TABLES = frozenset({
    "platform_admin_event", "photographer_signup", "google_drive_connection", "google_drive_oauth_attempt",
    "installation_operator", "platform_owner", "system_monitor_grant",
    "system_monitor_activity", "system_monitor_bucket", "system_monitor_sample",
    "system_monitor_worker", "system_monitor_incident", "system_monitor_transition",
    "facial_embedding_experiment_setting", "facial_search_consent_proof",
    "admin_totp_recovery_code",
    "provider_payment", "provider_payment_attempt", "provider_payment_receipt",
    "provider_payment_correction", "raw_development_settings", "raw_development_job",
    "mercadopago_account", "mercadopago_payment", "mercadopago_webhook", "payment_preferences",
    "mercadopago_credit_purchase", "mercadopago_credit_purchase_event",
    "tenant_credit_wallet", "photographer_credit_package", "photographer_credit_entry",
    "photo_credit_operation", "photo_credit_operation_event",
    "photographer_credit_allocation_event",
    "global_postgresql_backup_run", "global_postgresql_backup_operation",
})


def migrate(url, revision, *, downgrade=False, succeeds=True):
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "downgrade" if downgrade else "upgrade", revision],
        cwd=BACKEND, env={**os.environ, "DATABASE_URL": url}, capture_output=True, text=True, check=False,
    )
    assert (result.returncode == 0) == succeeds, result.stderr
    return result




@pytest.fixture(scope="module")
def baseline_template():
    url = os.getenv("PHOTOGRAPHER_TEST_DATABASE_URL")
    if not url:
        pytest.skip("PHOTOGRAPHER_TEST_DATABASE_URL não configurada")
    parsed = sa.engine.make_url(url)
    assert parsed.host == "127.0.0.1" and parsed.port == 15470
    assert parsed.database == "pyp_photographer_test"
    control = sa.create_engine(parsed, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    name = f"pilot_template_{uuid4().hex}"
    with control.connect() as connection:
        connection.execute(sa.text(f'CREATE DATABASE "{name}"'))
    try:
        migrate(parsed.set(database=name).render_as_string(hide_password=False), FOUNDATION)
        yield parsed, name, control
    finally:
        with control.connect() as connection:
            connection.execute(sa.text(f'DROP DATABASE "{name}"'))
        control.dispose()


@pytest.fixture
def migration_db(baseline_template):
    parsed, template, control = baseline_template
    name = f"pilot_migration_{uuid4().hex}"
    with control.connect() as connection:
        connection.execute(sa.text(f'CREATE DATABASE "{name}" TEMPLATE "{template}"'))
    url = parsed.set(database=name).render_as_string(hide_password=False)
    engine = sa.create_engine(url, poolclass=NullPool)
    try:
        yield url, engine
    finally:
        engine.dispose()
        with control.connect() as connection:
            connection.execute(sa.text(f'DROP DATABASE "{name}"'))


def snapshot(connection):
    metadata = sa.MetaData()
    metadata.reflect(connection)
    return metadata, {
        name: sorted((tuple(row) for row in connection.execute(table.select())), key=repr)
        for name, table in metadata.tables.items()
    }


def assert_preserved(connection, before):
    metadata, rows = before
    for name, old in rows.items():
        if name == "alembic_version":
            continue
        after = sorted((tuple(row) for row in connection.execute(metadata.tables[name].select())), key=repr)
        assert after == old, name


def assert_catalog(connection, baseline):
    inspector = sa.inspect(connection)
    assert not POST_TRANSITION_TABLES & set(inspector.get_table_names())
    assert set(inspector.get_table_names()) == set(baseline.tables)
    additions = {}
    for table, column, _definition in revision_module().PLAN["add_columns"]:
        additions.setdefault(table, set()).add(column)
    for name, target in auth.Base.metadata.tables.items():
        # Contrato histórico 0070: tabelas/colunas de revisions posteriores ainda não existem.
        if name not in baseline.tables:
            continue
        actual_columns = {column["name"]: column for column in inspector.get_columns(name)}
        allowed_columns = set(baseline.tables[name].c.keys()) | additions.get(name, set())
        future_columns = {name: set(target.c.keys()) - allowed_columns}
        future_nullability = {
                "admin_user": {"totp_secret": False},
            "private_upload_batch": {"derived_gallery_id": False},
        }
        historical_columns = [column for column in target.c if column.name not in future_columns.get(name, set())]
        assert set(actual_columns) == {column.name for column in historical_columns}, name
        assert all(
            actual_columns[column.name]["nullable"]
            == future_nullability.get(name, {}).get(column.name, column.nullable)
            for column in historical_columns
        ), name
        actual_fk = {
            (tuple(f["constrained_columns"]), f["referred_table"], tuple(f["referred_columns"]))
            for f in inspector.get_foreign_keys(name)
        }
        expected_fk = {
            (tuple(e.parent.name for e in f.elements), f.referred_table.name, tuple(e.column.name for e in f.elements))
            for f in target.foreign_key_constraints
            if not any(e.parent.name in future_columns.get(name, set()) for e in f.elements)
        }
        assert actual_fk == expected_fk, name
        assert set(inspector.get_pk_constraint(name)["constrained_columns"]) == set(target.primary_key.columns.keys())
        actual_unique = {tuple(u["column_names"]) for u in inspector.get_unique_constraints(name)}
        expected_unique = {
            tuple(column.name for column in u.columns)
            for u in target.constraints
            if isinstance(u, sa.UniqueConstraint) and u.name not in {
                "uq_tenant_canonical_host",
                # Added by 0113; it is not part of the historical 0070 catalog.
                "uq_owner_photo_folder_id_derived_gallery_id_tenant_id",
            }
            and all(column.name in allowed_columns for column in u.columns)
        }
        expected_unique |= {
            ("tenant_id", "photo_asset_id"),
        } if name == "private_upload_batch_asset" else set()
        assert actual_unique == expected_unique, name
        actual_indexes = {i["name"]: (tuple(i["column_names"]), i["unique"])
                          for i in inspector.get_indexes(name) if not i.get("duplicates_constraint")}
        expected_indexes = {i.name: (tuple(column.name for column in i.columns), i.unique) for i in target.indexes
                            if not any(column.name in future_columns.get(name, set()) for column in i.columns)}
        assert expected_indexes.items() <= actual_indexes.items(), name
        # Índices legados não únicos podem ser preservados mesmo quando não
        # declarados no ORM; nenhuma unicidade global extra pode sobreviver.
        assert all(not unique for key, (_, unique) in actual_indexes.items() if key not in expected_indexes), name
        by_name = {i["name"]: i for i in inspector.get_indexes(name)}
        for index in target.indexes:
            if any(column.name not in allowed_columns for column in index.columns):
                continue
            historical_index = next((item for item in baseline.tables[name].indexes
                                     if item.name == index.name), index)
            expected_where = historical_index.dialect_kwargs.get("postgresql_where")
            if expected_where is None:
                continue
            expression = (expected_where if isinstance(expected_where, str) else str(
                expected_where.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})))
            actual_where = by_name[index.name].get("dialect_options", {}).get("postgresql_where")
            normalize = lambda sql: re.sub(r"[()\s]", "", str(sql).replace("::text", "")).lower()
            assert normalize(expression) == normalize(actual_where), index.name


def legacy(connection):
    owner = connection.scalar(sa.text("SELECT id FROM tenant"))
    admin, client, parent, gallery, folder, photo, order, event, session = (uuid4() for _ in range(9))
    insert_model(connection, auth.AdminUser, id=admin, email="synthetic@example.test",
                 password_hash="synthetic-hash", totp_secret="synthetic-totp", email_verified=True)
    insert_model(connection, auth.TenantAdmin, tenant_id=owner, admin_user_id=admin)
    insert_model(connection, auth.Client, id=client, full_name="Sintética", phone_e164="+5511999990001")
    insert_model(connection, auth.ClientPhone, client_id=client, phone_e164="+5511999990001",
                 verified_at=auth.now())
    insert_model(connection, auth.ParentGallery, id=parent, tenant_id=owner, name="Origem sintética")
    insert_model(connection, auth.DerivedGallery, id=gallery, tenant_id=owner, parent_gallery_id=parent,
                 client_id=client, name="Privada sintética")
    insert_model(connection, auth.PhotoFolder, id=folder, parent_gallery_id=parent, name="Lote sintético")
    insert_model(connection, auth.PhotoAsset, id=photo, tenant_id=owner, parent_gallery_id=parent,
                 folder_id=folder, filename="synthetic.jpg", storage_key="legacy/synthetic.jpg")
    connection.execute(sa.text("UPDATE parent_gallery SET cover_photo_id=:photo WHERE id=:parent"),
                       {"photo": photo, "parent": parent})
    insert_model(connection, auth.GalleryClientState, parent_gallery_id=parent, client_id=client)
    insert_model(connection, auth.PhotoSelection, parent_gallery_id=parent, client_id=client, photo_asset_id=photo)
    insert_model(connection, auth.GalleryAccess, gallery_id=parent, client_id=client)
    insert_model(connection, auth.GalleryAccess, gallery_id=gallery, client_id=client)
    old_capability = uuid4()
    insert_model(connection, auth.GalleryAccessCapability, id=old_capability, parent_gallery_id=parent,
                 scope="public_gallery", token_hash="a" * 64, status="revoked", actor_admin_id=admin)
    insert_model(connection, auth.GalleryAccessCapability, parent_gallery_id=parent,
                 scope="public_gallery", token_hash="b" * 64, rotated_from_id=old_capability, actor_admin_id=admin)
    insert_model(connection, auth.SaleOrder, id=order, client_id=client, parent_gallery_id=parent,
                 parent_gallery_id_snapshot=parent, parent_gallery_name_snapshot="Origem sintética",
                 derived_gallery_name_snapshot="Sintética", payment_status="confirmed", total_cents=12345)
    insert_model(connection, auth.SaleOrderItem, sale_order_id=order, photo_asset_id=photo,
                 photo_asset_id_snapshot=photo, filename_snapshot="synthetic.jpg", unit_price_cents=12345)
    insert_model(connection, auth.GlobalPixSettings, admin_user_id=admin, status="active", copy_paste="synthetic-pix")
    insert_model(connection, auth.BrandingSettings, login_title="Marca sintética", logo_key="legacy/synthetic-logo.png")
    connection.execute(sa.text("UPDATE preview_adjustment_settings SET generation=3, strength=25 WHERE id=1"))
    insert_model(connection, auth.AssetFileCleanup, paths=["legacy/synthetic.jpg"])
    insert_model(connection, auth.GalleryMembershipNotificationOutbox, parent_gallery_id=None,
                 event_key="synthetic-orphan-history", event_type="private_created",
                 parent_name_snapshot="Origem removida", derived_name_snapshot="Privada removida")
    insert_model(connection, auth.MediaJob, photo_asset_id=photo, kind="generate_derivatives")
    insert_model(connection, auth.FacialJob, parent_gallery_id=parent, photo_asset_id=photo,
                 kind="index", idempotency_key="synthetic-facial")
    setting = connection.scalar(sa.text("SELECT event_type FROM notification_setting LIMIT 1"))
    insert_model(connection, auth.NotificationEvent, id=event, event_type=setting, event_key="synthetic-event",
                 parent_gallery_id=parent, client_id=client, template_version=1, push_title="Sintética",
                 push_body="Sintética", whatsapp_body="Sintética", target_path="/library",
                 expires_at=auth.now() + timedelta(hours=1))
    insert_model(connection, auth.NotificationDelivery, event_id=event, recipient_role="client", recipient_id=client,
                 channel="whatsapp")
    insert_model(connection, auth.PushSubscription, role="client", subject_id=client,
                 endpoint_fingerprint="synthetic", encrypted_subscription="unchanged-synthetic-envelope")
    insert_model(connection, auth.AuthSession, id=session, role="admin", subject_id=admin,
                 token_hash="synthetic-session-hash", expires_at=auth.now() + timedelta(hours=1))
    insert_model(connection, auth.AuthSession, role="client", subject_id=client,
                 token_hash="synthetic-client-session", expires_at=auth.now() + timedelta(hours=1))
    insert_model(connection, auth.AdminSecurityChallenge, purpose="change_pix_otp", admin_id=admin, session_id=session,
                 subject_fingerprint="synthetic", secret_hash="synthetic-otp-hash",
                 expires_at=auth.now() + timedelta(minutes=1))
    insert_model(connection, auth.AuthChallenge, kind="client_otp", secret_hash="synthetic-hash",
                 expires_at=auth.now() + timedelta(minutes=1))
    return {"owner": owner, "admin": admin, "client": client, "parent": parent, "gallery": gallery, "photo": photo}


def seed_persistent_owner(connection, *, admin_id=None, second_membership=False):
    tenant_id = connection.scalar(sa.text("SELECT id FROM tenant ORDER BY id LIMIT 1"))
    assert tenant_id is not None
    admin_id = admin_id or uuid4()
    if connection.scalar(sa.text("SELECT id FROM admin_user WHERE id=:id"), {"id": admin_id}) is None:
        from app.totp_crypto import TotpSecretCipher

        insert_model(
            connection,
            auth.AdminUser,
            id=admin_id,
            email=f"credit-owner-{uuid4().hex[:12]}@example.test",
            password_hash="synthetic-owner-hash",
            totp_secret=None,
            totp_secret_envelope=TotpSecretCipher.from_environment().encrypt(
                "synthetic-owner-totp", admin_id=admin_id,
            ),
            email_verified=True,
        )
    if connection.scalar(sa.text(
        "SELECT id FROM tenant_admin WHERE tenant_id=:tenant_id AND admin_user_id=:admin_id"
    ), {"tenant_id": tenant_id, "admin_id": admin_id}) is None:
        insert_model(connection, auth.TenantAdmin, tenant_id=tenant_id, admin_user_id=admin_id)
    connection.execute(sa.text(
        "INSERT INTO platform_owner "
        "(singleton, admin_user_id, authorization_reference, established_at) "
        "VALUES (1, :admin_id, 'synthetic-credit-migration-test', CURRENT_TIMESTAMP)"
    ), {"admin_id": admin_id})
    other_tenant_id = None
    if second_membership:
        other_tenant_id = uuid4()
        insert_model(connection, auth.Tenant, id=other_tenant_id)
        insert_model(
            connection,
            auth.TenantAdmin,
            tenant_id=other_tenant_id,
            admin_user_id=admin_id,
        )
    return tenant_id, admin_id, other_tenant_id


def test_credit_wallet_empty_installation_upgrades_and_downgrades_without_rows(
    migration_db, secret_keyring,  # noqa: F811
):
    url, engine = migration_db
    migrate(url, "20261031_0093")
    with engine.begin() as connection:
        connection.exec_driver_sql("TRUNCATE tenant CASCADE")
        assert connection.scalar(sa.text("SELECT count(*) FROM tenant")) == 0
        assert connection.scalar(sa.text("SELECT count(*) FROM platform_owner")) == 0

    migrate(url, "head")
    with engine.connect() as connection:
        assert connection.scalar(sa.text("SELECT count(*) FROM tenant_credit_wallet")) == 0
        assert connection.scalar(sa.text("SELECT version_num FROM alembic_version")) == CURRENT_SCHEMA

    migrate(url, "20261031_0093", downgrade=True)
    with engine.connect() as connection:
        assert connection.scalar(sa.text("SELECT version_num FROM alembic_version")) == "20261031_0093"
        assert "tenant_credit_wallet" not in sa.inspect(connection).get_table_names()


def test_credit_wallet_existing_tenants_get_owner_exception_and_safe_downgrade_refusal(
    migration_db, secret_keyring,  # noqa: F811
):
    url, engine = migration_db
    migrate(url, "20261031_0093")
    with engine.begin() as connection:
        owner_tenant_id, _admin_id, finite_tenant_id = seed_persistent_owner(
            connection, second_membership=False,
        )
        finite_tenant_id = uuid4()
        insert_model(connection, auth.Tenant, id=finite_tenant_id)

    migrate(url, "head")
    with engine.connect() as connection:
        wallets = dict(connection.execute(sa.text(
            "SELECT tenant_id, mode FROM tenant_credit_wallet ORDER BY tenant_id"
        )).all())
        assert wallets == {owner_tenant_id: "unmetered", finite_tenant_id: "finite"}
        before = snapshot(connection)

    failed_downgrade = migrate(url, "20261031_0093", downgrade=True, succeeds=False)
    assert "Preserve o schema da carteira" in failed_downgrade.stderr
    with engine.connect() as connection:
        assert_preserved(connection, before)
        assert connection.scalar(sa.text("SELECT version_num FROM alembic_version")) == CURRENT_SCHEMA


def test_global_backup_operation_migration_refuses_downgrade_with_data(
    migration_db, monkeypatch, secret_keyring,  # noqa: F811
):
    """0129 não apaga operação nem auditoria em downgrade, mesmo isoladamente."""
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("ADMIN_TOTP_SECRET_ENV", "development")
    url, engine = migration_db
    migrate(url, "20261031_0093")
    with engine.begin() as connection:
        _tenant_id, admin_id, _other_tenant_id = seed_persistent_owner(connection)
    migrate(url, CURRENT_SCHEMA)

    operation_id = uuid4()
    with Session(engine) as db:
        db.add(auth.GlobalPostgreSQLBackupOperation(
            id=operation_id,
            actor_admin_id=admin_id,
            action="prepare_restore",
            idempotency_key=uuid4(),
            status="requested",
        ))
        db.commit()

    refusal = migrate(url, "20261128_0128", downgrade=True, succeeds=False)
    assert "Preserve operações e auditorias de backup global" in refusal.stderr
    with engine.begin() as connection:
        assert connection.scalar(sa.text("SELECT version_num FROM alembic_version")) == CURRENT_SCHEMA
        assert connection.scalar(sa.text(
            "SELECT id FROM global_postgresql_backup_operation WHERE id=:id"
        ), {"id": operation_id}) == operation_id
        connection.execute(sa.text(
            "DELETE FROM global_postgresql_backup_operation WHERE id=:id"
        ), {"id": operation_id})

    audit_id = uuid4()
    with Session(engine) as db:
        db.add(auth.PlatformAdminEvent(
            id=audit_id,
            actor_admin_id=admin_id,
            object_id=operation_id,
            tenant_id=None,
            action="global_backup.operation_requested",
            result="success",
            origin="web_console",
        ))
        db.commit()

    refusal = migrate(url, "20261128_0128", downgrade=True, succeeds=False)
    assert "Preserve operações e auditorias de backup global" in refusal.stderr
    with engine.connect() as connection:
        inspector = sa.inspect(connection)
        assert "global_postgresql_backup_operation" in inspector.get_table_names()
        assert "tenant_id" not in {
            column["name"] for column in inspector.get_columns("global_postgresql_backup_operation")
        }
        assert connection.scalar(sa.text(
            "SELECT id FROM platform_admin_event WHERE id=:id"
        ), {"id": audit_id}) == audit_id
        assert connection.scalar(sa.text("SELECT version_num FROM alembic_version")) == CURRENT_SCHEMA


def test_credit_wallet_ambiguous_owner_aborts_before_any_credit_ddl(migration_db, secret_keyring):  # noqa: F811
    url, engine = migration_db
    migrate(url, "20261031_0093")
    with engine.begin() as connection:
        seed_persistent_owner(connection, second_membership=True)

    failed_upgrade = migrate(url, "head", succeeds=False)
    assert "vínculo ativo do proprietário ausente ou ambíguo" in failed_upgrade.stderr
    with engine.connect() as connection:
        tables = set(sa.inspect(connection).get_table_names())
        assert not {
            "tenant_credit_wallet", "photographer_credit_package", "photo_credit_operation",
            "photographer_credit_entry", "photographer_credit_allocation_event",
            "photo_credit_operation_event",
        } & tables
        assert connection.scalar(sa.text("SELECT version_num FROM alembic_version")) == "20261031_0093"


def test_credit_ledger_and_allocation_history_reject_update_and_delete(
    migration_db, secret_keyring,  # noqa: F811
):
    url, engine = migration_db
    migrate(url, "20261031_0093")
    with engine.begin() as connection:
        _owner_tenant_id, owner_admin_id, _ = seed_persistent_owner(connection)
        finite_tenant_id = uuid4()
        insert_model(connection, auth.Tenant, id=finite_tenant_id)

    migrate(url, "head")
    grant_id, revocation_id = uuid4(), uuid4()
    operation_id, photo_id, gallery_id, folder_id = uuid4(), uuid4(), uuid4(), uuid4()
    with engine.begin() as connection:
        insert_model(
            connection, auth.ParentGallery, id=gallery_id,
            tenant_id=finite_tenant_id, name="Galeria sintética",
            payment_required=False,
        )
        insert_model(
            connection, auth.PhotoFolder, id=folder_id,
            tenant_id=finite_tenant_id, parent_gallery_id=gallery_id,
            name="Pasta sintética", purpose="content", position=0,
        )
        insert_model(
            connection, auth.PhotoAsset, id=photo_id,
            tenant_id=finite_tenant_id, parent_gallery_id=gallery_id,
            folder_id=folder_id, filename="foto.jpg",
            storage_key=f"tenants/{finite_tenant_id}/foto.jpg", available=False,
        )
        insert_model(
            connection, auth.PhotoCreditOperation, id=operation_id,
            tenant_id=finite_tenant_id, photo_asset_id=photo_id,
            photo_asset_id_snapshot=photo_id,
            storage_key_snapshot=f"tenants/{finite_tenant_id}/foto.jpg",
            payload_fingerprint="a" * 64, quantity=1, status="reserved",
        )
        insert_model(
            connection, auth.PhotographerCreditEntry, id=grant_id,
            tenant_id=finite_tenant_id, entry_type="owner_grant", delta=2,
            idempotency_key="synthetic-owner-grant",
            global_owner_admin_id=owner_admin_id, source_reference="grant",
        )
        insert_model(
            connection, auth.PhotographerCreditEntry, id=revocation_id,
            tenant_id=finite_tenant_id, entry_type="grant_revocation", delta=-1,
            idempotency_key="synthetic-owner-revocation",
            source_entry_id=grant_id, global_owner_admin_id=owner_admin_id,
            source_reference="revocation",
        )
        allocation_id = insert_model(
            connection, auth.PhotographerCreditAllocationEvent,
            tenant_id=finite_tenant_id, source_entry_id=grant_id,
            credit_entry_id=revocation_id, event_type="revoked", quantity=1,
            idempotency_key="synthetic-revoked-allocation",
        )
        operation_event_id = insert_model(
            connection, auth.PhotoCreditOperationEvent,
            tenant_id=finite_tenant_id, operation_id=operation_id,
            event_type="reserved", details={"source_entry_id": str(grant_id)},
        )

        immutable_rows = (
            ("photographer_credit_entry", grant_id),
            ("photographer_credit_allocation_event", allocation_id),
            ("photo_credit_operation_event", operation_event_id),
        )
        for table_name, row_id in immutable_rows:
            with pytest.raises(sa.exc.DBAPIError), connection.begin_nested():
                connection.execute(
                    sa.text(f"UPDATE {table_name} SET id = id WHERE id = :id"),
                    {"id": row_id},
                )
            with pytest.raises(sa.exc.DBAPIError), connection.begin_nested():
                connection.execute(
                    sa.text(f"DELETE FROM {table_name} WHERE id = :id"),
                    {"id": row_id},
                )


def test_gemma_postgres_upgrade_preserves_legacy_and_isolates_namespaces(migration_db):
    """0073/0074 preservam envelopes SFace e consultas antigas, sem downgrade destrutivo."""
    url, engine = migration_db
    with engine.begin() as connection:
        records = legacy(connection)
    migrate(url, "20261009_0072")
    embedding_id, policy_id, request_id = (uuid4() for _ in range(3))
    envelope = {"payload_ciphertext": b"synthetic-sface-envelope", "payload_nonce": b"x" * 12,
                "key_id": "synthetic-key"}
    embedding_scope = {"tenant_id": records["owner"], "parent_gallery_id": records["parent"],
                       "photo_asset_id": records["photo"], "face_ordinal": 0,
                       "quality_version": "synthetic-quality-v1", "preview_fingerprint": "f" * 64}
    with engine.begin() as connection:
        insert_model(connection, auth.PhotoFaceEmbedding, id=embedding_id,
                     model_id="opencv-yunet-sface", embedding_dimension=128,
                     model_version="synthetic-sface-v1", **embedding_scope, **envelope)
        insert_model(connection, auth.GalleryFacialPolicy, id=policy_id,
                     tenant_id=records["owner"], parent_gallery_id=records["parent"],
                     model_version="synthetic-sface-v1", quality_version="synthetic-quality-v1")
        insert_model(connection, auth.FacialSearchRequest, id=request_id,
                     tenant_id=records["owner"], parent_gallery_id=records["parent"],
                     client_id=records["client"], policy_id=policy_id,
                     consent_version="synthetic-consent-v1", legal_notice_version="synthetic-notice-v1",
                     subject_declaration="adult", model_version="synthetic-sface-v1",
                     quality_version="synthetic-quality-v1", index_generation=0,
                     expires_at=auth.now() + timedelta(hours=1))
        before = snapshot(connection)
    migrate(url, "20261011_0074")
    with engine.begin() as connection:
        assert_preserved(connection, before)
        assert connection.scalar(sa.text("SELECT version_num FROM alembic_version")) == "20261011_0074"
        assert connection.scalar(sa.text("SELECT search_engine FROM facial_search_request WHERE id=:id"),
                                 {"id": request_id}) == "opencv-yunet-sface"
        indexes = {item["name"] for item in sa.inspect(connection).get_indexes("photo_face_embedding")}
        assert "ix_face_embedding_gallery_engine" in indexes
        connection.execute(sa.text(
            "INSERT INTO facial_embedding_experiment_setting (singleton, updated_at) VALUES (1, :now)"
        ), {"now": auth.now()})
        setting = connection.execute(sa.text(
            "SELECT enabled, mode, model_revision FROM facial_embedding_experiment_setting"
        )).one()
        assert tuple(setting) == (False, "shadow", "914f7f89142e33e77833254d9c9b90c3cef7303b")
        insert_model(connection, auth.PhotoFaceEmbedding,
                     model_id="google-embeddinggemma-2", embedding_dimension=768,
                     model_version="synthetic-gemma-v1", **embedding_scope,
                     payload_ciphertext=b"synthetic-gemma-envelope", payload_nonce=b"y" * 12,
                     key_id="synthetic-key")
        for kind in ("index_gemma", "search_gemma"):
            insert_model(connection, auth.FacialJob, tenant_id=records["owner"],
                         parent_gallery_id=records["parent"], kind=kind,
                         idempotency_key=f"synthetic-{kind}")
        namespaces = connection.execute(sa.text(
            "SELECT model_id, embedding_dimension, payload_ciphertext FROM photo_face_embedding ORDER BY model_id"
        )).all()
        assert [tuple(row) for row in namespaces] == [
            ("google-embeddinggemma-2", 768, b"synthetic-gemma-envelope"),
            ("opencv-yunet-sface", 128, b"synthetic-sface-envelope"),
        ]
        with pytest.raises(sa.exc.IntegrityError), connection.begin_nested():
            connection.execute(sa.text(
                "UPDATE facial_search_request SET search_engine='unknown-engine' WHERE id=:id"
            ), {"id": request_id})
        connection.execute(sa.text(
            "UPDATE facial_search_request SET search_engine='google-embeddinggemma-2' WHERE id=:id"
        ), {"id": request_id})
        after_upgrade = snapshot(connection)
    migrate(url, "20261009_0072", downgrade=True, succeeds=False)
    with engine.connect() as connection:
        assert_preserved(connection, after_upgrade)
        assert connection.scalar(sa.text("SELECT version_num FROM alembic_version")) == "20261011_0074"


def test_upgrade_vazio_catalogo_e_defaults_preservados(migration_db):
    url, engine = migration_db
    with engine.connect() as connection:
        before = snapshot(connection)
    migrate(url, TRANSITION)
    with engine.connect() as connection:
        assert_preserved(connection, before)
        assert_catalog(connection, before[0])
        assert connection.scalar(sa.text("SELECT version_num FROM alembic_version")) == TRANSITION
        assert connection.scalar(sa.text("SELECT count(*) FROM tenant")) == 1


def test_upgrade_preserva_todas_colunas_legadas_e_owner_duravel(migration_db):
    url, engine = migration_db
    with engine.begin() as connection:
        records = legacy(connection)
        before = snapshot(connection)
    migrate(url, TRANSITION)
    with engine.connect() as connection:
        assert_preserved(connection, before)
        assert_catalog(connection, before[0])
        for name in set(before[0].tables) - SHARED_TABLES - {"alembic_version"}:
            assert connection.scalar(sa.text(f'SELECT count(*) FROM "{name}" WHERE tenant_id IS NULL')) == 0, name
            assert connection.scalar(sa.text(f'SELECT count(*) FROM "{name}" WHERE tenant_id != :owner'),
                                     {"owner": records["owner"]}) == 0, name
        assert connection.scalar(sa.text("SELECT client_subject_id FROM auth_session WHERE role='client'")) == records["client"]


@pytest.mark.parametrize("kind", ["orphan", "ambiguous_gallery", "two_tenants", "duplicate_phone", "missing_recipient", "missing_actor"])
def test_legado_inconsistente_abortado_sem_ddl_parcial(migration_db, kind):
    url, engine = migration_db
    with engine.begin() as connection:
        records = legacy(connection)
        connection.execute(sa.text("SET LOCAL session_replication_role=replica"))
        if kind == "orphan":
            connection.execute(sa.text("UPDATE photo_folder SET parent_gallery_id=:missing"), {"missing": uuid4()})
        elif kind == "ambiguous_gallery":
            another_client = uuid4()
            insert_model(connection, auth.Client, id=another_client, full_name="Sintética ambígua",
                         phone_e164="+5511999990050")
            insert_model(connection, auth.DerivedGallery, id=records["parent"], tenant_id=records["owner"],
                         parent_gallery_id=records["parent"], client_id=another_client, name="Ambígua")
        elif kind == "two_tenants":
            insert_model(connection, auth.Tenant)
        elif kind == "duplicate_phone":
            other = uuid4()
            insert_model(connection, auth.Client, id=other, full_name="Sintética B", phone_e164="+5511999990002")
            # O índice antigo protege só verificados; ambos não verificados reproduzem a ambiguidade.
            connection.execute(sa.text("UPDATE client_phone SET verified_at=NULL"))
            insert_model(connection, auth.ClientPhone, client_id=other, phone_e164="+5511999990001")
        elif kind == "missing_recipient":
            connection.execute(sa.text("UPDATE notification_delivery SET recipient_id=:missing"), {"missing": uuid4()})
        else:
            insert_model(connection, auth.GalleryLifecycleOperation, operation_type="delete_parent_gallery",
                         target_parent_gallery_id=records["parent"], actor_admin_id=uuid4(), idempotency_key="synthetic-missing-actor")
        before = snapshot(connection)
    failure = migrate(url, TRANSITION, succeeds=False)
    assert "Legado incompatível" in failure.stderr
    with engine.connect() as connection:
        assert_preserved(connection, before)
        assert connection.scalar(sa.text("SELECT version_num FROM alembic_version")) == FOUNDATION
        assert "tenant_id" not in {c["name"] for c in sa.inspect(connection).get_columns("client")}


def revision_module():
    path = BACKEND / "migrations/versions/20260930_0070_photographer_isolation_schema.py"
    spec = importlib.util.spec_from_file_location("schema0070_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def global_backup_run_revision_module():
    path = BACKEND / "migrations/versions/20261127_0127_global_postgresql_backup_runs.py"
    spec = importlib.util.spec_from_file_location("global_backup_run_0127_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def global_backup_retention_revision_module():
    path = BACKEND / "migrations/versions/20261128_0128_global_postgresql_backup_retention_state.py"
    spec = importlib.util.spec_from_file_location("global_backup_retention_0128_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_global_backup_run_downgrade_locks_before_refusing_existing_history(monkeypatch):
    module = global_backup_run_revision_module()
    connection = Mock()
    connection.dialect.name = "postgresql"
    events = []
    connection.exec_driver_sql.side_effect = lambda sql: events.append(("lock", sql))
    connection.scalar.side_effect = lambda sql: (events.append(("history", str(sql))) or True)
    drop_index = Mock()
    drop_table = Mock()
    monkeypatch.setattr(module.op, "get_bind", lambda: connection)
    monkeypatch.setattr(module.op, "drop_index", drop_index)
    monkeypatch.setattr(module.op, "drop_table", drop_table)

    with pytest.raises(RuntimeError, match="Preserve histórico do backup global"):
        module.downgrade()

    assert events == [
        ("lock", "LOCK TABLE global_postgresql_backup_run IN ACCESS EXCLUSIVE MODE NOWAIT"),
        ("history", "SELECT EXISTS (SELECT 1 FROM global_postgresql_backup_run)"),
    ]
    drop_index.assert_not_called()
    drop_table.assert_not_called()


def test_global_backup_run_downgrade_lock_failure_aborts_before_history_check(monkeypatch):
    module = global_backup_run_revision_module()
    connection = Mock()
    connection.dialect.name = "postgresql"
    connection.exec_driver_sql.side_effect = RuntimeError("lock unavailable")
    drop_index = Mock()
    drop_table = Mock()
    monkeypatch.setattr(module.op, "get_bind", lambda: connection)
    monkeypatch.setattr(module.op, "drop_index", drop_index)
    monkeypatch.setattr(module.op, "drop_table", drop_table)

    with pytest.raises(RuntimeError, match="lock unavailable"):
        module.downgrade()

    connection.scalar.assert_not_called()
    drop_index.assert_not_called()
    drop_table.assert_not_called()


def test_global_backup_retention_downgrade_locks_before_refusing_retention_history(monkeypatch):
    module = global_backup_retention_revision_module()
    connection = Mock()
    connection.dialect.name = "postgresql"
    events = []
    connection.exec_driver_sql.side_effect = lambda sql: events.append(("lock", sql))
    connection.scalar.side_effect = lambda sql: (events.append(("history", str(sql))) or True)
    drop_constraint = Mock()
    drop_column = Mock()
    monkeypatch.setattr(module.op, "get_bind", lambda: connection)
    monkeypatch.setattr(module.op, "drop_constraint", drop_constraint)
    monkeypatch.setattr(module.op, "drop_column", drop_column)

    with pytest.raises(RuntimeError, match="Preserve estados de retenção do backup global"):
        module.downgrade()

    assert events[0] == (
        "lock",
        "LOCK TABLE global_postgresql_backup_run IN ACCESS EXCLUSIVE MODE NOWAIT",
    )
    assert events[1][0] == "history"
    assert "retention_status != 'unknown'" in events[1][1]
    drop_constraint.assert_not_called()
    drop_column.assert_not_called()


def test_global_backup_retention_downgrade_lock_failure_aborts_before_history_check(monkeypatch):
    module = global_backup_retention_revision_module()
    connection = Mock()
    connection.dialect.name = "postgresql"
    connection.exec_driver_sql.side_effect = RuntimeError("lock unavailable")
    drop_constraint = Mock()
    drop_column = Mock()
    monkeypatch.setattr(module.op, "get_bind", lambda: connection)
    monkeypatch.setattr(module.op, "drop_constraint", drop_constraint)
    monkeypatch.setattr(module.op, "drop_column", drop_column)

    with pytest.raises(RuntimeError, match="lock unavailable"):
        module.downgrade()

    connection.scalar.assert_not_called()
    drop_constraint.assert_not_called()
    drop_column.assert_not_called()


def test_falha_apos_backfill_reverte_colunas_e_dados(migration_db, monkeypatch):
    _, engine = migration_db
    with engine.begin() as connection:
        legacy(connection)
        before = snapshot(connection)
    module = revision_module()

    def fail_after_backfill(bind):
        assert bind.scalar(sa.text("SELECT count(*) FROM client WHERE tenant_id IS NOT NULL")) == 1
        bind.execute(sa.text("ALTER TABLE client ADD CONSTRAINT synthetic_rollback_probe CHECK (false)"))

    monkeypatch.setattr(module, "_apply_schema", fail_after_backfill)
    with (
        pytest.raises(sa.exc.IntegrityError),
        engine.begin() as connection,
        Operations.context(MigrationContext.configure(connection)),
    ):
        module.upgrade()
    with engine.connect() as connection:
        assert_preserved(connection, before)
        assert "tenant_id" not in {c["name"] for c in sa.inspect(connection).get_columns("client")}
        assert connection.scalar(sa.text("SELECT version_num FROM alembic_version")) == FOUNDATION


def test_sessao_sem_sujeito_revogada_sem_apagar_hash(migration_db):
    url, engine = migration_db
    identifier, subject = uuid4(), uuid4()
    with engine.begin() as connection:
        insert_model(connection, auth.AuthSession, id=identifier, role="client", subject_id=subject,
                     token_hash="synthetic-unresolved-hash", expires_at=auth.now() + timedelta(hours=1))
    migrate(url, TRANSITION)
    with engine.connect() as connection:
        row = connection.execute(sa.text("SELECT id, subject_id, token_hash, revoked_at, tenant_id FROM auth_session")).one()
        assert row.id == identifier and row.subject_id == subject and row.token_hash == "synthetic-unresolved-hash"
        assert row.revoked_at is not None and row.tenant_id is None


def test_downgrade_recusado_preserva_propriedade(migration_db):
    url, engine = migration_db
    migrate(url, TRANSITION)
    with engine.connect() as connection:
        before = snapshot(connection)
    failure = migrate(url, FOUNDATION, downgrade=True, succeeds=False)
    assert "Preserve o schema" in failure.stderr
    with engine.connect() as connection:
        assert_preserved(connection, before)
        assert connection.scalar(sa.text("SELECT version_num FROM alembic_version")) == TRANSITION


def test_dialeto_nao_operacional_recusado_antes_de_alterar(tmp_path):
    url = f"sqlite:///{(tmp_path / 'legacy.sqlite').as_posix()}"
    engine = sa.create_engine(url)
    with engine.begin() as connection:
        with (
            Operations.context(MigrationContext.configure(connection)),
            pytest.raises(RuntimeError, match="requer PostgreSQL"),
        ):
            revision_module().upgrade()
        assert sa.inspect(connection).get_table_names() == []
    engine.dispose()


def test_inventario_multitenant_agrega_contagens_sem_identificar_fotografos(
    migration_db, monkeypatch, tmp_path, secret_keyring,  # noqa: F811
):
    from app import homolog_cleanup
    from app.tenancy import TenantContextError

    url, engine = migration_db
    # O inventário exige o schema operacional completo usado em homologação.
    monkeypatch.setenv("APP_ENV", "homolog")
    monkeypatch.setenv("ADMIN_TOTP_SECRET_ENV", "homolog")
    migrate(url, "20261031_0093")
    with engine.begin() as connection:
        seed_persistent_owner(connection)
    migrate(url, CURRENT_SCHEMA)
    roots = {name: tmp_path / name for name in homolog_cleanup.EXPECTED_MEDIA_ROOTS}
    for root in roots.values():
        root.mkdir()
    with Session(engine) as db:
        new_tenant = auth.Tenant()
        db.add(new_tenant)
        db.flush()
        db.add(auth.TenantCreditWallet(tenant_id=new_tenant.id, mode="finite"))
        db.commit()
        monkeypatch.setenv("APP_ENV", "homolog")
        monkeypatch.setattr(homolog_cleanup, "media_roots", lambda: roots)
        result = homolog_cleanup.inventory(db)
        assert result["photographer_count"] == 2
        assert result["destructive_cleanup"] == {
            "status": "unavailable_multiple_photographers"
        }
        assert all(type(value) is int for value in result["database"].values())
        assert all(type(value) is int for value in result["preserved"].values())
        rendered = str(result)
        assert str(FIXTURE_TENANT_ID) not in rendered
        assert "Tenant" not in rendered
        roots = Mock(side_effect=AssertionError("Mídia não pode ser acessada"))
        monkeypatch.setattr(homolog_cleanup, "media_roots", roots)
        with pytest.raises(TenantContextError):
            homolog_cleanup.execute(db, homolog_cleanup.CONFIRMATION)
        roots.assert_not_called()
        db.rollback()
        assert db.scalar(sa.select(sa.func.count()).select_from(auth.Tenant)) == 2


def test_limpeza_legado_completo_preserva_administracao(
    migration_db, monkeypatch, tmp_path, secret_keyring,  # noqa: F811
):
    from app import homolog_cleanup
    from app.provision_installation_operator import provision_operator
    from app.system_monitor.models import (
        MonitorActivity,
        MonitorBucket,
        MonitorGrant,
        PlatformOwner,
    )

    url, engine = migration_db
    with engine.begin() as connection:
        records = legacy(connection)
    # A rotina atual exige o catálogo completo, incluindo o monitor 0072.
    monkeypatch.setenv("APP_ENV", "homolog")
    monkeypatch.setenv("ADMIN_TOTP_SECRET_ENV", "homolog")
    migrate(url, "20261031_0093")
    with engine.begin() as connection:
        seed_persistent_owner(connection, admin_id=records["admin"])
    migrate(url, CURRENT_SCHEMA)
    roots = {name: tmp_path / name for name in homolog_cleanup.EXPECTED_MEDIA_ROOTS}
    for root in roots.values():
        root.mkdir()
        (root / "synthetic.jpg").write_bytes(b"synthetic-test-only")
    monkeypatch.setattr(homolog_cleanup, "EXPECTED_MEDIA_ROOTS", roots)
    monkeypatch.setattr(homolog_cleanup, "media_roots", lambda: roots)
    with Session(engine) as db:
        provision_operator(db, admin_id=records["admin"], action="grant",
                           authorization_reference="synthetic-cleanup-proof", apply=True)
        provider_payment = auth.ProviderPayment(
            tenant_id=records["owner"], client_id=records["client"],
            checkout_key="synthetic-cleanup-payment", cart_revision="c" * 64,
            total_cents=12345, handle_snapshot="synthetic_handle",
            configuration_version=2, verification_profile="synthetic-only",
            state="awaiting_payment",
        )
        db.add(provider_payment)
        db.flush()
        db.add_all([
            auth.ProviderPaymentAttempt(tenant_id=records["owner"], client_id=records["client"],
                                        payment_id=provider_payment.id, state="accepted"),
            auth.ProviderPaymentReceipt(tenant_id=records["owner"], client_id=records["client"],
                                        payment_id=provider_payment.id, digest="d" * 64,
                                        transaction_nsu="synthetic-cleanup-nsu", slug="synthetic-slug",
                                        verification_profile="synthetic-only"),
            auth.ProviderPaymentCorrection(tenant_id=records["owner"], client_id=records["client"],
                                          payment_id=provider_payment.id, actor_admin_id=records["admin"],
                                          idempotency_key="synthetic-cleanup-correction",
                                          reason="Teste sintético de limpeza", previous_revision=1,
                                          previous_transaction_nsu="synthetic-cleanup-nsu"),
        ])
        provider_payment_id = provider_payment.id
        admin_session = db.scalar(sa.select(auth.AuthSession).where(auth.AuthSession.role == "admin"))
        minute = auth.now().replace(second=0, microsecond=0)
        db.add_all([
            MonitorGrant(admin_user_id=records["admin"], permission="metrics", active=True,
                         authorization_reference="synthetic"),
            MonitorBucket(minute=minute, operation="http.read", latency_bin=100, count=1),
            MonitorActivity(session_id=admin_session.id, last_activity=minute),
        ])
        backup_receipt = auth.GlobalPostgreSQLBackupRun(
            scheduled_day=auth.now().date(),
            status="unknown",
            started_at=auth.now(),
            error_code="synthetic_cleanup_receipt",
        )
        db.add(backup_receipt)
        db.flush()
        backup_receipt_id = backup_receipt.id
        auth.audit(db, "system_monitor.grants_granted", str(records["admin"]), tenant_id=records["owner"])
        db.commit()
        before = homolog_cleanup.inventory(db)
        result = homolog_cleanup.execute(db, homolog_cleanup.CONFIRMATION)
        assert result["preserved"] == before["preserved"]
        assert all(value == 0 for value in result["database"].values())
        assert all(value["files"] == 0 for value in result["media"].values())
        db.expire_all()
        preserved_backup_receipt = db.get(auth.GlobalPostgreSQLBackupRun, backup_receipt_id)
        assert preserved_backup_receipt is not None
        assert preserved_backup_receipt.status == "unknown"
        assert preserved_backup_receipt.error_code == "synthetic_cleanup_receipt"
        assert preserved_backup_receipt.verified is False
        assert db.get(auth.InstallationOperator, records["admin"]).active
        assert db.get(PlatformOwner, 1).admin_user_id == records["admin"]
        assert db.get(auth.ProviderPayment, provider_payment_id) is None
        assert db.get(MonitorGrant, (records["admin"], "metrics")).active
        assert db.get(MonitorBucket, (minute, "http.read", 100)).count == 1
        assert db.get(MonitorActivity, admin_session.id) is not None
        assert db.scalar(sa.select(auth.AuditEvent.id).where(
            auth.AuditEvent.event == "system_monitor.grants_granted"))
        assert db.scalar(sa.select(auth.AuditEvent.id).where(
            auth.AuditEvent.event == "installation_operator.grant"))
