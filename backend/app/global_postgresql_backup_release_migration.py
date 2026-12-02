"""Fail-closed migration entrypoint for the protected global-backup release."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from sqlalchemy import create_engine
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from app.auth import database_url

EXPECTED_START = "20261113_0126"
MIGRATION_REVISIONS = (
    "20261127_0127",
    "20261128_0128",
    "20261128_0129",
    "20261130_0130",
    "20261130_0131",
    "20261130_0132",
    "20261201_0133",
)
EXPECTED_FINAL = MIGRATION_REVISIONS[-1]


class ReleaseMigrationError(RuntimeError):
    """O schema nÃ£o corresponde Ã  sequÃªncia protegida esperada."""


def current_revisions(connection: Connection) -> tuple[str, ...]:
    return tuple(sorted(MigrationContext.configure(connection).get_current_heads()))


def apply_backup_migration_chain(
    read_revisions: Callable[[], Sequence[str]],
    upgrade: Callable[[str], None],
) -> tuple[str, ...]:
    """Aplica somente a cadeia revisada 0127 a 0133 e confere cada fronteira.

    `upgrade` Ã© chamado apenas depois de confirmar a revisÃ£o inicial exata.
    Qualquer exceÃ§Ã£o/interrupÃ§Ã£o interrompe a sequÃªncia; nÃ£o hÃ¡ downgrade ou
    tentativa de restauraÃ§Ã£o do banco ativo.
    """
    current = tuple(read_revisions())
    if current != (EXPECTED_START,):
        raise ReleaseMigrationError("global_backup_schema_initial_revision_mismatch")

    completed: list[str] = []
    for revision in MIGRATION_REVISIONS:
        try:
            upgrade(revision)
        except Exception:  # noqa: BLE001 -- sanitize operational/database exception details.
            raise ReleaseMigrationError("global_backup_migration_step_failed") from None
        current = tuple(read_revisions())
        if current != (revision,):
            raise ReleaseMigrationError("global_backup_schema_step_revision_mismatch")
        completed.append(revision)

    if tuple(read_revisions()) != (EXPECTED_FINAL,):
        raise ReleaseMigrationError("global_backup_schema_final_revision_mismatch")
    return tuple(completed)


def _config() -> Config:
    backend_root = Path(__file__).resolve().parents[1]
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "migrations"))
    return config


def _verified_config() -> Config:
    config = _config()
    scripts = ScriptDirectory.from_config(config)
    if scripts.get_heads() != [EXPECTED_FINAL]:
        raise ReleaseMigrationError("global_backup_image_revision_mismatch")
    parent = EXPECTED_START
    for revision in MIGRATION_REVISIONS:
        script = scripts.get_revision(revision)
        if script is None or script.down_revision != parent or script.dependencies:
            raise ReleaseMigrationError("global_backup_image_revision_mismatch")
        parent = revision
    return config


def _read_database_revisions() -> tuple[str, ...]:
    engine = create_engine(database_url(), poolclass=NullPool)
    try:
        with engine.connect() as connection:
            return current_revisions(connection)
    finally:
        engine.dispose()


def check() -> int:
    try:
        _verified_config()
        revisions = _read_database_revisions()
    except ReleaseMigrationError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (CommandError, OSError, RuntimeError, SQLAlchemyError, ValueError):
        print("global_backup_schema_check_failed", file=sys.stderr)
        return 1
    if revisions != (EXPECTED_START,):
        print("global_backup_schema_initial_revision_mismatch", file=sys.stderr)
        return 1
    print(f"schema_revision={EXPECTED_START}")
    return 0


def apply() -> int:
    try:
        config = _verified_config()
        completed = apply_backup_migration_chain(
            _read_database_revisions, lambda revision: command.upgrade(config, revision),
        )
    except ReleaseMigrationError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (CommandError, OSError, RuntimeError, SQLAlchemyError, ValueError):
        print("global_backup_migration_failed", file=sys.stderr)
        return 1
    for revision in completed:
        print(f"schema_revision={revision}")
    print("global_backup_migration_chain=complete")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("operation", choices=("check", "apply-backup-chain"))
    args = parser.parse_args(argv)
    if args.operation == "check":
        return check()
    return apply()


if __name__ == "__main__":
    raise SystemExit(main())
