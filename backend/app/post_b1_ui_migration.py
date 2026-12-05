"""Entrada one-shot da expansão de Aparência. Não altera os gates históricos."""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

from alembic import command
from alembic.script import ScriptDirectory

from app.global_postgresql_backup_release_migration import (
    ReleaseMigrationError,
    _config,
    _read_database_revisions,
)

EXPECTED_START = "20261201_0133"
EXPECTED_FINAL = "20261204_0134"
MIGRATION_SHA256 = "02b38db42048fbe92e586329bb0e43af24df7940c8172ce7fb6aae3595c1450d"


def verified_config():
    config = _config()
    scripts = ScriptDirectory.from_config(config)
    if scripts.get_heads() != [EXPECTED_FINAL]:
        raise ReleaseMigrationError("post_b1_image_head_mismatch")
    revision = scripts.get_revision(EXPECTED_FINAL)
    if (revision is None or revision.down_revision != EXPECTED_START or revision.dependencies
            or revision.branch_labels):
        raise ReleaseMigrationError("post_b1_image_chain_mismatch")
    # Normalize source newlines so checkout platform cannot change the approved
    # content. No migration callable runs until graph and source are checked.
    source = Path(revision.path).read_text(encoding="utf-8").encode("utf-8")
    if hashlib.sha256(source).hexdigest() != MIGRATION_SHA256:
        raise ReleaseMigrationError("post_b1_image_content_mismatch")
    return config


def apply_palette(read_revisions, upgrade):
    if tuple(read_revisions()) != (EXPECTED_START,):
        raise ReleaseMigrationError("post_b1_initial_revision_mismatch")
    try:
        upgrade(EXPECTED_FINAL)
    except Exception:  # noqa: BLE001 -- never print database/credential details
        raise ReleaseMigrationError("post_b1_migration_failed") from None
    if tuple(read_revisions()) != (EXPECTED_FINAL,):
        raise ReleaseMigrationError("post_b1_final_revision_mismatch")


def main(argv=None):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("operation", choices=("check", "apply-palette"))
    args = parser.parse_args(argv)
    try:
        config = verified_config()  # must precede any database access
        if args.operation == "check":
            if tuple(_read_database_revisions()) != (EXPECTED_START,):
                raise ReleaseMigrationError("post_b1_initial_revision_mismatch")
        else:
            apply_palette(_read_database_revisions, lambda revision: command.upgrade(config, revision))
    except (Exception, KeyboardInterrupt):  # noqa: BLE001 -- fixed, sanitized CLI boundary
        print("post_b1_ui_migration_refused", file=sys.stderr)
        return 1
    print("schema_revision=" + (EXPECTED_START if args.operation == "check" else EXPECTED_FINAL))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
