"""Private runtime adapter for an already verified selective recovery bundle."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from restore_global_postgresql_backup import (
    HOST_CONFIG_DIR,
    RestoreError,
    _host_runtime_environment,
    _load_config,
    _read_private_file,
    backup,
)
from sqlalchemy import create_engine, make_url
from sqlalchemy.pool import NullPool

SELECTIVE_LEDGER_DSN = HOST_CONFIG_DIR / "selective-ledger-dsn"


def _selective_ledger_url() -> str:
    raw = _read_private_file(SELECTIVE_LEDGER_DSN, max_bytes=4096)
    try:
        value = raw.decode("utf-8").removesuffix("\n").removesuffix("\r")
        if not value or any(char in value for char in ("\x00", "\r", "\n")):
            raise ValueError
        parsed, _ = backup._database_url_without_password(value)
        if (
            parsed.drivername != "postgresql+psycopg"
            or parsed.host not in {"127.0.0.1", "::1"}
            or parsed.port != 5432
            or not parsed.database
            or set(parsed.query) - {"sslmode", "sslrootcert", "connect_timeout"}
        ):
            raise ValueError
        # Reject interpretation differences between the dump and ledger drivers.
        sql_url = make_url(value)
        if (
            sql_url.host != parsed.host
            or sql_url.port != parsed.port
            or sql_url.database != parsed.database
            or sql_url.username != parsed.username
            or sql_url.password != parsed.password
            or dict(sql_url.query) != parsed.query
        ):
            raise ValueError
    except (ValueError, backup.GlobalPostgreSQLBackupError):
        raise RestoreError("selective_ledger_configuration_invalid") from None
    return value


def execute_selective_host(
    *,
    operation_id: UUID,
    run_id: str,
    attempt: str,
    sha: str,
    restic: Path,
    rclone: Path,
) -> dict[str, str | int]:
    """Execute using fixed configuration after the caller validates the bundle."""
    try:
        environment = _host_runtime_environment(run_id, attempt, sha)
        config = _load_config(environment, restic, rclone)
        ledger = create_engine(
            _selective_ledger_url(), poolclass=NullPool, hide_parameters=True
        )
        try:
            from app.global_postgresql_tenant_recovery_run import (
                execute_bound_tenant_recovery,
            )
            from sqlalchemy import URL

            admin = create_engine(
                URL.create(
                    "postgresql+psycopg",
                    username="postgres",
                    database="postgres",
                    query={"host": "/pyp-socket"},
                ),
                hide_parameters=True,
                poolclass=NullPool,
            )
            try:
                return execute_bound_tenant_recovery(
                    config,
                    ledger=ledger,
                    isolated_admin=admin,
                    operation_id=operation_id,
                    workflow_run_id=int(run_id),
                    workflow_attempt=int(attempt),
                    workflow_sha=sha,
                )
            finally:
                admin.dispose()
        finally:
            ledger.dispose()
    except RestoreError:
        raise
    except Exception:  # noqa: BLE001 -- never emit database errors or configuration.
        raise RestoreError("selective_host_execution_failed") from None


def main() -> int:
    import argparse
    import json
    import os
    import time

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("preflight", "execute"), required=True)
    parser.add_argument("--operation-id", type=UUID, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--attempt", required=True)
    parser.add_argument("--sha", required=True)
    args = parser.parse_args()
    try:
        _host_runtime_environment(args.run_id, args.attempt, args.sha)
        dsn = _selective_ledger_url()
        os.environ["DATABASE_URL"] = dsn
        from app.global_postgresql_tenant_recovery_run import resolve_selective_binding

        ledger = create_engine(dsn, poolclass=NullPool, hide_parameters=True)
        try:
            for index in range(30):
                try:
                    resolve_selective_binding(
                        ledger,
                        operation_id=args.operation_id,
                        workflow_run_id=int(args.run_id),
                        workflow_attempt=int(args.attempt),
                        workflow_sha=args.sha,
                    )
                    break
                except ValueError:
                    if index == 29:
                        raise
                    time.sleep(1)
        finally:
            ledger.dispose()
        if args.phase == "preflight":
            print('{"binding":"verified"}')
            return 0
        receipt = execute_selective_host(
            operation_id=args.operation_id,
            run_id=args.run_id,
            attempt=args.attempt,
            sha=args.sha,
            restic=Path("/usr/local/bin/restic"),
            rclone=Path("/usr/local/bin/rclone"),
        )
        print(json.dumps(receipt, sort_keys=True, separators=(",", ":")))
        return 0
    except Exception:  # noqa: BLE001 -- never expose configuration or database failures.
        print("selective_executor_failed", file=__import__("sys").stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
