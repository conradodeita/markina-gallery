"""Expansão aditiva do 0137, preservação de dados e auditoria global."""

from uuid import uuid4

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.test_photographer_onboarding_migration import _config, _demo_helpers
from tests.test_tenant_credit_purchase_postgres import postgres_schema as _postgres_schema

postgres_schema = _postgres_schema


def test_signup_migration_starts_closed_and_preserves_prior_tenant_and_audit(postgres_schema, monkeypatch):
    config, scoped_url = _config(monkeypatch, postgres_schema)
    previous, revision = "20261211_0137", "20261213_0138"
    command.upgrade(config, "20261026_0090")
    _demo_helpers().create_synthetic_owner(scoped_url)
    command.upgrade(config, previous)
    owner_id = uuid4()
    with postgres_schema.begin() as db:
        initial_tenants = db.execute(text("SELECT id, status FROM tenant ORDER BY id")).all()
        db.execute(text(
            "INSERT INTO admin_user(id,email,password_hash,email_verified) "
            "VALUES (:id,'signup-owner-migration@example.test','synthetic',true)"
        ), {"id": owner_id})
        db.execute(text(
            "INSERT INTO platform_admin_event(id,actor_admin_id,action,result,origin,created_at) "
            "VALUES (:id,:owner,'console.access_denied','denied','web_console',CURRENT_TIMESTAMP)"
        ), {"id": uuid4(), "owner": owner_id})

    command.upgrade(config, revision)
    with postgres_schema.connect() as db:
        assert db.execute(text("SELECT id, enabled FROM platform_tenant_signup_setting")).all() == [(1, False)]
        assert db.execute(text("SELECT id, status FROM tenant ORDER BY id")).all() == initial_tenants
        assert db.scalar(text("SELECT action FROM platform_admin_event")) == "console.access_denied"
        assert db.scalar(text("SELECT email_verified FROM admin_user WHERE id = :id"), {"id": owner_id})
        with pytest.raises(IntegrityError), db.begin_nested():
            db.execute(text("INSERT INTO platform_tenant_signup_setting (id) VALUES (2)"))

    command.downgrade(config, previous)
    command.upgrade(config, revision)
    with postgres_schema.begin() as db:
        db.execute(text(
            "INSERT INTO platform_admin_event "
            "(id,actor_admin_id,action,result,origin,previous_status,next_status,created_at) VALUES "
            "(:id,:owner,'tenant_signup.updated','success','web_console','closed','open',CURRENT_TIMESTAMP)"
        ), {"id": uuid4(), "owner": owner_id})
        db.execute(text("UPDATE platform_tenant_signup_setting SET enabled = true WHERE id = 1"))
    with pytest.raises(RuntimeError, match="auditoria de cadastro deve ser preservada"):
        command.downgrade(config, previous)
    with postgres_schema.connect() as db:
        assert db.scalar(text("SELECT enabled FROM platform_tenant_signup_setting WHERE id = 1"))
        assert db.scalar(text("SELECT count(*) FROM platform_admin_event")) == 2
