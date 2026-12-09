"""Cliques concorrentes em PostgreSQL sintético com isolamento de duas contas."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from time import perf_counter
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.auth import (
    Client,
    FacialJob,
    FacialRollout,
    FacialSearchCandidate,
    FacialSearchRequest,
    GalleryFacialPolicy,
    ParentGallery,
    ParentGalleryRegistration,
    PhotoFolder,
    Tenant,
    now,
)
from app.facial.crypto import FacialCipher
from app.facial.jobs import FacialJobRepository
from app.facial.search_worker import process_claimed_search_job
from app.tenancy import enable_domain_guard
from tests.schema_fixtures import create_test_schema
from tests.test_facial_comparison_guards import region_request, seed_index
from tests.test_facial_search_worker import Provider, _face, _settings, _vector


@pytest.mark.parametrize("client_count", [8, 100])
def test_concurrent_region_clients_keep_results_and_expiry_isolated(tmp_path, monkeypatch, client_count):
    monkeypatch.setenv("APP_ENV", "test")
    url = os.environ.get("PHOTOGRAPHER_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requer PostgreSQL sintético local explícito.")
    base = create_engine(url, pool_size=8, max_overflow=4)
    assert base.url.host == "127.0.0.1" and base.url.port == 15470
    assert base.url.database == "pyp_photographer_test"
    schema = "facial_region_load_" + uuid4().hex
    with base.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = base.execution_options(schema_translate_map={None: schema})
    try:
        create_test_schema(engine)
        settings = _settings(tmp_path)
        cipher = FacialCipher(active_key_id="test", keys={"test": b"k" * 32})
        groups = []
        for _ in range(2):
            tenant_id = uuid4()
            with Session(engine) as db:
                db.add(Tenant(id=tenant_id))
                db.commit()
            db = Session(engine)
            parent = ParentGallery(tenant_id=tenant_id, name="Sintética")
            first_client = Client(tenant_id=tenant_id, full_name="Sintética", phone_e164="+5511999999998")
            db.add_all([parent, first_client])
            db.flush()
            folder = PhotoFolder(tenant_id=tenant_id, parent_gallery_id=parent.id,
                                 name="Fotos", status="released", purpose="content")
            versions = {name: getattr(settings, name) for name in (
                "model_version", "quality_version", "calibration_version", "legal_notice_version",
                "legal_basis_reference", "retention_policy_version",
            )}
            db.add_all([folder,
                ParentGalleryRegistration(tenant_id=tenant_id, parent_gallery_id=parent.id,
                                          client_id=first_client.id, status="active"),
                GalleryFacialPolicy(tenant_id=tenant_id, parent_gallery_id=parent.id, status="active",
                                    minor_policy_version=settings.minor_policy_version, index_generation=1, **versions),
                FacialRollout(tenant_id=tenant_id, parent_gallery_id=parent.id, environment="test",
                              status="active", stage="canary", consent_version=settings.consent_version, **versions),
            ])
            db.commit()
            photos, region = seed_index(db, parent, folder, settings, cipher, photos=8, faces=2)
            clients = [first_client.id]
            for n in range(client_count // 2 - 1):
                client = Client(id=uuid4(), tenant_id=tenant_id, full_name="Sintética",
                                phone_e164=f"+551188888{n:04}")
                db.add(client)
                db.flush()
                db.add(ParentGalleryRegistration(tenant_id=tenant_id, parent_gallery_id=parent.id,
                                                 client_id=client.id, status="active"))
                clients.append(client.id)
            db.commit()
            groups.extend((tenant_id, parent.id, client, region, set(photos)) for client in clients)
            db.close()

        def admit(group):
            tenant_id, gallery_id, client_id, region, _photos = group
            with Session(engine) as db:
                enable_domain_guard(db)
                class Identity:
                    def __init__(self, identifier):
                        self.id = identifier
                request = region_request(db, Identity(gallery_id), Identity(client_id), region, settings)
                assert request.reference_source == "indexed_region" and request.tenant_id == tenant_id
                return request.id, group

        started = perf_counter()
        with ThreadPoolExecutor(max_workers=8) as pool:
            admitted = list(pool.map(admit, groups))
        repository = FacialJobRepository()
        claims = {}
        with Session(engine) as db:
            enable_domain_guard(db)
            for _ in admitted:
                claim = repository.claim_next(db, lease_seconds=600, job_class="search")
                assert claim is not None
                job = db.get(FacialJob, claim.id)
                claims[job.search_request_id] = claim
            # One client's deadline expires; it must not terminate other jobs.
            expired_id = admitted[0][0]
            db.get(FacialSearchRequest, expired_id).expires_at = now() - timedelta(seconds=1)
            db.commit()

        def process(item):
            request_id, group = item
            tenant_id, gallery_id, client_id, _region, photos = group
            with Session(engine) as db:
                enable_domain_guard(db)
                began = perf_counter()
                process_claimed_search_job(db, claims[request_id], repository=repository,
                                          provider=Provider([_face(_vector(1))]), cipher=cipher, settings=settings)
                request = db.get(FacialSearchRequest, request_id, populate_existing=True)
                candidates = list(db.scalars(select(FacialSearchCandidate).where(
                    FacialSearchCandidate.search_request_id == request_id)))
                if request_id == expired_id:
                    assert request.status == "expired" and candidates == []
                else:
                    assert request.status == "ready", db.get(FacialJob, claims[request_id].id).last_error_category
                    assert {c.photo_asset_id for c in candidates} == photos
                    assert all(c.tenant_id == tenant_id and c.parent_gallery_id == gallery_id
                               and c.client_id == client_id for c in candidates)
                return perf_counter() - began

        with ThreadPoolExecutor(max_workers=4) as pool:
            durations = sorted(pool.map(process, admitted))
        elapsed = perf_counter() - started
        print(f"{client_count} region clients, 2 tenants: {elapsed:.2f}s total; "
              f"processing p50={durations[client_count // 2 - 1]:.2f}s "
              f"p95={durations[max(0, int(client_count * .95) - 1)]:.2f}s")
        with Session(engine) as db:
            assert len(list(db.scalars(select(FacialSearchRequest)))) == client_count
    finally:
        with base.begin() as conn:
            conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        base.dispose()
