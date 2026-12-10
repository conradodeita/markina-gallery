"""Bounded transaction for the exact additive expansion; no consumer lifecycle effects."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Boolean, inspect

from scripts.tenant_facial_photo_0136_contract import (
    FINAL,
    LOCK_MS,
    MIGRATION_SHA256,
    START,
    STATEMENT_MS,
    require,
    source_hash,
)

COLUMNS = ("facial_library_enabled", "facial_camera_enabled")


def verified_config(backend):
    backend = Path(backend)
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "migrations"))
    graph = ScriptDirectory.from_config(config)
    revision = graph.get_revision(FINAL)
    require(graph.get_heads() == [FINAL] and revision.down_revision == START
            and not revision.dependencies and not revision.branch_labels, "migration_graph_changed")
    require(source_hash(Path(revision.path).read_bytes()) == MIGRATION_SHA256, "migration_changed")
    return config


def current(connection):
    return tuple(connection.exec_driver_sql("SELECT version_num FROM alembic_version ORDER BY version_num").scalars())


def columns(connection):
    return {column["name"]: column for column in inspect(connection).get_columns("tenant")
            if column["name"] in COLUMNS}


def assert_expanded(connection):
    found = columns(connection)
    require(current(connection) == (FINAL,) and set(found) == set(COLUMNS)
            and all(isinstance(c["type"], Boolean) and not c["nullable"]
                    and c["default"] in {"true", "true::boolean"} for c in found.values()),
            "expanded_schema_invalid")


def apply(config, connection):
    require(connection.dialect.name == "postgresql" and connection.in_transaction(), "database_invalid")
    connection.exec_driver_sql(f"SET LOCAL lock_timeout = '{LOCK_MS}ms'")
    connection.exec_driver_sql(f"SET LOCAL statement_timeout = '{STATEMENT_MS}ms'")
    connection.exec_driver_sql("LOCK TABLE alembic_version IN EXCLUSIVE MODE")
    require(current(connection) == (START,) and not columns(connection), "initial_schema_invalid")
    config.attributes["connection"] = connection
    try:
        command.upgrade(config, FINAL)
    finally:
        config.attributes.pop("connection", None)
    assert_expanded(connection)


def run(database_url, backend):
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool

    config = verified_config(backend)
    engine = create_engine(database_url, poolclass=NullPool)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("SET LOCAL search_path=public,pg_catalog")
            apply(config, connection)
    finally:
        engine.dispose()
    return {"schema": FINAL}
