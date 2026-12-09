"""Contrato dos interruptores por conta usando sessão e PostgreSQL reais sintéticos."""

import asyncio
from uuid import UUID

import pytest
from fastapi import HTTPException, Response
from sqlalchemy import func, select
from starlette.requests import Request

from app import auth, main
from app.facial.crypto import FacialCipher
from app.tenant_facial_photo_options import FacialPhotoOptionsInput
from tests.test_facial_comparison_guards import seed_index
from tests.test_facial_search_worker import _jpeg, _settings
from tests.test_tenant_client_auth import client_db, graph, links, request  # noqa: F401
from tests.test_tenant_client_navigation import cookie


@pytest.fixture
def facial_context(client_db, graph, links, tmp_path, monkeypatch):  # noqa: F811
    settings = _settings(tmp_path)
    monkeypatch.setattr(main, "facial_settings_from_environment", lambda **_: settings)
    record = graph[0]
    versions = {name: getattr(settings, name) for name in (
        "model_version", "quality_version", "calibration_version", "legal_notice_version",
        "legal_basis_reference", "retention_policy_version",
    )}
    record["folder"].status = "released"
    client_db.add_all([
        auth.ParentGalleryRegistration(tenant_id=record["tenant"].id, parent_gallery_id=record["parent"].id,
                                      client_id=record["client"].id, status="active"),
        auth.GalleryFacialPolicy(tenant_id=record["tenant"].id, parent_gallery_id=record["parent"].id,
                                status="active", minor_policy_version=settings.minor_policy_version,
                                index_generation=1, **versions),
        auth.FacialRollout(tenant_id=record["tenant"].id, parent_gallery_id=record["parent"].id,
                          status="active", stage="canary", environment=settings.environment,
                          consent_version=settings.consent_version, **versions),
    ])
    client_db.commit()
    _, region = seed_index(client_db, record["parent"], record["folder"], settings,
                          FacialCipher(active_key_id="test", keys={"test": b"k" * 32}), photos=2, faces=1)
    return record, cookie(client_db, record), settings, region


def upload_request(token, settings, source, *, accepted=True, before_body=None):
    base = request(token)
    headers = list(base.scope["headers"]) + [
        (b"content-type", b"image/jpeg"),
        (b"x-facial-consent-version", settings.consent_version.encode()),
        (b"x-facial-subject-declaration", b"conditional"),
        (b"x-facial-consent-accepted", str(accepted).lower().encode()),
    ]
    if source is not None:
        headers.append((b"x-facial-photo-source", source.encode()))
    async def receive():
        if before_body:
            before_body()
        return {"type": "http.request", "body": _jpeg(), "more_body": False}
    return Request({**base.scope, "headers": headers}, receive)


def read(db, token):
    return main.admin_facial_photo_options(request(token), Response(), db)


def save(db, token, library, camera):
    return main.update_admin_facial_photo_options(FacialPhotoOptionsInput(
        facial_library_enabled=library, facial_camera_enabled=camera,
    ), request(token), Response(), db)


def test_options_persist_independently_without_cross_tenant_changes(client_db, graph, links):  # noqa: F811
    tokens = [cookie(client_db, record, auth.Role.ADMIN) for record in graph]
    assert read(client_db, tokens[0]) == {"facial_library_enabled": True, "facial_camera_enabled": True}
    for library, camera in ((False, True), (True, False), (False, False), (True, True)):
        expected = {"facial_library_enabled": library, "facial_camera_enabled": camera}
        assert save(client_db, tokens[0], library, camera) == expected
        client_db.expire_all()
        assert read(client_db, tokens[0]) == expected
        assert read(client_db, tokens[1]) == {"facial_library_enabled": True, "facial_camera_enabled": True}
    events = list(client_db.scalars(select(auth.AuditEvent).where(
        auth.AuditEvent.event == "tenant.facial_photo_options_updated")))
    assert len(events) == 4
    assert all(event.tenant_id == graph[0]["tenant"].id for event in events)
    assert {event.subject for event in events} == {
        f"library:{str(a).lower()};camera:{str(b).lower()}" for a, b in
        ((False, True), (True, False), (False, False), (True, True))}


@pytest.mark.parametrize("mode", ["client", "anonymous", "inactive_admin"])
def test_only_active_admin_can_read_or_save(client_db, graph, links, mode):  # noqa: F811
    token = cookie(client_db, graph[0], auth.Role.CLIENT if mode == "client" else auth.Role.ADMIN)
    if mode == "inactive_admin":
        for membership in client_db.scalars(select(auth.TenantAdmin).where(
            auth.TenantAdmin.admin_user_id == graph[0]["admin"].id)):
            membership.active = False
        client_db.commit()
    if mode == "anonymous":
        token = None
    for operation in (lambda: read(client_db, token), lambda: save(client_db, token, False, False)):
        with pytest.raises(HTTPException) as exc:
            operation()
        assert exc.value.status_code in {401, 403}
    assert client_db.get(auth.Tenant, graph[0]["tenant"].id).facial_library_enabled is True


def test_input_rejects_account_override_and_non_boolean_values():
    from pydantic import ValidationError
    for extra in ({"tenant_id": "other"}, {"facial_camera_enabled": "false"}):
        with pytest.raises(ValidationError):
            FacialPhotoOptionsInput(**{
                "facial_library_enabled": True, "facial_camera_enabled": True, **extra})


@pytest.mark.parametrize("library,camera", [(True, True), (False, True), (True, False), (False, False)])
@pytest.mark.parametrize("source", ["library", "camera", None, "invalid"])
def test_new_reference_gate_and_availability_matrix(client_db, facial_context, library, camera, source):  # noqa: F811
    record, token, settings, _region = facial_context
    record["tenant"].facial_library_enabled = library
    record["tenant"].facial_camera_enabled = camera
    client_db.commit()
    availability = main.public_gallery_facial_search_availability(record["parent"].id, request(token), client_db)
    assert (availability["facial_library_enabled"], availability["facial_camera_enabled"]) == (library, camera)
    allowed = (library if source == "library" else camera if source == "camera" else library and camera if source is None else False)
    before_jobs = client_db.scalar(select(func.count()).select_from(auth.FacialJob))
    upload = upload_request(token, settings, source, before_body=None if allowed else lambda: pytest.fail("Não ler referência recusada"))
    operation = main.create_public_gallery_facial_search(record["parent"].id, upload, client_db)
    if allowed:
        result = asyncio.run(operation)
        assert result["status"] == "queued"
        assert client_db.scalar(select(func.count()).select_from(auth.FacialSearchRequest)) == 1
        assert client_db.scalar(select(func.count()).select_from(auth.FacialJob)) == before_jobs + 2
    else:
        with pytest.raises(HTTPException) as exc:
            asyncio.run(operation)
        assert exc.value.status_code == (422 if source == "invalid" else 409)
        assert exc.value.headers["X-Facial-Error-Code"].startswith("photo_source_")
        assert client_db.scalar(select(func.count()).select_from(auth.FacialSearchRequest)) == 0
        assert client_db.scalar(select(func.count()).select_from(auth.FacialJob)) == before_jobs
        assert not settings.reference_root.exists()


def test_preference_changed_during_upload_rejects_before_search_and_keeps_prior(client_db, facial_context):  # noqa: F811
    from sqlalchemy.orm import Session
    record, token, settings, _region = facial_context
    prior = asyncio.run(main.create_public_gallery_facial_search(record["parent"].id,
        upload_request(token, settings, "library"), client_db))
    before_jobs = client_db.scalar(select(func.count()).select_from(auth.FacialJob))
    def disable():
        with Session(client_db.bind) as other:
            tenant = other.get(auth.Tenant, record["tenant"].id)
            tenant.facial_library_enabled = False
            other.commit()
    with pytest.raises(HTTPException) as exc:
        asyncio.run(main.create_public_gallery_facial_search(record["parent"].id,
            upload_request(token, settings, "library", before_body=disable), client_db))
    assert exc.value.status_code == 409
    client_db.rollback()
    assert client_db.scalar(select(func.count()).select_from(auth.FacialJob)) == before_jobs
    assert main.public_gallery_facial_search_result(record["parent"].id, UUID(prior["id"]), request(token), client_db)["status"] == "queued"


def test_switch_does_not_replace_consent_or_revocation_guards(client_db, facial_context):  # noqa: F811
    record, token, settings, _region = facial_context
    with pytest.raises(HTTPException) as exc:
        asyncio.run(main.create_public_gallery_facial_search(record["parent"].id,
            upload_request(token, settings, "library", accepted=False), client_db))
    assert exc.value.status_code == 409
    assert client_db.scalar(select(func.count()).select_from(auth.FacialSearchRequest)) == 0


@pytest.mark.parametrize("library,camera", [(True, True), (False, True), (True, False), (False, False)])
def test_region_search_and_worker_ignore_photo_switches(client_db, facial_context, library, camera):  # noqa: F811
    from app.facial.jobs import FacialJobRepository
    from app.facial.search_worker import process_claimed_search_job
    from tests.test_facial_search_worker import Provider, _face, _vector
    record, token, settings, region = facial_context
    record["tenant"].facial_library_enabled = library
    record["tenant"].facial_camera_enabled = camera
    client_db.commit()
    created = main.public_face_region_search(record["parent"].id,
        main.FaceRegionSearchInput(face_region_id=region), request(token), client_db)
    repository = FacialJobRepository()
    claim = repository.claim_next(client_db, lease_seconds=120, job_class="search")
    assert claim is not None
    process_claimed_search_job(client_db, claim, settings=settings,
        cipher=FacialCipher(active_key_id="test", keys={"test": b"k" * 32}),
        provider=Provider([_face(_vector(1))]), repository=repository)
    client_db.expire_all()
    result = main.public_gallery_facial_search_result(record["parent"].id, UUID(created["id"]), request(token), client_db)
    assert result["status"] == "ready" and len(result["candidates"]) == 2
    assert main.latest_public_gallery_facial_search_result(record["parent"].id, request(token), client_db)["id"] == created["id"]
    item = client_db.get(auth.FacialSearchRequest, UUID(created["id"]))
    assert item.reference_source == "indexed_region" and item.authorization_method == "direct_region"


def test_existing_upload_finishes_after_both_switches_are_disabled(client_db, facial_context):  # noqa: F811
    from app.facial.jobs import FacialJobRepository
    from app.facial.search_worker import process_claimed_search_job
    from tests.test_facial_search_worker import Provider, _face, _vector
    record, token, settings, _region = facial_context
    created = asyncio.run(main.create_public_gallery_facial_search(record["parent"].id,
        upload_request(token, settings, "camera"), client_db))
    admin = cookie(client_db, record, auth.Role.ADMIN)
    save(client_db, admin, False, False)
    repository = FacialJobRepository()
    claim = repository.claim_next(client_db, lease_seconds=120, job_class="search")
    process_claimed_search_job(client_db, claim, settings=settings,
        cipher=FacialCipher(active_key_id="test", keys={"test": b"k" * 32}),
        provider=Provider([_face(_vector(1))]), repository=repository)
    result = main.public_gallery_facial_search_result(record["parent"].id, UUID(created["id"]), request(token), client_db)
    assert result["status"] == "ready" and len(result["candidates"]) == 2
    assert main.latest_public_gallery_facial_search_result(record["parent"].id, request(token), client_db)["id"] == created["id"]


def test_foreign_availability_is_denied_and_revoked_access_stays_denied(client_db, facial_context, graph):  # noqa: F811
    record, token, settings, _region = facial_context
    with pytest.raises(HTTPException) as exc:
        main.public_gallery_facial_search_availability(graph[1]["parent"].id, request(token), client_db)
    assert exc.value.status_code == 403
    registration = client_db.scalar(select(auth.ParentGalleryRegistration).where(
        auth.ParentGalleryRegistration.client_id == record["client"].id,
        auth.ParentGalleryRegistration.parent_gallery_id == record["parent"].id))
    registration.status = "rejected"
    client_db.commit()
    with pytest.raises(HTTPException) as exc:
        asyncio.run(main.create_public_gallery_facial_search(record["parent"].id,
            upload_request(token, settings, "camera"), client_db))
    assert exc.value.status_code == 403
