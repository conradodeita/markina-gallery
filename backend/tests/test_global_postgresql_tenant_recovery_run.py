import os
import sys
import uuid
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy.engine import make_url

from app import global_postgresql_tenant_recovery_run as recovery
from app.global_postgresql_backup import GlobalPostgreSQLValidatedSnapshot


def test_unmarked_cluster_refused_before_snapshot_or_create():
    from sqlalchemy import create_engine

    # A local path / non-PostgreSQL engine must never be used as an isolator.
    manager = recovery.recover_latest_tenant(
        None,
        current_database_url="",
        expected_snapshot_id="fixture",
        isolated_admin=create_engine("sqlite://"),
        tenant_id=uuid.uuid4(),
        execution_id=uuid.uuid4(),
        attempt=1,
    )
    with pytest.raises(recovery.TenantRecoveryError, match="isolated_admin_url_invalid"), manager:
        pytest.fail("unexpected recovery")


def test_wrong_run_marker_refused_even_on_postgresql_17_loopback():
    other_run = SimpleNamespace(one=lambda: ("postgres", "127.0.0.1", 170011, "another-run"))
    connection = SimpleNamespace(exec_driver_sql=lambda _: other_run)
    with pytest.raises(recovery.TenantRecoveryError, match="isolator_identity_mismatch"):
        recovery._check_isolator(connection, "pyp-tenant-isolator:this-run:1")


def test_restored_stream_must_match_validated_receipt(monkeypatch):
    import hashlib
    import subprocess

    data = b"synthetic custom archive"
    # The pg_restore boundary consumes all bytes and succeeds. A different stream
    # must still be rejected even when it has the correct length.
    real_popen = subprocess.Popen

    def run(args, **kwargs):
        if args[0] == "fixture-pg-restore":
            args = [sys.executable, "-c", "import sys; sys.stdin.buffer.read()"]
        return real_popen(args, **kwargs)

    monkeypatch.setattr(recovery.subprocess, "Popen", run)
    now = datetime.now(UTC)
    snapshot = GlobalPostgreSQLValidatedSnapshot(
        "f" * 64, now, len(data), hashlib.sha256(data).hexdigest(), now
    )
    producer = [sys.executable, "-c", f"import sys;sys.stdout.buffer.write({data!r})"]
    config = SimpleNamespace(pg_restore_executable="fixture-pg-restore")
    target = SimpleNamespace(url=make_url("postgresql://fixture@127.0.0.1/isolated"))
    with pytest.raises(recovery.TenantRecoveryError, match="restored_snapshot_digest_mismatch"):
        recovery._restore_stream(
            producer, os.environ.copy(), target, config, replace(snapshot, archive_sha256="0" * 64)
        )


def test_changed_snapshot_refused_before_creating_database(monkeypatch):
    from contextlib import nullcontext

    conn = SimpleNamespace(execution_options=lambda **_: nullcontext(object()))
    admin = SimpleNamespace(
        url=make_url("postgresql://fixture@127.0.0.1:5432/postgres"),
        connect=lambda: conn,
    )
    monkeypatch.setattr(recovery, "_check_isolator", lambda *_: None)
    monkeypatch.setattr(
        recovery.backup,
        "resolve_latest_validated_global_postgresql_snapshot",
        lambda _: SimpleNamespace(snapshot_id="b" * 64),
    )

    def unexpected_create(*_):
        pytest.fail("created a database for a different snapshot")

    monkeypatch.setattr(recovery, "_new_database", unexpected_create)
    manager = recovery.recover_latest_tenant(
        None,
        current_database_url="postgresql://fixture@127.0.0.1:5432/fixture",
        expected_snapshot_id="a" * 64,
        isolated_admin=admin,
        tenant_id=uuid.uuid4(),
        execution_id=uuid.uuid4(),
        attempt=1,
    )
    with pytest.raises(recovery.TenantRecoveryError, match="approved_snapshot_mismatch"), manager:
        pytest.fail("unexpected recovery")


@pytest.mark.parametrize("cleanup_fails", [False, True])
def test_launcher_only_returns_receipt_after_cleanup(monkeypatch, cleanup_fails):
    from contextlib import contextmanager

    operation_id = uuid.uuid4()
    lifecycle = []

    @contextmanager
    def synthetic_recovery(_config, **kwargs):
        assert kwargs["operation_id"] == operation_id
        lifecycle.append("restore")
        yield SimpleNamespace(snapshot_id="a" * 64, archive_sha256="b" * 64), object(), object()
        lifecycle.append("cleanup")
        if cleanup_fails:
            raise recovery.TenantRecoveryError("cleanup_absence_unverified")

    monkeypatch.setattr(recovery, "recover_bound_tenant", synthetic_recovery)
    kwargs = {
        "ledger": None,
        "isolated_admin": None,
        "operation_id": operation_id,
        "workflow_run_id": 15,
        "workflow_attempt": 1,
        "workflow_sha": "c" * 40,
    }
    if cleanup_fails:
        with pytest.raises(recovery.TenantRecoveryError, match="cleanup_absence_unverified"):
            recovery.execute_bound_tenant_recovery(None, **kwargs)
    else:
        assert recovery.execute_bound_tenant_recovery(None, **kwargs) == {
            "operation_id": str(operation_id),
            "workflow_run_id": 15,
            "workflow_attempt": 1,
            "workflow_sha": "c" * 40,
            "snapshot_id": "a" * 64,
            "archive_sha256": "b" * 64,
            "database_cleanup": "verified",
        }
    assert lifecycle == ["restore", "cleanup"]
