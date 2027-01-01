"""Evidence for the bounded migration and owner binding in disposable PostgreSQL."""

from pathlib import Path
from shutil import copy2
from uuid import uuid4

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import event, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app import tenant_signup_0138_release as release
from app.auth import AuditEvent, PlatformTenantSignupSetting, Tenant
from app.tenant_hosts import public_gallery_url_for_tenant, purchase_url_for_tenant, tenant_for_host
from tests.test_photographer_onboarding_migration import _config, _demo_helpers
from tests.test_tenant_credit_purchase_postgres import postgres_schema as _postgres_schema

postgres_schema = _postgres_schema
RECEIPT = "a" * 64


@pytest.fixture
def release_0138_graph(tmp_path):
    """Recria o layout da imagem histórica sem alterar o grafo corrente."""
    backend = Path(__file__).resolve().parents[1]
    with pytest.raises(release.ReleaseRefused, match="migration_graph_changed"):
        release.migration_config(backend)
    frozen = tmp_path / "backend"
    versions = frozen / "migrations" / "versions"
    versions.mkdir(parents=True)
    copy2(backend / "alembic.ini", frozen / "alembic.ini")
    copy2(backend / "migrations" / "env.py", versions.parent / "env.py")
    graph = ScriptDirectory(str(backend / "migrations"))
    for migration in graph.iterate_revisions(release.FINAL, "base"):
        source = Path(migration.path)
        copy2(source, versions / source.name)
    return release.migration_config(frozen)


@pytest.fixture
def baseline(postgres_schema, monkeypatch, release_0138_graph):
    config, url = _config(monkeypatch, postgres_schema)
    command.upgrade(config, "20261026_0090")
    _demo_helpers().create_synthetic_owner(url)
    command.upgrade(config, release.START)
    monkeypatch.setenv("PUBLIC_APP_ORIGIN", f"https://{release.HOST}")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("PHOTOGRAPHER_SIGNUP_PRODUCTION_ENABLED", "false")
    monkeypatch.setenv("PHOTOGRAPHER_EMAIL_RECOVERY_PRODUCTION_ENABLED", "false")
    return postgres_schema, release_0138_graph


@pytest.fixture
def expanded(baseline):
    engine, config = baseline
    with engine.begin() as db:
        release.apply_migration(config, db)
    return engine


def test_migration_refuses_contended_revision_and_expands_without_changing_owner(baseline):
    engine, config = baseline
    with engine.begin() as writer:
        owner_before = writer.scalar(text("SELECT admin_user_id FROM platform_owner"))
        writer.execute(text("LOCK TABLE alembic_version IN ACCESS EXCLUSIVE MODE"))
        with pytest.raises(OperationalError) as blocked, engine.begin() as db:
            release.apply_migration(config, db)
        assert blocked.value.orig.sqlstate == "55P03"
        assert release.revision_at(writer) == (release.START,)

    with engine.begin() as db:
        release.apply_migration(config, db)
    with engine.connect() as db:
        assert release.revision_at(db) == (release.FINAL,)
        assert db.scalar(text("SELECT admin_user_id FROM platform_owner")) == owner_before
        assert db.execute(text("SELECT id, enabled FROM platform_tenant_signup_setting")).all() == [(1, False)]


def test_owner_binding_keeps_urls_and_replays_only_the_same_approval(expanded):
    with Session(expanded) as db:
        original = release.owner_inventory(db)
        tenant = tenant_for_host(db, release.HOST)
        order, gallery = uuid4(), uuid4()
        urls = (purchase_url_for_tenant(db, tenant, order), public_gallery_url_for_tenant(db, tenant, gallery))
    with Session(expanded) as db, db.begin():
        assert release.bind_owner_host(db, original, RECEIPT)["state"] == "bound"
    with Session(expanded) as db, db.begin():
        assert release.bind_owner_host(db, original, RECEIPT)["state"] == "bound"
        assert len(db.scalars(select(AuditEvent).where(AuditEvent.event == release.BIND_EVENT)).all()) == 1
    with Session(expanded) as db, pytest.raises(release.ReleaseRefused, match="binding_receipt_missing"), db.begin():
        release.bind_owner_host(db, original, "b" * 64)

    with Session(expanded) as db, db.begin():
        db.add(Tenant(canonical_host="isolated.pickyourpic.com.br", canonical_host_status="ready"))
        db.flush()
        owner = tenant_for_host(db, release.HOST)
        assert str(owner.id) == original["tenant"]
        assert owner.id != tenant_for_host(db, "isolated.pickyourpic.com.br").id
        assert (purchase_url_for_tenant(db, owner, order), public_gallery_url_for_tenant(db, owner, gallery)) == urls


def test_owner_binding_rolls_back_on_audit_failure_and_refuses_drift(expanded, monkeypatch):
    with Session(expanded) as db:
        original = release.owner_inventory(db)
    with Session(expanded) as db, pytest.raises(release.ReleaseRefused, match="binding_inventory_changed"), db.begin():
        release.bind_owner_host(db, {**original, "tenant": str(uuid4())}, RECEIPT)

    def refuse_audit(*_args):
        raise ValueError("synthetic audit insert failure")

    event.listen(AuditEvent, "before_insert", refuse_audit)
    try:
        with Session(expanded) as db, pytest.raises(ValueError, match="synthetic"), db.begin():
            release.bind_owner_host(db, original, RECEIPT)
    finally:
        event.remove(AuditEvent, "before_insert", refuse_audit)

    with Session(expanded) as db:
        assert release.owner_inventory(db) == original
        assert db.scalar(select(AuditEvent).where(AuditEvent.event == release.BIND_EVENT)) is None
    with monkeypatch.context() as config, Session(expanded) as db:
        config.setenv("PUBLIC_APP_ORIGIN", "https://wrong.pickyourpic.com.br")
        with pytest.raises(release.ReleaseRefused, match="legacy_origin_changed"):
            release.owner_inventory(db)
    with Session(expanded) as db, db.begin():
        db.get(PlatformTenantSignupSetting, 1).enabled = True
    with Session(expanded) as db, pytest.raises(release.ReleaseRefused, match="signup_not_closed"), db.begin():
        release.bind_owner_host(db, original, RECEIPT)
