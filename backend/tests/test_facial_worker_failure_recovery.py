"""Uma falha transitória não entrega a um consumidor antigo o claim de outra execução."""

from dataclasses import replace
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app.auth import (
    Client,
    FacialJob,
    FacialSearchCandidate,
    FacialSearchRequest,
    ParentGalleryRegistration,
    PhotoFaceEmbedding,
    now,
)
from app.facial import face_worker, search_worker
from app.facial.crypto import FacialCipher
from app.facial.jobs import FacialJobRepository
from app.facial.runtime import BlockingFacialWorker
from app.facial.search import cancel_search_request, create_search_request
from tests.test_facial_search_worker import (
    Provider,
    _add_photo,
    _base,
    _index_photo,
    _settings,
)


@pytest.mark.parametrize("lease_change", ["expired", "reclaimed", "cancelled"])
def test_region_worker_survives_database_error_after_claim_changes(
    tmp_path, monkeypatch, lease_change,
):
    monkeypatch.setenv("APP_ENV", "test")
    engine, setup, gallery, first_client, folder = _base(tmp_path)
    settings = replace(_settings(tmp_path), max_jobs_per_process=3 if lease_change == "expired" else 2)
    factory = sessionmaker(engine)
    cipher = FacialCipher(active_key_id="test", keys={"test": b"k" * 32})
    photo = _add_photo(setup, gallery, folder, tmp_path)
    _index_photo(setup, photo, tmp_path, settings, cipher)
    region = setup.scalar(select(PhotoFaceEmbedding).where(PhotoFaceEmbedding.photo_asset_id == photo.id))
    region.bbox_x, region.bbox_y, region.bbox_width, region.bbox_height = .1, .1, .2, .2
    second_client = Client(tenant_id=gallery.tenant_id, full_name="Outra cliente sintética",
                           phone_e164="+5511999990002")
    setup.add(second_client)
    setup.flush()
    setup.add(ParentGalleryRegistration(tenant_id=gallery.tenant_id, parent_gallery_id=gallery.id,
                                       client_id=second_client.id, status="active"))
    setup.commit()
    request_ids = []
    for client in (first_client, second_client):
        request = create_search_request(
            setup, parent_gallery_id=gallery.id, client_id=client.id,
            consent_version=None, subject_declaration=None, representation_reference=None,
            payload=b"", reference_region_id=region.id, settings=settings,
        )
        setup.commit()
        request_ids.append(request.id)
    first_request_id, second_request_id = request_ids
    first_client_id, gallery_id, photo_id = first_client.id, gallery.id, photo.id
    first_job_id = setup.scalar(select(FacialJob.id).where(
        FacialJob.search_request_id == first_request_id, FacialJob.kind == "search",
    ))
    setup.close()
    original_compare = search_worker.search_gallery_index
    fault_recorded = []
    replacement_state = []

    def compare_with_database_interruption(db, **kwargs):
        if not fault_recorded:
            fault_recorded.append(True)
            # Uma transação abortada perde seus locks antes de outro ator alterar o claim.
            # Só a fronteira de erro é injetada; claim, cancelamento e persistência são reais.
            db.rollback()
            with factory() as other:
                if lease_change == "cancelled":
                    cancel_search_request(
                        other, parent_gallery_id=gallery_id, client_id=first_client_id,
                        request_id=first_request_id, settings=settings,
                    )
                    other.commit()
                else:
                    other.get(FacialJob, first_job_id).lease_expires_at = now() - timedelta(seconds=1)
                    other.commit()
                    if lease_change == "reclaimed":
                        replacement = FacialJobRepository().claim_next(
                            other, lease_seconds=settings.job_lease_seconds, job_class="search",
                        )
                        assert replacement.id == first_job_id
                current = other.get(FacialJob, first_job_id, populate_existing=True)
                replacement_state.append((current.status, current.lease_token, current.lease_expires_at,
                                          current.attempts, current.last_error_category))
            raise OperationalError("SELECT synthetic_comparison", {}, RuntimeError("synthetic deadlock"))
        return original_compare(db, **kwargs)

    class RegionProvider(Provider):
        def __init__(self, *_paths):
            super().__init__([])

    class WakeSource:
        def brpop(self, *_args, **_kwargs):
            pytest.fail("O consumidor deveria atender os jobs já admitidos sem espera externa.")

    workers = []

    def build_worker(**kwargs):
        worker = BlockingFacialWorker(**kwargs)
        workers.append(worker)
        return worker

    monkeypatch.setattr(search_worker, "search_gallery_index", compare_with_database_interruption)
    monkeypatch.setattr(face_worker, "SessionLocal", factory)
    monkeypatch.setattr(face_worker, "facial_settings_from_environment", lambda **_kwargs: settings)
    monkeypatch.setattr(face_worker, "verify_models", lambda *_args: {"yunet": "synthetic", "sface": "synthetic"})
    monkeypatch.setattr(face_worker, "OpenCvSFaceProvider", RegionProvider)
    monkeypatch.setattr(face_worker.Redis, "from_url", lambda *_args, **_kwargs: WakeSource())
    monkeypatch.setattr(face_worker, "process_next_search_notification", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(face_worker, "BlockingFacialWorker", build_worker)
    try:
        face_worker.main("search")
        assert workers[0].processed_jobs == settings.max_jobs_per_process
        with factory() as observed:
            second = observed.get(FacialSearchRequest, second_request_id)
            assert second.status == "ready" and second.completed_at is not None
            assert observed.scalar(select(FacialJob.status).where(
                FacialJob.search_request_id == second.id, FacialJob.kind == "search",
            )) == "completed"
            assert list(observed.scalars(select(FacialSearchCandidate.photo_asset_id).where(
                FacialSearchCandidate.search_request_id == second.id,
                FacialSearchCandidate.client_id == second.client_id,
            ))) == [photo_id]
            first = observed.get(FacialJob, first_job_id)
            if lease_change == "expired":
                assert first.status == "completed" and first.attempts == 2
                assert observed.get(FacialSearchRequest, first_request_id).status == "ready"
            else:
                assert (first.status, first.lease_token, first.lease_expires_at,
                        first.attempts, first.last_error_category) == replacement_state[0]
                assert observed.scalar(select(FacialSearchCandidate.id).where(
                    FacialSearchCandidate.search_request_id == first_request_id,
                )) is None
    finally:
        engine.dispose()
