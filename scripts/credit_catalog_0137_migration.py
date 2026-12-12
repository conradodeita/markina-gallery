"""Apply the reviewed additive credit-catalog migration on an existing transaction."""

import hashlib
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import JSON, String, inspect

START = "20261209_0136"
FINAL = "20261211_0137"
TABLE = "photographer_credit_package"
COLUMN_NAMES = {"benefits", "badge_label", "purchase_button_label"}
MIGRATION_SHA256 = "de936288baa142ce905c80e4a255d14ad5fc332e3bc609b88a57e41d982eeebc"


class MigrationRefused(RuntimeError):
    pass


def verified_config(backend):
    backend = Path(backend)
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "migrations"))
    graph = ScriptDirectory.from_config(config)
    revision = graph.get_revision(FINAL)
    if graph.get_heads() != [FINAL] or revision.down_revision != START or revision.dependencies or revision.branch_labels:
        raise MigrationRefused("credit_catalog_0137_graph_changed")
    source = Path(revision.path).read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(source).hexdigest() != MIGRATION_SHA256:
        raise MigrationRefused("credit_catalog_0137_source_changed")
    return config


def new_columns(connection):
    return {
        column["name"]: column
        for column in inspect(connection).get_columns(TABLE)
        if column["name"] in COLUMN_NAMES
    }


def revision_at(connection):
    return tuple(connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalars())


def apply(config, connection):
    if connection.dialect.name != "postgresql" or not connection.in_transaction():
        raise MigrationRefused("credit_catalog_0137_transaction_required")
    connection.exec_driver_sql("SET LOCAL lock_timeout = '250ms'")
    connection.exec_driver_sql("SET LOCAL statement_timeout = '2s'")
    connection.exec_driver_sql("LOCK TABLE alembic_version IN EXCLUSIVE MODE")
    if revision_at(connection) != (START,) or new_columns(connection):
        raise MigrationRefused("credit_catalog_0137_initial_schema_invalid")

    config.attributes["connection"] = connection
    try:
        command.upgrade(config, FINAL)
    finally:
        config.attributes.pop("connection", None)

    columns = new_columns(connection)
    if (revision_at(connection) != (FINAL,) or set(columns) != COLUMN_NAMES
            or not all(column["nullable"] and column["default"] is None for column in columns.values())
            or not isinstance(columns["benefits"]["type"], JSON)
            or not isinstance(columns["badge_label"]["type"], String)
            or columns["badge_label"]["type"].length != 48
            or not isinstance(columns["purchase_button_label"]["type"], String)
            or columns["purchase_button_label"]["type"].length != 40):
        raise MigrationRefused("credit_catalog_0137_expanded_schema_invalid")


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
