"""Expansão real de 0135 sem reescrita de buscas, filas ou índices."""

import sqlalchemy as sa
from alembic.config import Config
from alembic.script import ScriptDirectory

from app import auth
from app.schema_revision_check import revisions_match
from tests.test_tenant_photographer_migration import (  # noqa: F401
    BACKEND,
    CURRENT_SCHEMA,
    assert_preserved,
    baseline_template,
    migrate,
    migration_db,
    secret_keyring,
    seed_persistent_owner,
    snapshot,
)


def test_expand_preserves_legacy_and_defaults(migration_db, secret_keyring):  # noqa: F811
    url, engine = migration_db
    migrate(url, "20261031_0093")
    with engine.begin() as connection:
        seed_persistent_owner(connection)
    migrate(url, "20261207_0135")
    with engine.begin() as connection:
        before = snapshot(connection)
    migrate(url, "20261209_0136")
    with engine.begin() as connection:
        assert_preserved(connection, before)
        rows = connection.execute(sa.text(
            "SELECT facial_library_enabled, facial_camera_enabled FROM tenant"
        )).all()
        assert rows and all(tuple(row) == (True, True) for row in rows)
        connection.execute(sa.text("INSERT INTO tenant (id, status, lifecycle, created_at) "
                                   "VALUES (gen_random_uuid(), 'active', 'open', now())"))
        assert all(tuple(row) == (True, True) for row in connection.execute(sa.text(
            "SELECT facial_library_enabled, facial_camera_enabled FROM tenant"
        )))
        config = Config(str(BACKEND / "alembic.ini"))
        config.set_main_option("script_location", str(BACKEND / "migrations"))
        script = ScriptDirectory.from_config(config)
        assert not revisions_match(connection, script)[0]
    migrate(url, CURRENT_SCHEMA)
    with engine.connect() as connection:
        assert revisions_match(connection, script)[0]
    with auth.Session(engine) as db:
        tenant = auth.Tenant()
        db.add(tenant)
        db.flush()
        assert tenant.facial_library_enabled is True and tenant.facial_camera_enabled is True
