from urllib.parse import urlsplit

import pyotp
import pytest
from fastapi import Response
from fastapi.testclient import TestClient

from app.auth import (
    AdminUser,
    Base,
    ParentGallery,
    Role,
    SessionLocal,
    Tenant,
    TenantAdmin,
    create_session,
    engine,
)
from app.gallery_access import issue_gallery_capability
from app.main import app

GALLERY_ORIGIN = "https://galerias.example.org"
EVENT_ORIGIN = "https://eventos.example.org"


@pytest.fixture
def gallery_config(monkeypatch):
    monkeypatch.setenv("PUBLIC_APP_ORIGIN", GALLERY_ORIGIN)
    with engine.connect() as connection:
        if engine.dialect.name == "sqlite":
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        Base.metadata.drop_all(connection)
        if engine.dialect.name == "sqlite":
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        connection.commit()
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        tenant = Tenant(canonical_host="galerias.example.org", canonical_host_status="ready")
        other = Tenant(canonical_host="outra.example.org", canonical_host_status="ready")
        db.add_all([tenant, other])
        db.flush()
        admin = AdminUser(email="fotografo@example.org", email_verified=True, password_hash="synthetic",
                          totp_secret=pyotp.random_base32())
        admin.tenant_memberships.append(TenantAdmin(tenant_id=tenant.id))
        standard = ParentGallery(tenant_id=tenant.id, name="Evento", access_mode="standard")
        invite_only = ParentGallery(tenant_id=tenant.id, name="Convite", access_mode="invite_only")
        foreign = ParentGallery(tenant_id=other.id, name="Outro evento", access_mode="standard")
        db.add_all([admin, standard, invite_only, foreign])
        db.flush()
        for gallery in (standard, invite_only, foreign):
            issue_gallery_capability(
                db, tenant_id=gallery.tenant_id, parent_gallery_id=gallery.id,
                scope="public_gallery", reconstructible=True,
            )
        galleries = standard.id, invite_only.id, foreign.id
        session_cookie = create_session(db, Response(), Role.ADMIN, admin.id, tenant_id=tenant.id)
    with TestClient(app, base_url=GALLERY_ORIGIN) as browser:
        browser.cookies.set("markina_session", session_cookie)
        yield browser, galleries


def _config_path(gallery):
    return f"/admin/parent-galleries/{gallery}/embedded-auth"


def _metadata_path(config):
    return f"{urlsplit(config['embed_url']).path}/metadata"


def test_gallery_config_requires_owner_eligible_mode_and_exact_https_origin(gallery_config):
    browser, (standard, invite_only, foreign) = gallery_config
    config_path = _config_path(standard)
    assert browser.get(config_path).json() == {
        "origin": None, "embed_url": None, "direct_url": None, "republish_required": False,
    }
    for origin in ("http://eventos.example.org", "https://*.example.org", EVENT_ORIGIN + "/evento"):
        assert browser.put(config_path, json={"origin": origin}).status_code == 422
    assert browser.put(_config_path(invite_only), json={"origin": EVENT_ORIGIN}).status_code == 409
    assert browser.put(_config_path(foreign), json={"origin": EVENT_ORIGIN}).status_code == 404

    response = browser.put(config_path, json={"origin": "https://EVENTOS.example.org:443/"})
    assert response.status_code == 200, response.text
    config = response.json()
    assert config["origin"] == EVENT_ORIGIN
    assert config["direct_url"].startswith(f"{GALLERY_ORIGIN}/?access_token=")
    assert response.headers["cache-control"] == "no-store"
    assert browser.post(config_path, json={"origin": None}).status_code == 405

    path = _metadata_path(config)
    with TestClient(app, base_url=GALLERY_ORIGIN) as visitor:
        metadata = visitor.get(path)
        assert metadata.status_code == 200
        assert metadata.headers["cache-control"] == "no-store"
        assert metadata.json() == {"origin": EVENT_ORIGIN, "direct_url": config["direct_url"]}
        assert visitor.get(path, headers={"Host": "outra.example.org"}).status_code == 404
        assert visitor.put(config_path, json={"origin": None}).status_code == 403

    assert browser.put(config_path, json={"origin": "https://eventos.example.org:65536"}).status_code == 422
    assert browser.get(config_path).json() == config


def test_link_rotation_and_disable_invalidate_previous_embeds(gallery_config):
    browser, (standard, _, _) = gallery_config
    config_path = _config_path(standard)
    original = browser.put(config_path, json={"origin": EVENT_ORIGIN}).json()
    path = _metadata_path(original)
    rotated = browser.post(f"/admin/parent-galleries/{standard}/public-link/rotate", json={})
    assert rotated.status_code == 200, rotated.text
    replacement = browser.get(config_path).json()
    assert replacement["republish_required"] is True
    assert replacement["embed_url"] != original["embed_url"]
    assert replacement["direct_url"] == rotated.json()["link"]
    assert browser.get(path).status_code == 404
    assert browser.get(_metadata_path(replacement)).status_code == 200

    response = browser.put(config_path, json={"origin": None})
    assert response.status_code == 200
    assert response.json() == {"origin": None, "embed_url": None, "direct_url": None, "republish_required": False}
    assert browser.get(_metadata_path(replacement)).status_code == 404

    reenabled = browser.put(config_path, json={"origin": EVENT_ORIGIN}).json()
    assert reenabled["embed_url"] != replacement["embed_url"]
    assert reenabled["direct_url"] == replacement["direct_url"]
    assert browser.get(_metadata_path(replacement)).status_code == 404

def test_origin_and_mode_changes_do_not_restore_old_embed(gallery_config):
    browser, (standard, _, _) = gallery_config
    path = _config_path(standard)
    original = browser.put(path, json={"origin": EVENT_ORIGIN}).json()
    updated = browser.put(path, json={"origin": "https://www.eventos.example.org"}).json()
    assert updated["embed_url"] != original["embed_url"]
    assert updated["direct_url"] == original["direct_url"]
    assert browser.get(_metadata_path(original)).status_code == 404

    settings = f"/admin/parent-galleries/{standard}/settings"
    assert browser.patch(settings, json={"access_mode": "invite_only"}).status_code == 200
    assert browser.get(_metadata_path(updated)).status_code == 404
    assert browser.patch(settings, json={"access_mode": "standard"}).status_code == 200
    assert browser.get(_metadata_path(updated)).status_code == 404
    resumed = browser.get(path).json()
    assert resumed["embed_url"] != updated["embed_url"]
    assert browser.get(_metadata_path(resumed)).status_code == 200
