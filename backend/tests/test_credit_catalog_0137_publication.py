"""PostgreSQL proof for the bounded 0137 release step."""

import sys
from pathlib import Path
from shutil import copy2

import pytest
from sqlalchemy.exc import OperationalError

from tests.migration_test_support import copy_migration_graph
from tests.test_tenant_credit_purchase_postgres import postgres_schema as _postgres_schema

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import credit_catalog_0137_migration as migration

postgres_schema = _postgres_schema


@pytest.fixture
def config_0137(tmp_path):
    """Use the pinned release graph without weakening the deployed runner's head check."""
    source = ROOT / "backend"
    destination = tmp_path / "backend"
    copy_migration_graph(source / "migrations", destination / "migrations", migration.FINAL)
    copy2(source / "alembic.ini", destination / "alembic.ini")
    return migration.verified_config(destination)


def test_0137_runner_refuses_the_newer_checkout():
    with pytest.raises(migration.MigrationRefused, match="credit_catalog_0137_graph_changed"):
        migration.verified_config(ROOT / "backend")


@pytest.fixture
def catalog_0136(postgres_schema):
    with postgres_schema.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE alembic_version (version_num varchar(32) PRIMARY KEY)")
        connection.exec_driver_sql("INSERT INTO alembic_version VALUES ('20261209_0136')")
        connection.exec_driver_sql(
            "CREATE TABLE photographer_credit_package (id integer PRIMARY KEY, name varchar(120), price_cents integer)"
        )
        connection.exec_driver_sql("INSERT INTO photographer_credit_package VALUES (1, 'Legado', 2990)")
    return postgres_schema


def test_legacy_catalog_queries_remain_compatible_after_expansion(catalog_0136, config_0137):
    with catalog_0136.begin() as connection:
        migration.apply(config_0137, connection)

    with catalog_0136.begin() as connection:
        connection.exec_driver_sql(
            "UPDATE photographer_credit_package SET benefits = '[{\"label\":\"Galeria\"}]' WHERE id = 1"
        )
        connection.exec_driver_sql("UPDATE photographer_credit_package SET price_cents = 3990 WHERE id = 1")
        connection.exec_driver_sql(
            "INSERT INTO photographer_credit_package (id, name, price_cents) VALUES (2, 'Novo', 4900)"
        )
        rows = connection.exec_driver_sql(
            "SELECT id, price_cents, benefits FROM photographer_credit_package ORDER BY id"
        ).all()
        assert rows == [(1, 3990, [{"label": "Galeria"}]), (2, 4900, None)]

    with pytest.raises(migration.MigrationRefused, match="initial_schema_invalid"), catalog_0136.begin() as connection:
        migration.apply(config_0137, connection)


def test_contention_preserves_catalog_and_revision(catalog_0136, config_0137):
    with catalog_0136.begin() as writer:
        writer.exec_driver_sql("UPDATE photographer_credit_package SET price_cents = 3990 WHERE id = 1")
        with pytest.raises(OperationalError) as refusal, catalog_0136.begin() as connection:
            migration.apply(config_0137, connection)
        assert refusal.value.orig.sqlstate == "55P03"
        assert writer.exec_driver_sql("SELECT price_cents FROM photographer_credit_package").scalar_one() == 3990

    with catalog_0136.connect() as connection:
        assert migration.revision_at(connection) == (migration.START,)
        assert migration.new_columns(connection) == {}


def test_failure_after_first_column_rolls_back_expansion(catalog_0136, config_0137, monkeypatch):
    def fail_after_first_column(config, revision):
        assert revision == migration.FINAL
        connection = config.attributes["connection"]
        connection.exec_driver_sql("ALTER TABLE photographer_credit_package ADD COLUMN benefits json")
        connection.exec_driver_sql("SELECT 1 / 0")

    from sqlalchemy.exc import DataError

    monkeypatch.setattr(migration.command, "upgrade", fail_after_first_column)
    with pytest.raises(DataError), catalog_0136.begin() as connection:
        migration.apply(config_0137, connection)

    assert "connection" not in config_0137.attributes
    with catalog_0136.connect() as connection:
        assert migration.revision_at(connection) == (migration.START,)
        assert migration.new_columns(connection) == {}
