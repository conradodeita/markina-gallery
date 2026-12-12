"""Exercise the approved expansion against an isolated PostgreSQL schema."""

import os
import shutil
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from app import login_photo_release_migration as release
from app.global_postgresql_backup_release_migration import ReleaseMigrationError


@pytest.fixture
def historical_graph(tmp_path, monkeypatch):
    # O executor 0135 deve continuar fechado à head atual. Ensaiar seu próprio
    # pacote histórico sem afrouxar o contrato nem alterar migrations anteriores.
    config = release._config()
    source = Path(config.get_main_option("script_location"))
    target = tmp_path / "historical-migrations"
    shutil.copytree(
        source, target,
        ignore=shutil.ignore_patterns("20261209_0136_*", "20261211_0137_*", "__pycache__"),
    )
    config.set_main_option("script_location", str(target))
    monkeypatch.setattr(release, "_config", lambda: config)


def test_current_head_is_refused_by_historical_executor():
    with pytest.raises(ReleaseMigrationError, match="login_photo_head_mismatch"):
        release.verified_config()


def test_bundled_migration_graph_and_hash(historical_graph):
    assert release.verified_config()


@pytest.fixture
def synthetic_database(historical_graph):
    raw = os.getenv("PHOTOGRAPHER_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("PHOTOGRAPHER_TEST_DATABASE_URL não configurada")
    url = make_url(raw)
    assert (url.host, url.port, url.database) == ("127.0.0.1", 15470, "pyp_photographer_test")
    engine = create_engine(url)
    schema = "login_photo_" + uuid4().hex
    with engine.begin() as connection:
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        connection.exec_driver_sql(f'SET LOCAL search_path TO "{schema}"')
        connection.exec_driver_sql("CREATE TABLE alembic_version (version_num varchar(32) PRIMARY KEY)")
        connection.exec_driver_sql("INSERT INTO alembic_version VALUES ('20261204_0134')")
        connection.exec_driver_sql("CREATE TABLE branding_settings (id integer PRIMARY KEY)")
        connection.exec_driver_sql("INSERT INTO branding_settings VALUES (1)")
    try:
        yield engine, schema
    finally:
        with engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        engine.dispose()


def test_expansion_preserves_row_and_rejects_replay(synthetic_database):
    engine, schema = synthetic_database
    with engine.begin() as connection:
        connection.exec_driver_sql(f'SET LOCAL search_path TO "{schema}"')
        release.apply(release.verified_config(), connection)
    with engine.begin() as connection:
        connection.exec_driver_sql(f'SET LOCAL search_path TO "{schema}"')
        assert release.revisions(connection) == (release.FINAL,)
        assert connection.exec_driver_sql("SELECT id, login_photo_key FROM branding_settings").one() == (1, None)
        with pytest.raises(ReleaseMigrationError, match="login_photo_initial_schema_mismatch"):
            release.apply(release.verified_config(), connection)


def test_postcondition_failure_rolls_back_schema_and_revision(synthetic_database, monkeypatch):
    engine, schema = synthetic_database
    original = release.photo_column
    with pytest.raises(ReleaseMigrationError, match="login_photo_final_schema_mismatch"), engine.begin() as connection:
        connection.exec_driver_sql(f'SET LOCAL search_path TO "{schema}"')
        monkeypatch.setattr(release, "photo_column", lambda connection: None)
        release.apply(release.verified_config(), connection)
    with engine.begin() as connection:
        connection.exec_driver_sql(f'SET LOCAL search_path TO "{schema}"')
        assert release.revisions(connection) == (release.START,)
        assert original(connection) is None
