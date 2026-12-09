"""Expiração e progresso reais em PostgreSQL, sem mídia ou serviços externos."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event, get_ident
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

from app.auth import (
    Client,
    FacialJob,
    FacialSearchRequest,
    GalleryFacialPolicy,
    ParentGallery,
    Tenant,
    now,
)
from app.facial.jobs import ClaimedFacialJob, FacialJobRepository
from app.facial.retention import process_claimed_cleanup_job
from app.tenancy import enable_domain_guard
from tests.schema_fixtures import create_test_schema
from tests.test_facial_search_worker import _settings


@pytest.fixture(params=["upload", "indexed_region"])
def expiring_search(request, tmp_path, monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    url = os.environ.get("PHOTOGRAPHER_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requer PostgreSQL sintético local explícito.")
    base = create_engine(url)
    assert base.url.host == "127.0.0.1" and base.url.port == 15470
    assert base.url.database == "pyp_photographer_test"
    schema = "facial_retention_test_" + uuid4().hex
    with base.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = base.execution_options(schema_translate_map={None: schema})
    try:
        create_test_schema(engine)
        ids = {key: uuid4() for key in (
            "tenant", "gallery", "client", "policy", "request", "search", "cleanup",
        )}
        instant = now()
        region = request.param == "indexed_region"
        with Session(engine) as db:
            db.add(Tenant(id=ids["tenant"]))
            db.flush()
            db.add_all([
                ParentGallery(id=ids["gallery"], tenant_id=ids["tenant"], name="Sintética"),
                Client(id=ids["client"], tenant_id=ids["tenant"], full_name="Sintética",
                       phone_e164="+5511999990000"),
            ])
            db.flush()
            db.add(GalleryFacialPolicy(
                id=ids["policy"], tenant_id=ids["tenant"], parent_gallery_id=ids["gallery"],
                model_version="model-v1", quality_version="quality-v1",
            ))
            db.flush()
            db.add(FacialSearchRequest(
                id=ids["request"], tenant_id=ids["tenant"], parent_gallery_id=ids["gallery"],
                client_id=ids["client"], policy_id=ids["policy"], status="searching",
                reference_source=request.param,
                authorization_method="direct_region" if region else "legacy",
                reference_region_id=uuid4() if region else None,
                reference_deleted_at=instant if region else None,
                consent_version=None if region else "synthetic-v1",
                subject_declaration=None if region else "adult",
                reference_locator_ciphertext=None if region else b"synthetic",
                reference_locator_nonce=None if region else b"synthetic",
                reference_key_id=None if region else "synthetic",
                legal_notice_version="notice-v1", model_version="model-v1",
                quality_version="quality-v1", index_generation=1,
                expires_at=instant - timedelta(seconds=1),
                snapshot_total=1, snapshot_ready=1, compare_total=1,
            ))
            db.flush()
            for kind in ("search", "cleanup"):
                db.add(FacialJob(
                    id=ids[kind], tenant_id=ids["tenant"], parent_gallery_id=ids["gallery"],
                    search_request_id=ids["request"], kind=kind,
                    idempotency_key="synthetic-retention-" + kind, status="processing",
                    attempts=1, lease_token=kind + "-lease",
                    lease_expires_at=instant + timedelta(seconds=120),
                ))
            db.commit()
        yield engine, ids, instant, _settings(tmp_path)
    finally:
        engine.dispose()
        with base.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        base.dispose()


@pytest.mark.parametrize("operation", ["progress", "complete"])
def test_expiry_and_search_progress_complete_without_deadlock(expiring_search, operation):
    engine, ids, instant, settings = expiring_search
    worker_has_job = Event()
    cleanup_reached_search_job = Event()
    cleanup_thread = [None]
    repository = FacialJobRepository()
    deleted_references = []

    def capture(_conn, _cursor, statement, _params, _context, _many):
        # Give progress its turn when retention reaches the competing job.
        # PostgreSQL, rather than mocked locks, arbitrates both transactions.
        if (get_ident() == cleanup_thread[0]
                and "facial_job.search_request_id =" in statement):
            cleanup_reached_search_job.set()

    def claim(kind):
        return ClaimedFacialJob(id=ids[kind], tenant_id=ids["tenant"],
                               lease_token=kind + "-lease", kind=kind)

    def progress():
        with Session(engine) as db:
            enable_domain_guard(db)
            db.execute(text("SET LOCAL statement_timeout='8s'"))
            repository._leased(db, claim("search"))
            current = db.get(FacialSearchRequest, ids["request"])
            worker_has_job.set()
            assert cleanup_reached_search_job.wait(10), "Retenção não alcançou o job."
            current.compare_done = 1
            if operation == "complete":
                current.status = "ready"
                current.completed_at = now()
                repository.complete(db, claim("search"))
            else:
                repository.progress(db, claim("search"), done=1, total=1, lease_seconds=120)

    def expire():
        class Store:
            def delete(self, **_kwargs):
                deleted_references.append(True)

        cleanup_thread[0] = get_ident()
        assert worker_has_job.wait(10)
        with Session(engine) as db:
            enable_domain_guard(db)
            db.execute(text("SET LOCAL statement_timeout='8s'"))
            process_claimed_cleanup_job(db, claim("cleanup"), repository=repository,
                                       settings=settings, reference_store=Store(), instant=instant)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = (pool.submit(progress), pool.submit(expire))
            for future in futures:
                future.result(timeout=20)
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    with Session(engine) as db:
        current = db.get(FacialSearchRequest, ids["request"])
        search = db.get(FacialJob, ids["search"])
        cleanup = db.get(FacialJob, ids["cleanup"])
        assert current.status == ("ready" if operation == "complete" else "expired")
        assert current.completed_at is not None
        assert current.compare_done == 1 and current.reference_region_id is None
        assert current.reference_deleted_at is not None
        assert current.reference_locator_ciphertext is None
        assert search.status == ("completed" if operation == "complete" else "cancelled")
        assert search.lease_token is None
        assert search.lease_expires_at is None and cleanup.status == "completed"
        assert len(deleted_references) == (1 if current.reference_source == "upload" else 0)
