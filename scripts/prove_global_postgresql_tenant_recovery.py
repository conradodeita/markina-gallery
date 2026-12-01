"""Synthetic task 3.7 proof. Run inside the isolated backup-worker container."""

import base64
import json
import os
import secrets
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path

from app.auth import GlobalPostgreSQLBackupOperation, Tenant
from app.global_postgresql_backup import (
    GlobalPostgreSQLBackupConfig,
    _command_environment,
    create_global_postgresql_backup,
)
from app.global_postgresql_tenant_recovery import TenantRecoveryError
from app.global_postgresql_tenant_recovery_run import (
    recover_bound_tenant,
    recover_latest_tenant,
)
from prove_global_postgresql_backup import (
    _seed_persistent_owner,
    _seed_second_tenant,
    _upgrade_to,
)
from sqlalchemy import URL, create_engine, select, text, update


def main(*, prepare_fixture=None) -> None:
    interfaces = {path.name for path in Path("/sys/class/net").iterdir()}
    if interfaces != {"lo"} or not Path("/.dockerenv").is_file():
        raise RuntimeError("isolated_docker_namespace_required")
    root = Path("/tmp/proof")
    root.mkdir()
    # Restic's cache belongs to the disposable writable proof root.
    os.environ["HOME"] = str(root)
    password, rclone = root / "password", root / "rclone.conf"
    password.write_text("fixture-only")
    rclone.write_text("[local]\ntype = local\n")
    password.chmod(0o600)
    rclone.chmod(0o600)
    os.chdir(root)
    repo = "rclone:local:storage"
    _, env = _command_environment(password, rclone, pgpass_file=None)
    subprocess.run(
        ["restic", "-r", repo, "init"], env=env, check=True, capture_output=True
    )
    config = GlobalPostgreSQLBackupConfig(repo, password, rclone, Path("/code"))
    admin = create_engine("postgresql+psycopg://postgres@127.0.0.1:5432/postgres")
    current = create_engine(admin.url.set(database="fixture"))
    if Path("/pyp-socket/.s.PGSQL.5432").exists():
        admin = create_engine(
            URL.create(
                "postgresql+psycopg",
                username="postgres",
                database="postgres",
                query={"host": "/pyp-socket"},
            )
        )
        print("Target pelo socket Unix privado.", flush=True)

    run = uuid.uuid4()
    with current.connect() as conn:
        if conn.scalar(
            text("SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")
        ):
            raise RuntimeError("fixture_must_be_empty")

    def mark_attempt(admin, run, attempt):
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.exec_driver_sql(
                f"COMMENT ON DATABASE postgres IS 'pyp-tenant-isolator:{run.hex}:{attempt}'"
            )

    def check_cleanup(admin):
        with admin.connect() as conn:
            assert (
                conn.scalar(
                    text(
                        "SELECT count(*) FROM pg_database "
                        "WHERE starts_with(datname, 'pyp_tenant_recovery_')"
                    )
                )
                == 0
            )

    mark_attempt(admin, run, 1)
    url = current.url.render_as_string()
    key = base64.b64encode(secrets.token_bytes(32)).decode("ascii")
    redactions = (url, key)
    _upgrade_to(url, "20261031_0093", key, redactions)
    a = _seed_persistent_owner(current, run.hex)
    _upgrade_to(url, "20261031_0094", key, redactions)
    b = _seed_second_tenant(current, run.hex)
    _upgrade_to(url, "head", key, redactions)
    if prepare_fixture is not None:
        os.environ.update(ADMIN_TOTP_SECRET_ENV="development", ADMIN_TOTP_ACTIVE_KEY_ID="proof-only",
                          ADMIN_TOTP_KEYS=json.dumps({"proof-only": key}))
    verify_integrated_fixture = prepare_fixture(current, a, b, root) if prepare_fixture is not None else None
    with current.connect() as conn:
        print(
            "Schema da prova:",
            conn.scalar(text("SELECT version_num FROM alembic_version")),
            flush=True,
        )

    def names(engine):
        with engine.connect() as conn:
            return dict(conn.execute(select(Tenant.id, Tenant.photographer_name)).all())

    with current.begin() as conn:
        for tenant, label in [(a, "a-before"), (b, "b-before")]:
            conn.execute(
                update(Tenant)
                .where(Tenant.id == tenant)
                .values(photographer_name=label)
            )

    receipt = create_global_postgresql_backup(url, config)
    with current.begin() as conn:
        for tenant, label in [(a, "a-after"), (b, "b-after")]:
            conn.execute(
                update(Tenant)
                .where(Tenant.id == tenant)
                .values(photographer_name=label)
            )

    approved_sha = "a" * 40
    with current.begin() as conn:
        owner = conn.scalar(text("SELECT admin_user_id FROM platform_owner"))
        conn.execute(
            GlobalPostgreSQLBackupOperation.__table__.insert().values(
                id=run,
                actor_admin_id=owner,
                action="prepare_restore",
                idempotency_key=uuid.uuid4(),
                status="running",
                started_at=datetime.now(UTC),
                workflow_run_id=101,
                workflow_run_attempt=1,
                selective_tenant_id=a,
                selective_snapshot_id=receipt.snapshot_id,
                selective_workflow_sha=approved_sha,
            )
        )
    kwargs = {
        "ledger": current,
        "isolated_admin": admin,
        "operation_id": run,
        "workflow_run_id": 101,
        "workflow_attempt": 1,
    }
    try:
        with recover_bound_tenant(config, workflow_sha="b" * 40, **kwargs):
            raise AssertionError("workflow SHA mismatch accepted")
    except TenantRecoveryError as exc:
        assert str(exc) == "selective_operation_binding_invalid"
    check_cleanup(admin)
    with current.begin() as conn:
        conn.execute(
            text("UPDATE admin_user SET email_verified=false WHERE id=:id"),
            {"id": owner},
        )
    try:
        with recover_bound_tenant(config, workflow_sha=approved_sha, **kwargs):
            raise AssertionError("unverified approval actor accepted")
    except TenantRecoveryError as exc:
        assert str(exc) == "selective_operation_owner_unavailable"
    check_cleanup(admin)
    with current.begin() as conn:
        conn.execute(
            text("UPDATE admin_user SET email_verified=true WHERE id=:id"),
            {"id": owner},
        )
    with recover_bound_tenant(config, workflow_sha=approved_sha, **kwargs) as (
        snapshot,
        result,
        target,
    ):
        assert snapshot.snapshot_id == receipt.snapshot_id
        assert names(target) == {a: "a-before", b: "b-after"}
        assert result.validated_foreign_keys == 498
        if verify_integrated_fixture is not None:
            verify_integrated_fixture(target)
    assert names(current) == {a: "a-after", b: "b-after"}
    check_cleanup(admin)
    print(
        "PASS: snapshot, tenants A/B, 498 physical FKs + supplemental checks, current DB unchanged, temporary DBs removed"
    )

    # Introduce a relationship the migrated database accepts but the ORM disallows.
    # The selected tenant in the snapshot is still valid. The orphan is only in
    # the other tenant's current state, so it exercises the final target check.
    request_id = uuid.uuid4()
    with current.begin() as conn:
        conn.execute(
            text("""
            INSERT INTO tenant_closure_request
                (id, tenant_id, request_id, requested_by, state, requested_at,
                 terms_version, terms_sha256, balance_snapshot, balance_acknowledged)
            SELECT :id, :other_tenant, :request_id, admin_user_id, 'closing', now(),
                   'fixture', :sha, 0, true
            FROM platform_owner
        """),
            {
                "id": request_id,
                "other_tenant": b,
                "request_id": uuid.uuid4(),
                "sha": "0" * 64,
            },
        )
    mark_attempt(admin, run, 2)
    try:
        with recover_latest_tenant(
            config,
            current_database_url=url,
            expected_snapshot_id=receipt.snapshot_id,
            isolated_admin=admin,
            tenant_id=a,
            execution_id=run,
            attempt=2,
        ):
            raise AssertionError("recovery accepted an orphan in the disposable target")
    except TenantRecoveryError as exc:
        assert str(exc) == "supplemental_foreign_key_violation", str(exc)
    assert names(current) == {a: "a-after", b: "b-after"}
    with current.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT id FROM tenant_closure_request WHERE id=:id"),
                {"id": request_id},
            )
            == request_id
        )
    check_cleanup(admin)
    print(
        "PASS: supplemental inconsistency rejected, current DB unchanged, temporary DBs removed"
    )


if __name__ == "__main__":
    main()
