"""Consultas por região com guardas reais e referências estritamente sintéticas."""

import json
from time import perf_counter
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import event, select, update
from sqlalchemy.orm import Session

from app.auth import (
    FacialJob,
    FacialRollout,
    FacialSearchCandidate,
    FacialSearchRequest,
    GalleryFacialPolicy,
    MediaDerivative,
    ParentGalleryRegistration,
    PhotoAsset,
    PhotoFaceEmbedding,
    Tenant,
)
from app.facial.crypto import FacialCipher
from app.facial.engine import _embedding_scope
from app.facial.jobs import FacialJobError, FacialJobRepository
from app.facial.search import create_search_request
from app.facial.search_worker import _authorize_comparison, process_claimed_search_job
from app.tenancy import enable_domain_guard
from tests.test_facial_search_worker import Provider, _base, _face, _settings, _vector


def test_comparison_guard_reads_policy_owner_rollout_and_lease_fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    engine, db, parent, client, folder = _base(tmp_path)
    enable_domain_guard(db)
    settings = _settings(tmp_path)
    cipher = FacialCipher(active_key_id="test", keys={"test": b"k" * 32})
    photos, region = seed_index(db, parent, folder, settings, cipher, photos=1, faces=4)
    request = region_request(db, parent, client, region, settings)
    claim = FacialJobRepository().claim_next(db, lease_seconds=120, job_class="search")
    for model, field, invalid in (
        (GalleryFacialPolicy, "status", "suspended"),
        (GalleryFacialPolicy, "index_generation", 99),
        (FacialRollout, "status", "suspended"),
        (FacialRollout, "quality_version", "other"),
        (Tenant, "status", "suspended"),
        (FacialSearchRequest, "status", "cancelled"),
    ):
        assert _authorize_comparison(db, claim, request, settings, photos[0], "a" * 64)
        with db.begin_nested() as savepoint:
            row = db.scalar(select(model))
            setattr(row, field, invalid)
            db.flush()
            with pytest.raises((FacialJobError, HTTPException)):
                _authorize_comparison(db, claim, request, settings, photos[0], "a" * 64)
            savepoint.rollback()
    with db.begin_nested() as savepoint:
        db.get(FacialJob, claim.id).lease_token = "another-claim"
        db.flush()
        with pytest.raises(FacialJobError):
            _authorize_comparison(db, claim, request, settings, photos[0], "a" * 64)
        savepoint.rollback()
    assert _authorize_comparison(db, claim, request, settings, photos[0], "a" * 64)
    db.close()
    engine.dispose()


def seed_index(db, parent, folder, settings, cipher, *, photos, faces):
    """Índice e prévias declaradas prontas, sem gerar nem acessar mídia real."""
    photo_ids = [uuid4() for _ in range(photos)]
    region_id = uuid4()
    db.add_all(PhotoAsset(
        id=photo_id, tenant_id=parent.tenant_id, parent_gallery_id=parent.id,
        folder_id=folder.id, filename="synthetic.jpg", storage_key=f"synthetic/{photo_id}.jpg",
        available=True,
    ) for photo_id in photo_ids)
    db.flush()
    for photo_id in photo_ids:
        db.add(MediaDerivative(
            tenant_id=parent.tenant_id, photo_asset_id=photo_id, variant="client_preview",
            status="ready", relative_path=f"synthetic/{photo_id}.jpg", width=640, height=480,
        ))
        fingerprint = "a" * 64
        db.add(FacialJob(
            tenant_id=parent.tenant_id, parent_gallery_id=parent.id, photo_asset_id=photo_id,
            kind="index", status="completed", idempotency_key=f"synthetic-index:{photo_id}",
            model_version=settings.model_version, quality_version=settings.quality_version,
            preview_fingerprint=fingerprint,
        ))
        envelope = cipher.encrypt(json.dumps({"embedding": _vector(1)}).encode(), scope=_embedding_scope(
            settings=settings, gallery_id=parent.id, photo_id=photo_id,
            model_version=settings.model_version, quality_version=settings.quality_version,
        ))
        db.add_all(PhotoFaceEmbedding(
            id=region_id if photo_id == photo_ids[0] and ordinal == 0 else uuid4(),
            tenant_id=parent.tenant_id, parent_gallery_id=parent.id, photo_asset_id=photo_id,
            face_ordinal=ordinal, model_id="opencv-yunet-sface", embedding_dimension=128,
            model_version=settings.model_version, quality_version=settings.quality_version,
            preview_fingerprint=fingerprint, quality_band="best",
            payload_ciphertext=envelope.ciphertext, payload_nonce=envelope.nonce, key_id=envelope.key_id,
            bbox_x=.1, bbox_y=.1, bbox_width=.2, bbox_height=.2,
        ) for ordinal in range(faces))
    db.commit()
    return photo_ids, region_id


def region_request(db, parent, client, region_id, settings):
    request = create_search_request(
        db, parent_gallery_id=parent.id, client_id=client.id,
        consent_version=None, subject_declaration=None, representation_reference=None,
        payload=b"", reference_region_id=region_id, settings=settings,
    )
    db.commit()
    return request


@pytest.mark.parametrize("photo_count,faces_per_photo", [(20, 8), (1000, 3)])
def test_region_worker_uses_bounded_database_work_with_real_guards(
    tmp_path, monkeypatch, photo_count, faces_per_photo,
):
    monkeypatch.setenv("APP_ENV", "test")
    # O relógio estável isola consultas de comparação de heartbeats dependentes
    # da velocidade da máquina. O lease usa o relógio UTC real e continua validado.
    monkeypatch.setattr("app.facial.search_worker.monotonic", lambda: 0)
    engine, db, parent, client, folder = _base(tmp_path)
    enable_domain_guard(db)
    settings = _settings(tmp_path)
    cipher = FacialCipher(active_key_id="test", keys={"test": b"k" * 32})
    photo_ids, region_id = seed_index(
        db, parent, folder, settings, cipher, photos=photo_count, faces=faces_per_photo,
    )
    request = region_request(db, parent, client, region_id, settings)
    repository = FacialJobRepository()
    claim = repository.claim_next(db, lease_seconds=120, job_class="search")
    statements = []

    def capture(_conn, _cursor, statement, _parameters, _context, _many):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    started = perf_counter()
    try:
        outcome = process_claimed_search_job(
            db, claim, repository=repository, provider=Provider([_face(_vector(1))]),
            cipher=cipher, settings=settings,
        )
    finally:
        elapsed = perf_counter() - started
        event.remove(engine, "before_cursor_execute", capture)
    assert outcome.status == "completed" and request.status == "ready"
    assert request.reference_source == "indexed_region"
    assert request.compare_done == request.compare_total == photo_count
    candidates = list(db.scalars(select(FacialSearchCandidate).where(
        FacialSearchCandidate.search_request_id == request.id)))
    assert {row.photo_asset_id for row in candidates} == set(photo_ids)
    assert all(row.client_id == client.id and row.tenant_id == parent.tenant_id for row in candidates)
    # Cada rosto mantém guardas frescos. O orçamento cobre até três roundtrips
    # por rosto, trabalho de publicação por foto e preparação/paginação limitada.
    budget = photo_count * faces_per_photo * 3 + photo_count * 8 + 100
    print(f"region: {photo_count} photos/{photo_count * faces_per_photo} faces; "
          f"{len(statements)} SQL; {elapsed:.3f}s")
    assert len(statements) <= budget
    db.close()
    engine.dispose()


@pytest.mark.parametrize("mutation", ["flush", "dml", "external"])
def test_region_revalidates_after_revocation_between_faces(tmp_path, monkeypatch, mutation):
    monkeypatch.setenv("APP_ENV", "test")
    engine, db, parent, client, folder = _base(tmp_path)
    # Permite uma transação escritora independente enquanto o consumidor lê.
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA journal_mode=WAL")
    enable_domain_guard(db)
    settings = _settings(tmp_path)
    cipher = FacialCipher(active_key_id="test", keys={"test": b"k" * 32})
    _photo_ids, region_id = seed_index(db, parent, folder, settings, cipher, photos=2, faces=4)
    region_request(db, parent, client, region_id, settings)
    repository = FacialJobRepository()
    claim = repository.claim_next(db, lease_seconds=120, job_class="search")
    registration = db.scalar(select(ParentGalleryRegistration).where(
        ParentGalleryRegistration.client_id == client.id))
    registration_id, tenant_id = registration.id, parent.tenant_id
    decrypted = []

    class RevokedCipher:
        def __getattr__(self, name):
            return getattr(cipher, name)

        def decrypt(self, envelope, *, scope):
            payload = cipher.decrypt(envelope, scope=scope)
            if scope.object_kind == "photo":
                decrypted.append(scope.object_id)
                assert len(decrypted) == 1
                if mutation == "flush":
                    registration.status = "expired"
                    db.flush()
                else:
                    statement = update(ParentGalleryRegistration).where(
                        ParentGalleryRegistration.id == registration_id,
                        ParentGalleryRegistration.tenant_id == tenant_id,
                    ).values(status="expired")
                    if mutation == "dml":
                        db.execute(statement)
                    else:
                        # A comparação mantém o lock do job, não o vínculo.
                        with Session(engine) as writer:
                            writer.execute(statement)
                            writer.commit()
            return payload

    outcome = process_claimed_search_job(
        db, claim, repository=repository, provider=Provider([_face(_vector(1))]),
        cipher=RevokedCipher(), settings=settings,
    )
    assert len(decrypted) == 1
    assert outcome.status != "completed"
    assert not list(db.scalars(select(FacialSearchCandidate)))
    db.close()
    engine.dispose()
