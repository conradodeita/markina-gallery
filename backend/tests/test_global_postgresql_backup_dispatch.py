from __future__ import annotations

import base64
import json
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app import global_postgresql_backup_scheduler as scheduler
from app.auth import AdminUser, Base, GlobalPostgreSQLBackupOperation
from app.global_postgresql_backup_dispatch import (
    GITHUB_API_ROOT,
    GITHUB_API_VERSION,
    GITHUB_REPOSITORY,
    GITHUB_RESTORE_OPERATION,
    GITHUB_WORKFLOW,
    GITHUB_WORKFLOW_REF,
    GitHubAppDispatchConfig,
    GitHubAppDispatchError,
    GitHubWorkflowRun,
    dispatch_global_postgresql_backup_restore,
    load_github_app_dispatch_config,
)

UTC = timezone.utc  # noqa: UP017 -- manter compatibilidade dos testes com Python 3.10.
INSTANT = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def app_config():
    return GitHubAppDispatchConfig(
        app_id="12345",
        installation_id="67890",
        private_key=rsa.generate_private_key(public_exponent=65537, key_size=2048),
    )


def client_for(handler: Callable[[httpx.Request], httpx.Response]):
    transport = httpx.MockTransport(handler)
    return lambda **kwargs: httpx.Client(transport=transport, **kwargs)


def token_response(**overrides):
    payload = {
        "token": "synthetic-installation-token",
        "expires_at": "2026-11-30T12:55:00Z",
        "permissions": {"actions": "write", "metadata": "read"},
        "repositories": [{"full_name": GITHUB_REPOSITORY}],
    }
    payload.update(overrides)
    return httpx.Response(201, json=payload)


def jwt_claims(token: str):
    header_part, claims_part, signature_part = token.split(".")
    def decode(part):
        return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))

    return json.loads(decode(claims_part)), decode(header_part), decode(signature_part)


def test_dispatch_uses_repository_scoped_actions_token_and_fixed_workflow():
    config = app_config()
    operation_id = uuid4()
    calls = []

    def handler(request):
        calls.append(request)
        if request.url.path.endswith("/access_tokens"):
            body = json.loads(request.content)
            assert body == {
                "repositories": ["markina-gallery"],
                "permissions": {"actions": "write"},
            }
            claims, header_bytes, signature = jwt_claims(request.headers["Authorization"][7:])
            assert json.loads(header_bytes) == {"alg": "RS256", "typ": "JWT"}
            assert claims == {"iat": int(INSTANT.timestamp()) - 60,
                              "exp": int(INSTANT.timestamp()) + 540,
                              "iss": config.app_id}
            config.private_key.public_key().verify(
                signature,
                ".".join(request.headers["Authorization"][7:].split(".")[:2]).encode(),
                padding.PKCS1v15(),
                hashes.SHA256(),
            )
            assert request.headers["X-GitHub-Api-Version"] == GITHUB_API_VERSION
            return token_response()

        assert request.url == (
            f"{GITHUB_API_ROOT}/repos/{GITHUB_REPOSITORY}/actions/workflows/"
            f"{GITHUB_WORKFLOW}/dispatches"
        )
        assert request.headers["Authorization"] == "Bearer synthetic-installation-token"
        assert request.headers["X-GitHub-Api-Version"] == GITHUB_API_VERSION
        body = json.loads(request.content)
        assert set(body) == {"ref", "inputs"}
        assert body == {
            "ref": GITHUB_WORKFLOW_REF,
            "inputs": {
                "operation": GITHUB_RESTORE_OPERATION,
                "operation_id": str(operation_id),
            },
        }
        return httpx.Response(200, json={"workflow_run_id": 918273645})

    run = dispatch_global_postgresql_backup_restore(
        operation_id,
        config_loader=lambda: config,
        client_factory=client_for(handler),
        clock=lambda: INSTANT,
    )

    assert run == GitHubWorkflowRun(workflow_run_id=918273645, workflow_run_attempt=1)
    assert len(calls) == 2
    assert "synthetic-installation-token" not in repr(run)


def test_missing_configuration_is_unavailable_without_http_call(tmp_path):
    with pytest.raises(GitHubAppDispatchError) as error:
        load_github_app_dispatch_config(environ={}, private_key_file=tmp_path / "missing.pem")

    assert (error.value.outcome, error.value.error_code) == (
        "unavailable",
        "github_app_unavailable",
    )


def test_installation_token_with_broader_scope_is_rejected_before_dispatch():
    config = app_config()
    calls = []

    def handler(request):
        calls.append(request)
        return token_response(permissions={"actions": "write", "contents": "write"})

    with pytest.raises(GitHubAppDispatchError) as error:
        dispatch_global_postgresql_backup_restore(
            uuid4(), config_loader=lambda: config, client_factory=client_for(handler),
            clock=lambda: INSTANT,
        )

    assert (error.value.outcome, error.value.error_code) == ("failed", "github_app_auth_failed")
    assert len(calls) == 1
    assert "synthetic-installation-token" not in str(error.value)


@pytest.mark.parametrize("status_code", [400, 403, 404, 422])
def test_explicit_dispatch_rejection_is_failed(status_code):
    config = app_config()
    dispatches = 0

    def handler(request):
        nonlocal dispatches
        if request.url.path.endswith("/access_tokens"):
            return token_response()
        dispatches += 1
        return httpx.Response(status_code, json={"message": "synthetic rejection"})

    with pytest.raises(GitHubAppDispatchError) as error:
        dispatch_global_postgresql_backup_restore(
            uuid4(), config_loader=lambda: config, client_factory=client_for(handler),
            clock=lambda: INSTANT,
        )

    assert (error.value.outcome, error.value.error_code) == (
        "failed",
        "github_dispatch_rejected",
    )
    assert dispatches == 1
    assert "synthetic rejection" not in str(error.value)


@pytest.mark.parametrize("response", [
    httpx.Response(200, json={"workflow_run_id": True}),
    httpx.Response(200, json={"workflow_run_id": 0}),
    httpx.Response(202, json={"workflow_run_id": 12}),
    httpx.Response(302),
    httpx.Response(500),
])
def test_uncertain_dispatch_response_is_unknown(response):
    config = app_config()

    def handler(request):
        if request.url.path.endswith("/access_tokens"):
            return token_response()
        return response

    with pytest.raises(GitHubAppDispatchError) as error:
        dispatch_global_postgresql_backup_restore(
            uuid4(), config_loader=lambda: config, client_factory=client_for(handler),
            clock=lambda: INSTANT,
        )

    assert (error.value.outcome, error.value.error_code) == (
        "unknown",
        "github_dispatch_unknown",
    )


def test_dispatch_timeout_is_unknown_without_retry():
    config = app_config()
    dispatch_count = 0

    def handler(request):
        nonlocal dispatch_count
        if request.url.path.endswith("/access_tokens"):
            return token_response()
        dispatch_count += 1
        raise httpx.ReadTimeout("synthetic timeout", request=request)

    with pytest.raises(GitHubAppDispatchError) as error:
        dispatch_global_postgresql_backup_restore(
            uuid4(), config_loader=lambda: config, client_factory=client_for(handler),
            clock=lambda: INSTANT,
        )

    assert (error.value.outcome, error.value.error_code) == (
        "unknown",
        "github_dispatch_unknown",
    )
    assert dispatch_count == 1


@pytest.fixture
def dispatch_operation_store():
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        owner = AdminUser(
            email=f"dispatch-owner-{uuid4()}@example.test",
            password_hash="synthetic-hash",
            totp_secret="synthetic-totp",
            email_verified=True,
        )
        db.add(owner)
        db.commit()
        owner_id = owner.id
    try:
        yield engine, factory, owner_id
    finally:
        engine.dispose()


@contextmanager
def available_lock(_engine):
    yield True


def add_restore_operation(factory, owner_id, *, status="requested", **values):
    with factory() as db:
        operation = GlobalPostgreSQLBackupOperation(
            actor_admin_id=owner_id,
            action="prepare_restore",
            idempotency_key=uuid4(),
            status=status,
            **values,
        )
        db.add(operation)
        db.commit()
        return operation.id


def test_worker_links_first_workflow_attempt_and_keeps_operation_running(dispatch_operation_store):
    engine, factory, owner_id = dispatch_operation_store
    operation_id = add_restore_operation(factory, owner_id)
    calls = []

    def dispatcher(received_id):
        calls.append(received_id)
        return GitHubWorkflowRun(workflow_run_id=82119)

    processed = scheduler.process_next_global_postgresql_backup_operation(
        session_factory=factory,
        database_engine=engine,
        instant=INSTANT,
        clock=lambda: INSTANT,
        restore_dispatcher=dispatcher,
        lock_provider=available_lock,
    )
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)

    assert processed is True
    assert calls == [operation_id]
    assert (operation.status, operation.workflow_run_id, operation.workflow_run_attempt) == (
        "running",
        82119,
        1,
    )
    assert operation.finished_at is None
    assert operation.error_code is None

    second_cycle = scheduler.process_next_global_postgresql_backup_operation(
        session_factory=factory,
        database_engine=engine,
        instant=INSTANT,
        clock=lambda: INSTANT,
        restore_dispatcher=lambda _id: pytest.fail("linked run must not be dispatched again"),
        lock_provider=available_lock,
    )
    with factory() as db:
        after_second_cycle = db.get(GlobalPostgreSQLBackupOperation, operation_id)
    assert second_cycle is False
    assert (after_second_cycle.status, after_second_cycle.workflow_run_id) == ("running", 82119)
    assert calls == [operation_id]


@pytest.mark.parametrize(
    ("outcome", "error_code", "status"),
    [
        ("unavailable", "github_app_unavailable", "unavailable"),
        ("failed", "github_dispatch_rejected", "failed"),
        ("unknown", "github_dispatch_unknown", "unknown"),
    ],
)
def test_worker_persists_sanitized_dispatch_outcome_without_retry(
    dispatch_operation_store, outcome, error_code, status,
):
    engine, factory, owner_id = dispatch_operation_store
    operation_id = add_restore_operation(factory, owner_id)
    calls = []

    def dispatcher(_operation_id):
        calls.append(_operation_id)
        raise GitHubAppDispatchError(outcome, error_code)

    processed = scheduler.process_next_global_postgresql_backup_operation(
        session_factory=factory,
        database_engine=engine,
        instant=INSTANT,
        clock=lambda: INSTANT,
        restore_dispatcher=dispatcher,
        lock_provider=available_lock,
    )
    second_cycle = scheduler.process_next_global_postgresql_backup_operation(
        session_factory=factory,
        database_engine=engine,
        instant=INSTANT,
        restore_dispatcher=lambda _id: pytest.fail("terminal operation must not be retried"),
        lock_provider=available_lock,
    )
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)

    assert processed is True
    assert second_cycle is False
    assert (operation.status, operation.error_code) == (status, error_code)
    assert operation.workflow_run_id is None
    assert operation.finished_at is not None
    assert calls == [operation_id]


def test_workflow_keeps_linked_restore_validation_and_allows_independent_bootstrap():
    workflow = (
        Path(__file__).resolve().parents[2]
        / ".github/workflows/production-app-compose-bridge-install.yml"
    ).read_text(encoding="utf-8")

    assert "operation_id:" in workflow
    assert "OPERATION_ID: ${{ inputs.operation_id }}" in workflow
    assert '[[ -z "$OPERATION_ID" || "$OPERATION_ID" =~ ^[0-9a-fA-F]{8}-' in workflow
    assert '[[ -z "$OPERATION_ID" ]]' in workflow
    callback = workflow.split("      - name: Informar o resultado ao Console após a limpeza", 1)[1]
    assert "inputs.operation == 'global-postgresql-restore' && inputs.operation_id != ''" in callback


def test_workflow_link_migration_locks_before_guard_and_preserves_persisted_link():
    migration = (
        Path(__file__).resolve().parents[1]
        / "migrations/versions/20261130_0130_global_postgresql_backup_workflow_link.py"
    ).read_text(encoding="utf-8")

    lock_position = migration.index("LOCK TABLE global_postgresql_backup_operation")
    guard_position = migration.index("SELECT EXISTS")
    assert lock_position < guard_position
    assert "ACCESS EXCLUSIVE MODE NOWAIT" in migration
    assert "WHERE workflow_run_id IS NOT NULL OR error_code IN" in migration


@pytest.mark.parametrize("observed_sha", ["a" * 40, "b" * 40])
def test_selective_dispatch_checks_run_identity_before_linking(observed_sha):
    config = app_config()
    operation_id = uuid4()
    calls = []

    def handler(request):
        calls.append(request.method)
        if request.url.path.endswith("/access_tokens"):
            return token_response()
        if request.method == "POST":
            assert request.url.path.endswith("/production-tenant-postgresql-recovery.yml/dispatches")
            assert json.loads(request.content) == {
                "ref": "main", "inputs": {"operation_id": str(operation_id)},
            }
            return httpx.Response(200, json={"workflow_run_id": 123})
        assert request.url.path.endswith("/actions/runs/123")
        return httpx.Response(200, json={
            "id": 123, "run_attempt": 1, "event": "workflow_dispatch",
            "head_branch": "main", "head_sha": observed_sha,
            "path": ".github/workflows/production-tenant-postgresql-recovery.yml",
            "repository": {"full_name": GITHUB_REPOSITORY},
        })

    def dispatch():
        return dispatch_global_postgresql_backup_restore(
            operation_id, expected_selective_sha="a" * 40,
            config_loader=lambda: config, client_factory=client_for(handler),
            clock=lambda: INSTANT,
        )

    if observed_sha == "a" * 40:
        assert dispatch() == GitHubWorkflowRun(workflow_run_id=123, workflow_run_attempt=1)
    else:
        with pytest.raises(GitHubAppDispatchError) as exc:
            dispatch()
        assert exc.value.outcome == "unknown"
    assert calls == ["POST", "POST", "GET"]


@pytest.mark.parametrize("binding_changes", [False, True])
def test_worker_only_links_selective_run_to_the_approved_sha(dispatch_operation_store, binding_changes):
    engine, factory, owner_id = dispatch_operation_store
    sha = "a" * 40
    operation_id = add_restore_operation(
        factory, owner_id, selective_tenant_id=uuid4(),
        selective_snapshot_id="c" * 64, selective_workflow_sha=sha,
    )
    calls = []

    def selective_dispatch(received_id, approved_sha):
        calls.append((received_id, approved_sha))
        if binding_changes:
            with factory() as db:
                row = db.get(GlobalPostgreSQLBackupOperation, received_id)
                row.selective_workflow_sha = "b" * 40
                db.commit()
        return GitHubWorkflowRun(workflow_run_id=82319)

    options = {
        "session_factory": factory,
        "database_engine": engine,
        "instant": INSTANT,
        "clock": lambda: INSTANT,
        "restore_dispatcher": lambda _: pytest.fail("selective operation sent to global dispatcher"),
        "lock_provider": available_lock,
    }
    assert scheduler.process_next_global_postgresql_backup_operation(**options) is False
    assert scheduler.process_next_global_postgresql_backup_operation(
        **options, selective_restore_dispatcher=selective_dispatch,
    ) is True
    assert scheduler.process_next_global_postgresql_backup_operation(
        **options, selective_restore_dispatcher=selective_dispatch,
    ) is False
    assert calls == [(operation_id, sha)]
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        assert (operation.status, operation.workflow_run_id) == (
            ("unknown", None) if binding_changes else ("running", 82319)
        )


@pytest.mark.parametrize("flag, dispatched", [(None, False), ("1", False), ("true", True)])
def test_worker_selective_dispatch_requires_explicit_runtime_enablement(
    dispatch_operation_store, monkeypatch, flag, dispatched,
):
    engine, factory, owner_id = dispatch_operation_store
    if flag is None:
        monkeypatch.delenv("GLOBAL_POSTGRESQL_SELECTIVE_RESTORE_DISPATCH_ENABLED", raising=False)
    else:
        monkeypatch.setenv("GLOBAL_POSTGRESQL_SELECTIVE_RESTORE_DISPATCH_ENABLED", flag)
    sha = "a" * 40
    operation_id = add_restore_operation(
        factory, owner_id, selective_tenant_id=uuid4(),
        selective_snapshot_id="c" * 64, selective_workflow_sha=sha,
    )
    calls = []

    def dispatch(received_id, *, expected_selective_sha):
        calls.append((received_id, expected_selective_sha))
        return GitHubWorkflowRun(workflow_run_id=82320)

    monkeypatch.setattr(scheduler, "dispatch_global_postgresql_backup_restore", dispatch)
    assert scheduler.process_next_global_postgresql_backup_operation(
        session_factory=factory, database_engine=engine, instant=INSTANT,
        clock=lambda: INSTANT, lock_provider=available_lock,
    ) is dispatched
    assert calls == ([(operation_id, sha)] if dispatched else [])
    with factory() as db:
        row = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        assert (row.status, row.workflow_run_id) == (
            ("running", 82320) if dispatched else ("requested", None)
        )


def test_missing_selective_callback_becomes_unknown_without_redispatch(dispatch_operation_store):
    from datetime import timedelta

    engine, factory, owner_id = dispatch_operation_store
    operation_id = add_restore_operation(
        factory, owner_id, status="running", started_at=INSTANT,
        selective_tenant_id=uuid4(), selective_snapshot_id="c" * 64,
        selective_workflow_sha="a" * 40, workflow_run_id=82321, workflow_run_attempt=1,
    )
    assert scheduler._mark_interrupted_backup_operations(factory, instant=INSTANT + timedelta(minutes=34)) == 0
    assert scheduler._mark_interrupted_backup_operations(factory, instant=INSTANT + timedelta(minutes=35)) == 1
    with factory() as db:
        operation = db.get(GlobalPostgreSQLBackupOperation, operation_id)
        assert operation.status == "unknown" and operation.error_code == "restore_result_unknown"
        assert operation.workflow_run_id == 82321
    assert scheduler.process_next_global_postgresql_backup_operation(
        session_factory=factory, database_engine=engine,
        instant=INSTANT + timedelta(hours=1), lock_provider=available_lock,
        selective_restore_dispatcher=lambda *_: pytest.fail("repeated an uncertain run"),
    ) is False
