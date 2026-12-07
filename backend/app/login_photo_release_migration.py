"""One-shot expansion for the separately approved login-photo publication."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect
from sqlalchemy.pool import NullPool

from app.auth import database_url
from app.global_postgresql_backup_release_migration import ReleaseMigrationError, _config

START = "20261204_0134"
FINAL = "20261207_0135"
MIGRATION_SHA256 = "06aa0a9df6393fa6783a52e80decdce77af3f7290c6cd004beb52e8339a25374"


def require(condition, reason):
    if not condition:
        raise ReleaseMigrationError(reason)


def verified_config():
    config = _config()
    scripts = ScriptDirectory.from_config(config)
    require(scripts.get_heads() == [FINAL], "login_photo_head_mismatch")
    revision = scripts.get_revision(FINAL)
    require(revision is not None and revision.down_revision == START and not revision.dependencies
            and not revision.branch_labels, "login_photo_chain_mismatch")
    source = Path(revision.path).read_text(encoding="utf-8").encode()
    require(hashlib.sha256(source).hexdigest() == MIGRATION_SHA256, "login_photo_source_mismatch")
    return config


def revisions(connection):
    return tuple(connection.exec_driver_sql("SELECT version_num FROM alembic_version ORDER BY version_num").scalars())


def photo_column(connection):
    return next((column for column in inspect(connection).get_columns("branding_settings")
                 if column["name"] == "login_photo_key"), None)


def apply(config, connection):
    require(connection.dialect.name == "postgresql" and connection.in_transaction(), "login_photo_database_invalid")
    connection.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
    connection.exec_driver_sql("SET LOCAL statement_timeout = '30s'")
    connection.exec_driver_sql("LOCK TABLE alembic_version IN EXCLUSIVE MODE")
    require(revisions(connection) == (START,) and photo_column(connection) is None, "login_photo_initial_schema_mismatch")
    config.attributes["connection"] = connection
    try:
        command.upgrade(config, FINAL)
    finally:
        config.attributes.pop("connection", None)
    column = photo_column(connection)
    require(revisions(connection) == (FINAL,) and column and column["nullable"]
            and getattr(column["type"], "length", None) == 512 and column["default"] is None,
            "login_photo_final_schema_mismatch")


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    try:
        require(args == ["apply-0135"], "login_photo_operation_invalid")
        config = verified_config()
        engine = create_engine(database_url(), poolclass=NullPool)
        try:
            with engine.begin() as connection:
                apply(config, connection)
        finally:
            engine.dispose()
    except (Exception, KeyboardInterrupt):  # noqa: BLE001 - never relay database internals
        print("login_photo_migration_refused", file=sys.stderr)
        return 1
    print("schema_revision=" + FINAL)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
