import base64
import os
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from io import BytesIO
from time import perf_counter
from uuid import UUID, uuid4

import pyotp
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import (
    AdminUser,
    AuditEvent,
    AuthChallenge,
    AuthSession,
    Base,
    BrandingSettings,
    Client,
    ClientPhone,
    DerivedGallery,
    DerivedGalleryMembership,
    DerivedGalleryPhoto,
    FolderClientGrant,
    GalleryClientState,
    GalleryReopeningRequest,
    GlobalPixSettings,
    MediaArchiveCycle,
    MediaArchiveObject,
    MediaDerivative,
    MediaJob,
    ParentGallery,
    ParentGalleryRegistration,
    PaymentCommunication,
    PaymentNotificationOutbox,
    PhotoAsset,
    PhotoComment,
    PhotoFavorite,
    PhotoFolder,
    PhotoSelection,
    PhotoView,
    PriceRule,
    SaleOrder,
    SaleOrderItem,
    SessionLocal,
    engine,
    now,
    password_hasher,
    token_hash,
)
from app.canonical_selection import select_canonical_photo, unselect_canonical_photo
from app.checkout import create_pending_checkout
from app.client_commerce import client_carts_by_gallery_payload
from app.folder_access import (
    folder_archive_eligible_at,
    folder_browsing_clause,
    folder_effective_expiries_by_id,
    folder_effective_expiry,
    folder_media_access_by_id,
    folder_selected_media_preview_allowed,
    folder_selection_checkout_allowed,
)
from app.gallery_access import issue_gallery_capability
from app.global_pix import normalize_configuration
from app.main import _purchased_photos_content_disposition, app
from app.media import generate_derivatives
from app.private_derivation import derive_admin_gallery, ensure_private_photo_reference
from tests.tenant_fixtures import (
    FIXTURE_TENANT_ID,
    fixture_admin,
    fixture_unmetered_owner,
    fresh_totp_code,
)

VALID_PIX_A = "0002015204000053039865802BR5907MARKINA6009SAO PAULO6304BE17"
VALID_PIX_B = "0002015204000053039865802BR5908OUTRAFOT6009SAO PAULO6304FC65"


def enable_sqlite_foreign_keys_on_checkout(dbapi_connection, _connection_record, _connection_proxy):
    # Legacy SQLite fixtures may toggle FK enforcement to rebuild cyclic schemas.
    # Reapply it for every pooled checkout, including TestClient worker threads.
    if engine.dialect.name == "sqlite":
        if dbapi_connection.in_transaction:
            dbapi_connection.rollback()
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA foreign_keys")
            if cursor.fetchone()[0] != 1:
                raise RuntimeError("SQLite foreign-key enforcement was not enabled on checkout.")
        finally:
            cursor.close()


@pytest.fixture(scope="module", autouse=True)
def sqlite_foreign_keys_for_gallery_module():
    if engine.dialect.name != "sqlite":
        yield
        return
    event.listen(engine, "checkout", enable_sqlite_foreign_keys_on_checkout)
    try:
        yield
    finally:
        event.remove(engine, "checkout", enable_sqlite_foreign_keys_on_checkout)


@pytest.fixture(autouse=True)
def clean_database():
    # Other SQLite suites can disable FK enforcement on thread-local pooled
    # connections while rebuilding a schema. Start every case with fresh
    # connections so app requests cannot inherit that connection state.
    engine.dispose()
    with engine.connect() as connection:
        if engine.dialect.name == "sqlite":
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        Base.metadata.drop_all(connection)
        if engine.dialect.name == "sqlite":
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        connection.commit()
    Base.metadata.create_all(engine)
    if engine.dialect.name == "sqlite":
        with engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            foreign_keys = connection.exec_driver_sql(
                "PRAGMA foreign_key_list('photo_asset')"
            ).fetchall()
            assert any(row[2] == "photo_folder" for row in foreign_keys)
    yield


@pytest.fixture
def client():
    set_test_global_pix()
    with TestClient(app) as test_client:
        yield test_client


def set_test_global_pix(copy_paste=VALID_PIX_A, instructions=None):
    """Configuração sintética explícita para os fluxos comerciais desta suíte."""
    with SessionLocal() as db:
        admin = db.scalar(select(AdminUser).where(AdminUser.email == "foto@markina.test"))
        if not admin:
            admin = fixture_admin(AdminUser(email="foto@markina.test", email_verified=True,
                              password_hash=password_hasher.hash("senha-segura"),
                              totp_secret=pyotp.random_base32()))
            db.add(admin)
            db.flush()
        fixture_unmetered_owner(db, admin)
        settings = db.scalar(select(GlobalPixSettings))
        if not settings:
            settings = GlobalPixSettings(tenant_id=FIXTURE_TENANT_ID, admin_user_id=admin.id, version=1)
            db.add(settings)
        for key, value in normalize_configuration({"copy_paste": copy_paste, "instructions": instructions}).items():
            setattr(settings, key, value)
        db.commit()


def authenticate_admin(client: TestClient) -> None:
    with SessionLocal() as db:
        admin = db.scalar(select(AdminUser).where(AdminUser.email == "foto@markina.test"))
        if not admin:
            admin = fixture_admin(AdminUser(
                email="foto@markina.test",
                password_hash=password_hasher.hash("senha-segura"),
                email_verified=True,
                totp_secret=pyotp.random_base32(),
            ))
            db.add(admin)
            db.flush()
        fixture_unmetered_owner(db, admin)
        db.commit()
    challenge = client.post(
        "/auth/admin/password", json={"email": "foto@markina.test", "password": "senha-segura"}
    ).json()["challenge_id"]
    authenticated = client.post(
        "/auth/admin/totp", json={"challenge_id": challenge, "code": fresh_totp_code(admin)}
    )
    assert authenticated.status_code == 200
    cookie_name = os.getenv("SESSION_COOKIE_NAME", "markina_session")
    # O TestClient usa HTTP e não envia o cookie Secure emitido pelo fluxo de login.
    session_cookie = next(
        (cookie for cookie in client.cookies.jar if cookie.name == cookie_name), None
    )
    assert session_cookie is not None
    session_cookie.secure = False


def authenticate_client(client: TestClient, phone: str) -> None:
    # Fixture de autorização do domínio; OTP por link é coberto na suíte de auth.
    from fastapi import Response

    from app.auth import Role, create_session

    with SessionLocal() as db:
        person = db.scalar(select(Client).where(Client.tenant_id == FIXTURE_TENANT_ID,
                                                Client.phone_e164 == phone))
        assert person is not None, "A fixture deve persistir a cliente antes da sessão."
        value = create_session(db, Response(), Role.CLIENT, person.id, tenant_id=FIXTURE_TENANT_ID)
        db.commit()
    client.cookies.set("markina_session", value)


def test_admin_manages_and_simulates_versioned_progressive_pricing_presets(
    client: TestClient,
) -> None:
    authenticate_admin(client)
    payload = {
        "code": "01",
        "name": "Tabela escolar",
        "tiers": [
            {"minimum_quantity": 1, "maximum_quantity": 30, "unit_price_cents": 700},
            {"minimum_quantity": 31, "maximum_quantity": None, "unit_price_cents": 600},
        ],
    }

    created = client.post("/admin/pricing-presets", json=payload)
    assert created.status_code == 201
    preset_id = created.json()["id"]
    assert created.json()["label"] == "01 — Tabela escolar"
    assert created.json()["version"] == 1
    assert client.post("/admin/pricing-presets", json=payload).status_code == 409

    simulated = client.get(
        f"/admin/pricing-presets/{preset_id}/quote", params={"quantity": 60}
    )
    assert simulated.status_code == 200
    assert simulated.json()["total_cents"] == 39000
    assert simulated.json()["savings_cents"] == 3000
    assert [item["subtotal_cents"] for item in simulated.json()["parcels"]] == [
        21000,
        18000,
    ]

    payload["name"] = "Tabela escolar revisada"
    payload["tiers"][1]["unit_price_cents"] = 550
    updated = client.put(f"/admin/pricing-presets/{preset_id}", json=payload)
    assert updated.status_code == 200
    assert updated.json()["version"] == 2
    assert updated.json()["label"] == "01 — Tabela escolar revisada"

    invalid = client.put(
        f"/admin/pricing-presets/{preset_id}",
        json={
            **payload,
            "tiers": [
                {
                    "minimum_quantity": 1,
                    "maximum_quantity": 30,
                    "unit_price_cents": 600,
                },
                {
                    "minimum_quantity": 31,
                    "maximum_quantity": None,
                    "unit_price_cents": 700,
                },
            ],
        },
    )
    assert invalid.status_code == 422
    assert client.get("/admin/pricing-presets").json()["presets"][0]["version"] == 2

    deactivated = client.delete(f"/admin/pricing-presets/{preset_id}")
    assert deactivated.status_code == 200
    assert deactivated.json()["active"] is False
    assert client.get("/admin/pricing-presets").json()["presets"] == []
    listed = client.get(
        "/admin/pricing-presets", params={"include_inactive": "true"}
    )
    assert listed.json()["presets"][0]["version"] == 2

    reactivated = client.post(f"/admin/pricing-presets/{preset_id}/activate")
    assert reactivated.status_code == 200
    assert reactivated.json()["active"] is True
    assert reactivated.json()["version"] == 2
    assert reactivated.json()["tiers"] == listed.json()["presets"][0]["tiers"]
    assert client.get("/admin/pricing-presets").json()["presets"][0]["id"] == preset_id

    idempotent = client.post(f"/admin/pricing-presets/{preset_id}/activate")
    assert idempotent.status_code == 200
    assert idempotent.json()["version"] == 2


def test_public_gallery_materializes_pricing_preset_and_requires_legacy_conversion(
    client: TestClient,
) -> None:
    authenticate_admin(client)
    preset = client.post(
        "/admin/pricing-presets",
        json={
            "code": "02",
            "name": "Tabela eventos",
            "tiers": [
                {
                    "minimum_quantity": 1,
                    "maximum_quantity": 30,
                    "unit_price_cents": 700,
                },
                {
                    "minimum_quantity": 31,
                    "maximum_quantity": None,
                    "unit_price_cents": 600,
                },
            ],
        },
    ).json()
    parent_id = client.post(
        "/admin/parent-galleries", json={"name": "Galeria com snapshot"}
    ).json()["id"]

    saved = client.put(
        f"/admin/parent-galleries/{parent_id}/pricing",
        json={
            "pricing_mode": "progressive",
            "progressive_pricing_preset_id": preset["id"],
        },
    )
    assert saved.status_code == 200
    assert saved.json()["pricing_snapshot"]["preset_version"] == 1
    assert saved.json()["tiers"][1]["unit_price_cents"] == 600

    changed_payload = {
        "code": "02",
        "name": "Tabela eventos revisada",
        "tiers": [
            {"minimum_quantity": 1, "maximum_quantity": 30, "unit_price_cents": 700},
            {"minimum_quantity": 31, "maximum_quantity": None, "unit_price_cents": 500},
        ],
    }
    assert client.put(
        f"/admin/pricing-presets/{preset['id']}", json=changed_payload
    ).status_code == 200
    unchanged = client.get(f"/admin/parent-galleries/{parent_id}/pricing").json()
    assert unchanged["pricing_snapshot"]["preset_version"] == 1
    assert unchanged["tiers"][1]["unit_price_cents"] == 600

    with SessionLocal() as db:
        gallery = db.get(ParentGallery, UUID(parent_id))
        gallery.pricing_mode = "legacy_volume"
        gallery.pricing_review_required = True
        db.commit()
    blocked = client.put(
        f"/admin/parent-galleries/{parent_id}/pricing",
        json={"pricing_mode": "fixed", "fixed_unit_price_cents": 800},
    )
    assert blocked.status_code == 409
    converted = client.put(
        f"/admin/parent-galleries/{parent_id}/pricing",
        json={
            "pricing_mode": "fixed",
            "fixed_unit_price_cents": 800,
            "confirm_legacy_conversion": True,
        },
    )
    assert converted.status_code == 200
    assert converted.json()["pricing_mode"] == "fixed"
    assert converted.json()["pricing_review_required"] is False


def test_gallery_pricing_reads_global_pix_and_rejects_legacy_writes(client):
    authenticate_admin(client)
    parent_id = client.post("/admin/parent-galleries", json={"name": "Galeria PIX"}).json()["id"]
    settings = client.get(f"/admin/parent-galleries/{parent_id}/pricing").json()["pix"]
    assert settings["scope"] == "global"
    assert settings["checkout_available"] is True
    assert settings["qr_png_data_url"].startswith("data:image/png;base64,")
    assert "copy_paste" not in settings
    for legacy in ({}, {"copy_paste": VALID_PIX_A}, {"copy_paste": "invalid"}):
        response = client.put(f"/admin/parent-galleries/{parent_id}/pricing", json={
            "pricing_mode": "fixed", "fixed_unit_price_cents": 700, "pix": legacy,
        })
        assert response.status_code == 422


def test_cart_and_checkout_share_progressive_quote_and_freeze_all_terms(
    client: TestClient,
) -> None:
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Progressiva", phone_e164="+5511555554991")
        db.add(owner)
        db.commit()
        owner_id = owner.id
    gallery_id, first_photo_id = create_gallery_for_client(client, owner)
    with SessionLocal() as db:
        gallery = db.get(DerivedGallery, gallery_id)
        parent_id = gallery.parent_gallery_id
        first_photo = db.get(PhotoAsset, first_photo_id)
        second_photo = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent_id,
            folder_id=first_photo.folder_id,
            filename="IMG_0002.jpg",
            storage_key="events/one/img-0002.jpg",
        )
        db.add(second_photo)
        db.flush()
        db.add(DerivedGalleryPhoto(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=gallery_id, photo_asset_id=second_photo.id))
        db.add_all(
            [
                PhotoSelection(tenant_id=FIXTURE_TENANT_ID,
                    derived_gallery_id=gallery_id,
                    photo_asset_id=first_photo_id,
                    client_id=owner_id,
                ),
                PhotoSelection(tenant_id=FIXTURE_TENANT_ID,
                    derived_gallery_id=gallery_id,
                    photo_asset_id=second_photo.id,
                    client_id=owner_id,
                ),
            ]
        )
        db.commit()

    authenticate_admin(client)
    preset = client.post(
        "/admin/pricing-presets",
        json={
            "code": "03",
            "name": "Progressiva curta",
            "tiers": [
                {"minimum_quantity": 1, "maximum_quantity": 1, "unit_price_cents": 700},
                {"minimum_quantity": 2, "maximum_quantity": None, "unit_price_cents": 600},
            ],
        },
    ).json()
    pix_code = "0002015204000053039865802BR5907MARKINA6009SAO PAULO6304BE17"
    configured = client.put(
        f"/admin/parent-galleries/{parent_id}/pricing",
        json={
            "pricing_mode": "progressive",
            "progressive_pricing_preset_id": preset["id"],
        },
    )
    assert configured.status_code == 200

    client.cookies.clear()
    authenticate_client(client, "+5511555554991")
    cart = client.get(f"/gallery/{gallery_id}/cart")
    assert cart.status_code == 200
    assert cart.json()["total_cents"] == 1300
    assert cart.json()["savings_cents"] == 100
    assert [parcel["subtotal_cents"] for parcel in cart.json()["parcels"]] == [700, 600]

    first_checkout = client.post(
        f"/gallery/{gallery_id}/checkout",
        json={"idempotency_key": "progressive-checkout-0001"},
    )
    repeated_checkout = client.post(
        f"/gallery/{gallery_id}/checkout",
        json={"idempotency_key": "progressive-checkout-0001"},
    )
    assert first_checkout.status_code == repeated_checkout.status_code == 201
    assert first_checkout.json() == repeated_checkout.json()
    order_id = first_checkout.json()["id"]
    frozen = client.get(f"/gallery/{gallery_id}/orders/{order_id}")
    assert frozen.status_code == 200
    assert frozen.json()["price_rule"]["preset_code"] == "03"
    assert frozen.json()["price_rule"]["savings_cents"] == 100
    assert frozen.json()["price_rule"]["total_cents"] == 1300
    assert sorted(item["unit_price_cents"] for item in frozen.json()["items"]) == [600, 700]
    assert frozen.json()["pix"]["copy_paste"] == pix_code
    assert frozen.json()["pix"]["qr_png_data_url"].startswith("data:image/png;base64,")
    assert all(
        item["preview_url"]
        == f"/gallery/{gallery_id}/photos/{item['photo_id']}/preview"
        for item in frozen.json()["items"]
    )


def test_branding_public_defaults_and_admin_plain_text_update(client: TestClient) -> None:
    public = client.get("/branding")
    assert public.status_code == 200
    assert public.json()["login_title"] == "Sua galeria, do seu jeito."
    assert client.get("/admin/branding").status_code == 403

    authenticate_admin(client)
    updated = client.patch(
        "/admin/branding",
        json={
            "login_title": "Acesso da sua galeria",
            "login_intro": "Fotos selecionadas com cuidado.",
            "login_helper": "Informe seus dados para continuar.",
        },
    )
    assert updated.status_code == 200
    assert client.get("/branding").json()["login_title"] == "Acesso da sua galeria"
    rejected = client.patch(
        "/admin/branding",
        json={
            "login_title": "<script>alert(1)</script>",
            "login_intro": "Texto",
            "login_helper": "Ajuda",
        },
    )
    assert rejected.status_code == 422


def branding_image_bytes(image_format: str = "PNG", size: tuple[int, int] = (64, 64)) -> bytes:
    body = BytesIO()
    Image.new("RGB", size, color=(40, 80, 60)).save(body, format=image_format)
    return body.getvalue()


def test_branding_assets_require_admin_and_validate_storage(client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("BRANDING_ASSETS_ROOT", str(tmp_path / "branding"))
    image = branding_image_bytes()
    assert client.put("/admin/branding/logo", content=image, headers={"content-type": "image/png"}).status_code == 403

    authenticate_admin(client)
    for asset in ("logo", "app-icon", "favicon"):
        response = client.put(f"/admin/branding/{asset}", content=image, headers={"content-type": "image/png"})
        assert response.status_code == 200
        assert response.json()[f"{asset.replace('-', '_')}_url"] == f"/branding/{asset}"
        public = client.get(f"/branding/{asset}")
        assert public.status_code == 200
        assert public.headers["content-type"].startswith("image/png")
        assert public.content == image

    assert client.put("/admin/branding/logo", content=image, headers={"content-type": "image/jpeg"}).status_code == 415
    assert client.put("/admin/branding/favicon", content=branding_image_bytes("JPEG"), headers={"content-type": "image/jpeg"}).status_code == 422
    assert client.put("/admin/branding/logo", content=branding_image_bytes(size=(8, 8)), headers={"content-type": "image/png"}).status_code == 422


def test_uploaded_app_icon_sizes_preserve_art_and_update(client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("BRANDING_ASSETS_ROOT", str(tmp_path / "branding"))
    authenticate_admin(client)
    image = branding_image_bytes(size=(128, 64))
    assert client.put("/admin/branding/app-icon", content=image, headers={"content-type": "image/png"}).status_code == 200
    for size in (180, 192, 512):
        response = client.get(f"/branding/app-icon?size={size}")
        assert response.status_code == 200
        assert response.headers["cache-control"] == "private, no-store"
        with Image.open(BytesIO(response.content)) as rendered:
            assert rendered.size == (size, size)
            assert rendered.getpixel((0, 0))[3] == 0
            assert rendered.getpixel((size // 2, size // 2)) == (40, 80, 60, 255)
    assert client.get("/branding/app-icon").content == image
    assert client.get("/branding/app-icon?size=9999").status_code == 422
    changed = branding_image_bytes(size=(32, 32))
    client.put("/admin/branding/favicon", content=image, headers={"content-type": "image/png"})
    client.put("/admin/branding/favicon", content=changed, headers={"content-type": "image/png"})
    response = client.get("/branding/favicon")
    assert response.content == changed
    assert response.headers["cache-control"] == "private, no-store"


def test_persistent_branding_new_client_keeps_hashes_preferences_and_missing_fallback(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path,
) -> None:
    from hashlib import sha256

    root = tmp_path / "persistent-branding"
    monkeypatch.setenv("BRANDING_ASSETS_ROOT", str(root))
    authenticate_admin(client)
    client.patch("/admin/branding", json={
        "login_title": "Preferência preservada", "login_intro": "Introdução", "login_helper": "Ajuda",
    })
    expected = {}
    for asset in ("logo", "app-icon", "favicon"):
        body = branding_image_bytes(size=(96, 64))
        response = client.put(f"/admin/branding/{asset}", content=body,
                              headers={"content-type": "image/png"})
        assert response.status_code == 200
        expected[asset] = sha256(body).hexdigest()
    with TestClient(app) as fresh_client:
        assert fresh_client.get("/branding/logo").status_code == 404
        authenticate_admin(fresh_client)
        for asset, hashed in expected.items():
            response = fresh_client.get(f"/branding/{asset}")
            assert response.status_code == 200
            assert sha256(response.content).hexdigest() == hashed
        assert fresh_client.get("/branding").json()["login_title"] == "Preferência preservada"
        (root / "tenants" / str(FIXTURE_TENANT_ID) / "branding" / f"favicon-{expected['favicon']}.png").unlink()
        assert fresh_client.get("/branding/favicon").status_code == 404
        assert fresh_client.get("/branding/logo").status_code == 200
    with SessionLocal() as db:
        settings = db.scalar(select(BrandingSettings))
        assert settings.favicon_key == f"tenants/{FIXTURE_TENANT_ID}/branding/favicon-{expected['favicon']}.png"
        assert settings.login_title == "Preferência preservada"


def test_global_visual_protection_requeues_existing_derivatives(client: TestClient) -> None:
    assert client.patch("/admin/branding/protection", json={
        "watermark_text": "NÃO AUTORIZADA", "watermark_font": "serif", "watermark_color": "#112233", "watermark_size": 30, "watermark_direction": "horizontal",
    }).status_code == 403
    assert "watermark_text" not in client.get("/branding").json()
    authenticate_admin(client)
    with SessionLocal() as db:
        gallery = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Galeria protegida")
        db.add(gallery)
        db.flush()
        folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=gallery.id, name="Lote")
        db.add(folder)
        db.flush()
        photo = PhotoAsset(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=gallery.id, folder_id=folder.id, filename="foto.jpg", storage_key="lote/foto.jpg")
        db.add(photo)
        db.flush()
        db.add(MediaJob(tenant_id=FIXTURE_TENANT_ID, photo_asset_id=photo.id, status="completed"))
        db.add(MediaDerivative(tenant_id=FIXTURE_TENANT_ID, photo_asset_id=photo.id, variant="client_preview", relative_path=f"{photo.id}/client_preview.jpg", status="ready"))
        db.commit()
        photo_id = photo.id

    response = client.patch("/admin/branding/protection", json={
        "watermark_text": "FOTÓGRAFA • PRÉVIA",
        "watermark_font": "serif",
        "watermark_color": "#112233",
        "watermark_size": 30,
        "watermark_direction": "horizontal",
        "watermark_opacity": 60,
        "watermark_position": "bottom-center",
        "watermark_shadow": False,
        "watermark_security_lines": True,
    })
    assert response.status_code == 200
    assert response.json()["watermark_text"] == "FOTÓGRAFA • PRÉVIA"
    assert response.json()["watermark_opacity"] == 60
    assert response.json()["watermark_position"] == "bottom-center"
    assert response.json()["watermark_shadow"] is False
    assert response.json()["watermark_security_lines"] is True
    with SessionLocal() as db:
        settings = db.scalar(select(BrandingSettings).limit(1))
        job = db.scalar(select(MediaJob).where(MediaJob.photo_asset_id == photo_id))
        derivative = db.scalar(select(MediaDerivative).where(MediaDerivative.photo_asset_id == photo_id, MediaDerivative.variant == "client_preview"))
        assert settings and settings.watermark_font == "serif"
        assert job and job.status == "queued"
        assert derivative and derivative.status == "queued"
    assert client.patch("/admin/branding/protection", json={
        "watermark_text": "   ", "watermark_font": "serif", "watermark_color": "#112233", "watermark_size": 30, "watermark_direction": "horizontal",
    }).status_code == 422


def test_derivative_generation_uses_global_visual_protection(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    source_root = tmp_path / "source"
    derivatives_root = tmp_path / "derivatives"
    source = source_root / "lote" / "foto.jpg"
    source.parent.mkdir(parents=True)
    Image.new("RGB", (640, 480), color=(30, 60, 90)).save(source, format="JPEG")
    monkeypatch.setenv("MEDIA_SOURCE_ROOT", str(source_root))
    monkeypatch.setenv("MEDIA_DERIVATIVES_ROOT", str(derivatives_root))
    observed: list[str | None] = []

    def record_settings(image: Image.Image, settings: BrandingSettings | None) -> Image.Image:
        observed.append(settings.watermark_text if settings else None)
        return image

    monkeypatch.setattr("app.media.watermark", record_settings)
    with SessionLocal() as db:
        db.add(BrandingSettings(tenant_id=FIXTURE_TENANT_ID, watermark_text="PROTEÇÃO GLOBAL"))
        gallery = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Galeria", watermark_text="VALOR LOCAL LEGADO")
        db.add(gallery)
        db.flush()
        folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=gallery.id, name="Lote")
        db.add(folder)
        db.flush()
        photo = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=gallery.id,
            folder_id=folder.id,
            filename="foto.jpg",
            storage_key="lote/foto.jpg",
        )
        db.add(photo)
        db.commit()
        generate_derivatives(db, photo)

    assert observed == ["PROTEÇÃO GLOBAL"]


def register_legacy_photo(client, path, *, json):
    """Registra pela chave HTTP válida e prepara explicitamente o corpus legado."""
    payload = dict(json)
    folder_id = UUID(path.split("/")[3])
    with SessionLocal() as db:
        folder = db.get(PhotoFolder, folder_id)
        assert folder.tenant_id == FIXTURE_TENANT_ID
        prefix = f"private/{folder.derived_gallery_id}" if folder.derived_gallery_id else str(folder.parent_gallery_id)
        payload["storage_key"] = f"{prefix}/{folder_id}/{payload['filename']}"
    response = client.post(path, json=payload)
    if response.status_code == 201:
        with SessionLocal() as db:
            photo = db.get(PhotoAsset, UUID(response.json()["id"]))
            photo.storage_key = json["storage_key"]
            db.commit()
    return response


def create_folder_photo(
    client: TestClient,
    parent_id: UUID,
    *,
    folder_name: str = "Rodada 1",
    filename: str = "IMG_0001.jpg",
    storage_key: str = "events/one/img-0001.jpg",
    ready: bool = False,
) -> tuple[UUID, UUID]:
    folder_id = UUID(
        client.post(
            f"/admin/parent-galleries/{parent_id}/folders",
            json={"name": folder_name, "access_duration_days": 7},
        ).json()["id"]
    )
    photo_id = UUID(
        client.post(
            f"/admin/photo-folders/{folder_id}/photos",
            json={"filename": filename, "storage_key": f"{parent_id}/{folder_id}/{filename}"},
        ).json()["id"]
    )
    # O corpus legado preserva suas keys históricas; o cadastro HTTP usa key lógica válida.
    with SessionLocal() as db:
        db.get(PhotoAsset, photo_id).storage_key = storage_key
        db.commit()
    if ready:
        mark_photo_ready(photo_id)
    return folder_id, photo_id


def mark_photo_ready(photo_id: UUID) -> None:
    with SessionLocal() as db:
        if not db.scalar(select(MediaJob).where(MediaJob.photo_asset_id == photo_id)):
            db.add(MediaJob(tenant_id=FIXTURE_TENANT_ID, photo_asset_id=photo_id, status="completed", attempts=1))
        if not db.scalar(
            select(MediaDerivative).where(
                MediaDerivative.photo_asset_id == photo_id,
                MediaDerivative.variant == "client_preview",
            )
        ):
            db.add(
                MediaDerivative(tenant_id=FIXTURE_TENANT_ID,
                    photo_asset_id=photo_id,
                    variant="client_preview",
                    relative_path=f"{photo_id}/client_preview.jpg",
                    status="ready",
                    width=1200,
                    height=800,
                )
            )
        db.commit()


def create_gallery_for_client(client: TestClient, person: Client, *, expires=False) -> tuple[UUID, UUID]:
    authenticate_admin(client)
    parent_id = UUID(client.post("/admin/parent-galleries", json={"name": "Evento"}).json()["id"])
    folder_id, photo_id = create_folder_photo(client, parent_id, ready=True)
    assert client.post(
        f"/admin/photo-folders/{folder_id}/release", json={"gallery_ids": []}
    ).status_code == 200
    assert client.patch(
        f"/admin/parent-galleries/{parent_id}/settings",
        json={"favorites_enabled": True, "comments_enabled": True},
    ).status_code == 200
    with SessionLocal() as db:
        gallery_id = derive_admin_gallery(
            db, parent_gallery_id=parent_id, client_id=person.id,
            name="Fotos privadas",
        ).gallery.id
        ensure_private_photo_reference(
            db, gallery_id=gallery_id, photo_id=photo_id, origin="admin"
        , tenant_id=FIXTURE_TENANT_ID)
        db.commit()
    if expires:
        with SessionLocal() as db:
            gallery = db.get(DerivedGallery, gallery_id)
            photo = db.get(PhotoAsset, photo_id)
            folder = db.get(PhotoFolder, photo.folder_id)
            folder.access_expires_at = now() - timedelta(minutes=1)
            # O campo legado não reabre nem fecha as pastas.
            gallery.selection_expires_at = now() + timedelta(days=30)
            db.commit()
    client.cookies.clear()
    return gallery_id, photo_id


def create_empty_private_gallery(
    client: TestClient,
    *,
    parent_id: UUID,
    client_id: UUID,
    name: str,
) -> UUID:
    """Monta histórico legado sem reabrir a criação na API do produto."""
    with SessionLocal() as db:
        gallery_id = derive_admin_gallery(
            db, parent_gallery_id=parent_id, client_id=client_id, name=name,
        ).gallery.id
        db.commit()
        return gallery_id


def attach_legacy_admin_reference(gallery_id: UUID, photo_id: UUID) -> None:
    """Monta somente fixtures de compatibilidade; a API não cria mais esta origem."""

    with SessionLocal() as db:
        ensure_private_photo_reference(
            db, gallery_id=gallery_id, photo_id=photo_id, origin="admin"
        , tenant_id=FIXTURE_TENANT_ID)
        db.commit()


def test_admin_cannot_create_private_gallery_from_existing_public_photo(client: TestClient):
    with SessionLocal() as db:
        person = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente", phone_e164="+5511999999999")
        db.add(person)
        db.commit()
        client_id = person.id
    authenticate_admin(client)
    parent_id = UUID(
        client.post(
            "/admin/parent-galleries", json={"name": "Casamento da Ana", "event_name": "Ana e João"}
        ).json()["id"]
    )
    folder_id, photo_id = create_folder_photo(
        client, parent_id, storage_key="events/ana/img-0001.jpg", ready=True
    )
    assert client.post(
        f"/admin/photo-folders/{folder_id}/release", json={"gallery_ids": []}
    ).status_code == 200
    rejected = client.post(
        "/admin/derived-galleries",
        json={
            "parent_gallery_id": str(parent_id),
            "client_id": str(client_id),
            "name": "Fotos da Cliente",
            "photo_ids": [str(photo_id)],
        },
    )
    assert rejected.status_code == 410
    assert "criação de galerias privadas" in rejected.json()["detail"]

    response = client.post(
        "/admin/derived-galleries",
        json={
            "parent_gallery_id": str(parent_id),
            "client_id": str(client_id),
            "name": "Fotos da Cliente",
            "photo_ids": [],
            "create_empty_private": True,
        },
    )
    assert response.status_code == 410
    with SessionLocal() as db:
        assert db.scalar(select(DerivedGallery.id)) is None


def test_gallery_overview_finds_client_with_canonical_registration(client: TestClient):
    authenticate_admin(client)
    parent_id = client.post(
        "/admin/parent-galleries", json={"name": "Evento canônico"}
    ).json()["id"]
    other_id = client.post(
        "/admin/parent-galleries", json={"name": "Outra galeria"}
    ).json()["id"]
    client_id = client.post(
        "/admin/clients",
        json={"full_name": "Ana Específica", "phone_e164": "+5511999990042"},
    ).json()["id"]
    assert client.put(
        f"/admin/parent-galleries/{parent_id}/clients/{client_id}"
    ).status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(DerivedGallery.id)) is None
    for query in ("Ana", "1999990042"):
        result = client.get("/admin/parent-galleries/overview", params={"query": query})
        assert result.status_code == 200, result.text
        assert [row["id"] for row in result.json()["parent_galleries"]] == [parent_id]
        assert other_id not in {row["id"] for row in result.json()["parent_galleries"]}


def test_parent_gallery_overview_freezes_from_folder_deadline_not_legacy_gallery_deadline(
    client: TestClient,
) -> None:
    authenticate_admin(client)
    client_id = UUID(client.post(
        "/admin/clients",
        json={"full_name": "Cliente com pasta expirada", "phone_e164": "+5511999999962"},
    ).json()["id"])
    parent_id = UUID(client.post(
        "/admin/parent-galleries", json={"name": "Evento com prazo por pasta"},
    ).json()["id"])
    folder_id, photo_id = create_folder_photo(
        client, parent_id, filename="selecionada.jpg",
        storage_key="evento/pasta-expirada.jpg", ready=True,
    )
    assert client.post(
        f"/admin/photo-folders/{folder_id}/release", json={"gallery_ids": []},
    ).status_code == 200
    gallery_id = create_empty_private_gallery(
        client, parent_id=parent_id, client_id=client_id, name="Galeria expirada",
    )
    attach_legacy_admin_reference(gallery_id, photo_id)
    with SessionLocal() as db:
        db.get(PhotoFolder, folder_id).access_expires_at = now() - timedelta(minutes=1)
        db.get(DerivedGallery, gallery_id).selection_expires_at = now() + timedelta(days=14)
        db.commit()

    response = client.get("/admin/parent-galleries/overview")
    assert response.status_code == 200
    row = next(item for item in response.json()["parent_galleries"] if item["id"] == str(parent_id))
    assert row["frozen_gallery_count"] == 1


def test_client_selection_uses_canonical_gallery_without_derivation(client: TestClient):
    with SessionLocal() as db:
        person = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente", phone_e164="+5511888888888")
        db.add(person)
        db.commit()
        client_id = person.id
    authenticate_admin(client)
    parent_id = UUID(client.post("/admin/parent-galleries", json={"name": "Evento A"}).json()["id"])
    folder_id, photo_id = create_folder_photo(
        client,
        parent_id,
        filename="IMG_0002.jpg",
        storage_key="events/b/img-0002.jpg",
        ready=True,
    )
    assert client.post(
        f"/admin/photo-folders/{folder_id}/release", json={"gallery_ids": []}
    ).status_code == 200
    linked = client.post(
        "/admin/derived-galleries",
        json={
            "parent_gallery_id": str(parent_id),
            "client_id": str(client_id),
            "name": "Fotos privadas",
            "photo_ids": [],
        },
    )
    assert linked.status_code == 201
    assert linked.json()["private_gallery_id"] is None

    client.cookies.clear()
    authenticate_client(client, "+5511888888888")
    selected = client.post(
        f"/public-galleries/{parent_id}/photos/{photo_id}/selection"
    )
    assert selected.status_code == 201
    assert selected.json()["gallery_created"] is True
    assert selected.json()["reference_created"] is False
    assert selected.json()["selection_created"] is True
    assert selected.json()["private_gallery_id"] is None
    library = client.get("/library")
    assert library.status_code == 200, library.text
    assert len(library.json()["journeys"]) == 1
    assert library.json()["journeys"][0]["selection"]["quantity"] == 1
    assert library.json()["journeys"][0]["actions"]["review_url"] == "/library/cart"
    with SessionLocal() as db:
        assert db.scalar(select(DerivedGallery.id)) is None
        state = db.scalar(select(GalleryClientState).where(
            GalleryClientState.parent_gallery_id == parent_id,
            GalleryClientState.client_id == client_id,
        ))
        assert state is not None
        assert db.scalar(select(PhotoSelection.id).where(
            PhotoSelection.parent_gallery_id == parent_id,
            PhotoSelection.client_id == client_id,
            PhotoSelection.photo_asset_id == photo_id,
        )) is not None
        folder = db.get(PhotoFolder, folder_id)
        folder.access_expires_at = now() - timedelta(minutes=1)
        # Prazo legado da jornada não pode manter a pasta aberta.
        state.selection_expires_at = now() + timedelta(days=30)
        db.commit()
    requested = client.post(
        f"/public-galleries/{parent_id}/reopening-requests",
        json={"folder_id": str(folder_id), "idempotency_key": "canonical-reopening-1"},
    )
    assert requested.status_code == 201, requested.text
    assert requested.json()["status"] == "pending"
    status_response = client.get(
        f"/public-galleries/{parent_id}/reopening-requests", params={"folder_id": str(folder_id)}
    )
    assert status_response.status_code == 200
    assert status_response.json()["request"]["id"] == requested.json()["id"]
    assert client.get(
        f"/public-galleries/{parent_id}/reopening-requests", params={"folder_id": str(uuid4())}
    ).status_code == 404
    assert client.post(
        f"/public-galleries/{parent_id}/reopening-requests",
        json={"folder_id": str(folder_id), "idempotency_key": "canonical-reopening-1"},
    ).json()["id"] == requested.json()["id"]
    client.cookies.clear()
    authenticate_admin(client)
    pending = client.get("/admin/gallery-reopening-requests").json()["requests"]
    assert any(item["id"] == requested.json()["id"] for item in pending)
    approved = client.post(
        f"/admin/gallery-reopening-requests/{requested.json()['id']}/decision",
        json={
            "decision": "approved",
            "access_duration_days": 1,
        },
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["folder_id"] == str(folder_id)
    assert approved.json()["approved_duration_days"] == 1
    restricted = client.post(
        f"/admin/parent-galleries/{parent_id}/clients/{client_id}/folders",
        json={"name": "Acervo da cliente", "access_duration_days": 7},
    )
    assert restricted.status_code == 201, restricted.text
    restricted_id = restricted.json()["id"]
    assert restricted_id in {
        folder["id"] for folder in client.get(
            f"/admin/parent-galleries/{parent_id}/clients/{client_id}/folders"
        ).json()["folders"]
    }
    assert restricted_id not in {
        folder["id"] for folder in client.get(
            f"/admin/parent-galleries/{parent_id}/folders"
        ).json()["folders"]
    }
    with SessionLocal() as db:
        second = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Segunda cliente", phone_e164="+5511888888877")
        db.add(second)
        db.flush()
        second_id = second.id
        db.add(ParentGalleryRegistration(tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent_id, client_id=second_id, status="active"
        ))
        restricted_folder = db.get(PhotoFolder, UUID(restricted_id))
        restricted_folder.status = "released"
        restricted_photo = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent_id, folder_id=restricted_folder.id,
            filename="exclusiva.jpg", storage_key=f"synthetic/{uuid4()}.jpg",
            available=True,
        )
        db.add(restricted_photo)
        db.commit()
        restricted_photo_id = restricted_photo.id
    shared = client.post(
        f"/admin/parent-galleries/{parent_id}/folders/{restricted_id}/clients/{second_id}"
    )
    assert shared.status_code == 409, shared.text
    assert client.post(
        f"/admin/parent-galleries/{parent_id}/folders/{restricted_id}/clients/{client_id}"
    ).status_code == 201
    client.cookies.clear()
    authenticate_client(client, "+5511888888877")
    visible = client.get(f"/public-galleries/{parent_id}/photos")
    assert visible.status_code == 200
    assert photo_id in {UUID(photo["id"]) for photo in visible.json()["photos"]}
    assert restricted_photo_id not in {UUID(photo["id"]) for photo in visible.json()["photos"]}


def test_client_library_exposes_authoritative_public_folder_deadline_without_cart(
    client: TestClient,
):
    phone = "+5511777777008"
    with SessionLocal() as db:
        person = Client(
            tenant_id=FIXTURE_TENANT_ID,
            full_name="Cliente sem carrinho",
            phone_e164=phone,
        )
        db.add(person)
        db.commit()
        person_id = person.id

    authenticate_admin(client)
    parent_id = UUID(
        client.post("/admin/parent-galleries", json={"name": "Prazo na biblioteca"}).json()["id"]
    )
    folder_id, _photo_id = create_folder_photo(
        client,
        parent_id,
        folder_name="Fotos",
        filename="prazo.jpg",
        storage_key="library-deadline/prazo.jpg",
        ready=True,
    )
    released = client.post(
        f"/admin/photo-folders/{folder_id}/release", json={"gallery_ids": []}
    )
    assert released.status_code == 200, released.text

    with SessionLocal() as db:
        deadline = now() + timedelta(days=3, hours=4)
        folder = db.get(PhotoFolder, folder_id)
        folder.audience_scope = "all"
        folder.access_expires_at = deadline
        db.add(
            ParentGalleryRegistration(
                tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent_id,
                client_id=person_id,
                status="active",
            )
        )
        db.commit()

    client.cookies.clear()
    authenticate_client(client, phone)
    response = client.get("/library")
    assert response.status_code == 200, response.text

    journey = response.json()["journeys"][0]
    assert journey["selection"]["quantity"] == 0
    assert journey["selection_deadlines"] == [
        {
            "folder_id": str(folder_id),
            "folder_name": "Fotos",
            "expires_at": deadline.isoformat(),
        }
    ]


def test_client_library_is_limited_to_own_derived_gallery(client: TestClient):
    with SessionLocal() as db:
        person = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente", phone_e164="+5511777777777")
        db.add(person)
        db.commit()
    authenticate_client(client, "+5511777777777")
    assert client.get("/library").json() == {
        "journeys": [],
        "public_galleries": [],
        "private_galleries": [],
        "galleries": [],
    }


def test_admin_operational_catalog_creates_and_lists_only_authorized_data(client: TestClient):
    assert client.get("/admin/clients").status_code == 403
    authenticate_admin(client)
    created_client = client.post(
        "/admin/clients", json={"full_name": "Cliente Operacional", "phone_e164": "+55 11 98888-7777"}
    )
    assert created_client.status_code == 201
    assert client.post(
        "/admin/clients", json={"full_name": "Cliente Operacional", "phone_e164": "+5511988887777"}
    ).status_code == 409
    parent = client.post("/admin/parent-galleries", json={"name": "Acervo operacional"})
    assert parent.status_code == 201
    parent_id = parent.json()["id"]
    legacy = client.post(
        f"/admin/parent-galleries/{parent_id}/photos",
        json={"filename": "operacional.jpg", "storage_key": "operacional/foto.jpg"},
    )
    assert legacy.status_code == 410
    assert "pasta em preparação" in legacy.json()["detail"]
    _, photo_id = create_folder_photo(
        client,
        UUID(parent_id),
        filename="operacional.jpg",
        storage_key="operacional/foto.jpg",
    )
    assert client.get("/admin/clients").json()["clients"] == [
        {
            "id": created_client.json()["id"],
            "name": "Cliente Operacional",
            "phone": "+5511988887777",
            "aggregates": {
                "public_galleries": 0,
                "private_galleries": 0,
                "orders": 0,
            },
            "deletion_eligible": True,
        }
    ]
    assert client.get("/admin/clients?query=98888").json()["clients"][0]["name"] == (
        "Cliente Operacional"
    )
    assert client.get("/admin/parent-galleries").json()["parent_galleries"][0]["id"] == parent_id
    assert client.get(f"/admin/parent-galleries/{parent_id}/photos").json()["photos"] == [
        {"id": str(photo_id), "name": "operacional.jpg"}
    ]
    assert client.get(f"/admin/photo-assets/{photo_id}/media-status").json() == {
        "status": "not_imported",
        "media_state": "available",
    }


def test_admin_link_pre_authorizes_but_marks_first_otp_as_pending(client: TestClient) -> None:
    authenticate_admin(client)
    created = client.post(
        "/admin/clients",
        json={"full_name": "Cliente Primeiro Acesso", "phone_e164": "+5511987654321"},
    )
    parent = client.post("/admin/parent-galleries", json={"name": "Evento autorizado"})
    client_id, parent_id = created.json()["id"], parent.json()["id"]

    linked = client.put(f"/admin/parent-galleries/{parent_id}/clients/{client_id}")
    assert linked.status_code == 200
    assert linked.json()["status"] == "active"
    before_otp = client.get(f"/admin/parent-galleries/{parent_id}/clients").json()["clients"][0]
    assert before_otp["registration_status"] == "active"
    assert before_otp["phone_verified"] is False
    assert before_otp["gallery_status"] == "pending_registration"

    with SessionLocal() as db:
        phone = db.scalar(
            select(ClientPhone).where(
                ClientPhone.client_id == UUID(client_id),
                ClientPhone.active,
            )
        )
        phone.verified_at = now()
        db.commit()

    after_otp = client.get(f"/admin/parent-galleries/{parent_id}/clients").json()["clients"][0]
    assert after_otp["phone_verified"] is True
    assert after_otp["gallery_status"] == "no_selection"


def test_admin_edits_and_deletes_client_without_dependencies(client: TestClient):
    authenticate_admin(client)
    created = client.post(
        "/admin/clients",
        json={"full_name": "Nome incorreto", "phone_e164": "+5511988887766"},
    )
    client_id = created.json()["id"]

    updated = client.patch(
        f"/admin/clients/{client_id}", json={"full_name": "Nome corrigido"}
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Nome corrigido"
    inventory = client.get(f"/admin/clients/{client_id}/deletion-inventory")
    assert inventory.status_code == 200
    assert inventory.json()["can_delete"] is True
    assert inventory.json()["operational_removable"]["client"] == 1
    assert inventory.json()["operational_removable"]["phone_records"] == 1

    deleted = client.delete(
        f"/admin/clients/{client_id}",
        headers={"Idempotency-Key": "delete-without-dependencies-0001"},
    )
    assert deleted.status_code == 200
    assert deleted.json()["status"] == "completed"
    assert client.get("/admin/clients").json()["clients"] == []
    with SessionLocal() as db:
        assert db.get(Client, UUID(client_id)) is None
        events = list(
            db.scalars(
                select(AuditEvent).where(
                    AuditEvent.event.in_(
                        {"client.name_changed", "client.deleted_without_history"}
                    )
                )
            )
        )
        assert {event.event for event in events} == {
            "client.name_changed",
            "client.deleted_without_history",
        }


def test_admin_can_delete_client_with_only_public_gallery_registration(client: TestClient):
    authenticate_admin(client)
    created = client.post(
        "/admin/clients",
        json={"full_name": "Cliente vinculada", "phone_e164": "+5511988887755"},
    )
    client_id = created.json()["id"]
    parent_id = client.post(
        "/admin/parent-galleries", json={"name": "Galeria protegida"}
    ).json()["id"]
    assert client.put(
        f"/admin/parent-galleries/{parent_id}/clients/{client_id}"
    ).status_code == 200

    inventory = client.get(f"/admin/clients/{client_id}/deletion-inventory").json()
    assert inventory["can_delete"] is True
    assert inventory["operational_removable"]["public_gallery_registrations"] == 1
    deleted = client.delete(
        f"/admin/clients/{client_id}",
        headers={"Idempotency-Key": "delete-public-registration-0001"},
    )
    assert deleted.status_code == 200
    assert client.get("/admin/clients").json()["clients"] == []
    assert client.get(f"/admin/parent-galleries/{parent_id}/editor").status_code == 200


def test_admin_client_deletion_reports_concurrent_dependency(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    authenticate_admin(client)
    client_id = client.post(
        "/admin/clients",
        json={"full_name": "Cliente concorrente", "phone_e164": "+5511988887744"},
    ).json()["id"]

    def fail_commit(_session: Session) -> None:
        raise IntegrityError("DELETE client", {}, Exception("foreign key race"))

    monkeypatch.setattr(Session, "commit", fail_commit)
    denied = client.delete(
        f"/admin/clients/{client_id}",
        headers={"Idempotency-Key": "delete-concurrent-dependency-0001"},
    )
    assert denied.status_code == 409
    assert "nova dependência" in denied.json()["detail"]


def test_admin_validation_summary_is_authorized_and_has_aggregate_storage(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    source = tmp_path / "source"
    derivatives = tmp_path / "derivatives"
    history = tmp_path / "history"
    for root in (source, derivatives, history):
        root.mkdir()
    (source / "original.jpg").write_bytes(b"o" * 7)
    (derivatives / "preview.jpg").write_bytes(b"p" * 13)
    (history / "confirmed.jpg").write_bytes(b"h" * 19)
    monkeypatch.setenv("MEDIA_SOURCE_ROOT", str(source))
    monkeypatch.setenv("MEDIA_DERIVATIVES_ROOT", str(derivatives))
    monkeypatch.setenv("MEDIA_HISTORY_ROOT", str(history))
    from app.storage_metrics import clear_storage_usage_cache

    clear_storage_usage_cache()
    with SessionLocal() as db:
        db.add(Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente do resumo", phone_e164="+5511999999999"))
        db.commit()
    assert client.get("/admin/validation-summary").status_code == 403
    authenticate_admin(client)
    parent_id = UUID(
        client.post("/admin/parent-galleries", json={"name": "Galeria resumo"}).json()["id"]
    )
    create_folder_photo(client, parent_id)
    create_folder_photo(
        client,
        parent_id,
        folder_name="Rodada 2",
        filename="IMG_0002.jpg",
        storage_key="events/one/img-0002.jpg",
    )
    response = client.get("/admin/validation-summary")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    assert response.json()["counts"]["clients"] == 1
    assert response.json()["recent_galleries"] == [{
        "id": str(parent_id), "name": "Galeria resumo", "active": True,
        "event_name": None, "cover_preview_url": None,
    }]
    assert response.json()["storage"] == {
        "photo_count": 2,
        "bytes": 0,
        "available": True,
    }
    assert "phone" not in response.text
    assert str(tmp_path) not in response.text


@pytest.mark.parametrize("cover_state", ["missing", "processing", "ready", "archived"])
def test_overview_recent_gallery_projects_authorized_cover_without_image_io(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, cover_state: str,
) -> None:
    authenticate_admin(client)
    parent_id = UUID(client.post(
        "/admin/parent-galleries", json={"name": "Galeria com capa"},
    ).json()["id"])
    folder_id, photo_id = create_folder_photo(client, parent_id)
    with SessionLocal() as db:
        db.get(ParentGallery, parent_id).cover_photo_id = photo_id
        if cover_state != "missing":
            db.add(MediaDerivative(
                tenant_id=FIXTURE_TENANT_ID, photo_asset_id=photo_id,
                variant="admin_preview", relative_path=f"{photo_id}/admin_preview.jpg",
                status="queued" if cover_state == "processing" else "ready",
                width=1200, height=800,
            ))
        if cover_state == "archived":
            cycle = MediaArchiveCycle(
                tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent_id,
                folder_id=folder_id, cycle_number=1, state="archived",
            )
            db.add(cycle)
            db.flush()
            db.add(MediaArchiveObject(
                tenant_id=FIXTURE_TENANT_ID, cycle_id=cycle.id,
                source_ref=f"cover:{photo_id}:admin_preview", object_type="cover_thumbnail",
                mime_type="image/jpeg", size_bytes=1, sha256="a" * 64,
                remote_object_id="synthetic-cold-cover",
            ))
        db.commit()

    def reject_image_io(*args, **kwargs):
        pytest.fail("O resumo não deve ler nem gerar arquivos de imagem")

    monkeypatch.setattr("app.main.safe_derivative_path", reject_image_io)
    monkeypatch.setattr("app.media.generate_derivatives", reject_image_io)
    response = client.get("/admin/validation-summary?include_storage=false")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    gallery = response.json()["recent_galleries"][0]
    expected = f"/admin/photo-assets/{photo_id}/preview?size=thumbnail"
    assert gallery["cover_preview_url"] == (expected if cover_state == "ready" else None)
    assert gallery["id"] == str(parent_id)


def test_overview_recent_covers_preserve_tenant_limit_and_deleted_gallery_filter(
    client: TestClient,
) -> None:
    from app.auth import Tenant

    authenticate_admin(client)
    other_tenant = uuid4()
    with SessionLocal() as db:
        db.add(Tenant(id=other_tenant))
        db.flush()
        db.add(ParentGallery(tenant_id=other_tenant, name="Outra conta"))
        db.add(ParentGallery(
            tenant_id=FIXTURE_TENANT_ID, name="Excluída", lifecycle_status="deleted",
        ))
        for index in range(6):
            db.add(ParentGallery(
                tenant_id=FIXTURE_TENANT_ID, name=f"Recente {index}",
                created_at=now() - timedelta(minutes=index),
            ))
        db.commit()
    response = client.get("/admin/validation-summary?include_storage=false")
    assert response.status_code == 200
    assert [row["name"] for row in response.json()["recent_galleries"]] == [
        f"Recente {index}" for index in range(5)
    ]
    assert all(row["cover_preview_url"] is None for row in response.json()["recent_galleries"])


@pytest.fixture
def overview_cover_media(client: TestClient, tmp_path, monkeypatch):
    monkeypatch.setenv("MEDIA_SOURCE_ROOT", str(tmp_path / "source"))
    monkeypatch.setenv("MEDIA_DERIVATIVES_ROOT", str(tmp_path / "derivatives"))
    authenticate_admin(client)
    parent_id = UUID(client.post(
        "/admin/parent-galleries", json={"name": "Capa sintética"},
    ).json()["id"])
    folder_id, photo_id = create_folder_photo(client, parent_id)
    source = tmp_path / "source" / "events/one/img-0001.jpg"
    source.parent.mkdir(parents=True)
    Image.new("RGB", (2400, 1600), "green").save(source, "JPEG")
    paths = {}
    with SessionLocal() as db:
        db.get(ParentGallery, parent_id).cover_photo_id = photo_id
        for variant, size, color in (
            ("thumbnail", (480, 320), "blue"),
            ("admin_preview", (1200, 800), "red"),
        ):
            relative = f"{photo_id}/{variant}.jpg"
            path = tmp_path / "derivatives" / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", size, color).save(path, "JPEG")
            paths[variant] = path
            db.add(MediaDerivative(
                tenant_id=FIXTURE_TENANT_ID, photo_asset_id=photo_id, variant=variant,
                relative_path=relative, status="ready", width=size[0], height=size[1],
            ))
        db.commit()
    return parent_id, folder_id, photo_id, paths


def test_admin_preview_prefers_small_thumbnail_and_preserves_default(
    client: TestClient, overview_cover_media,
) -> None:
    _, _, photo_id, paths = overview_cover_media
    response = client.get(f"/admin/photo-assets/{photo_id}/preview?size=thumbnail")
    assert response.status_code == 200
    assert response.content == paths["thumbnail"].read_bytes()
    assert Image.open(BytesIO(response.content)).size == (480, 320)
    assert response.headers["cache-control"] == "private, no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-type"] == "image/jpeg"
    default = client.get(f"/admin/photo-assets/{photo_id}/preview")
    assert default.content == paths["admin_preview"].read_bytes()
    assert len(response.content) < len(default.content)
    with SessionLocal() as db:
        assert db.scalar(select(func.count(AuditEvent.id)).where(
            AuditEvent.tenant_id == FIXTURE_TENANT_ID,
            AuditEvent.event == "media_preview.admin_viewed",
        )) == 2


@pytest.mark.parametrize("unavailable", [
    "missing_record", "queued", "missing_file", "unsafe_path", "other_tenant_path", "archived_folder",
])
def test_admin_thumbnail_uses_only_existing_safe_preview_as_fallback(
    client: TestClient, overview_cover_media, unavailable: str,
) -> None:
    parent_id, folder_id, photo_id, paths = overview_cover_media
    with SessionLocal() as db:
        thumbnail = db.scalar(select(MediaDerivative).where(
            MediaDerivative.photo_asset_id == photo_id, MediaDerivative.variant == "thumbnail",
        ))
        if unavailable == "missing_record":
            db.delete(thumbnail)
        elif unavailable == "queued":
            thumbnail.status = "queued"
        elif unavailable == "unsafe_path":
            thumbnail.relative_path = "../outside.jpg"
        elif unavailable == "other_tenant_path":
            thumbnail.relative_path = f"tenants/{uuid4()}/photos/{photo_id}/thumbnail.jpg"
        else:
            paths["thumbnail"].unlink()
        if unavailable == "archived_folder":
            db.add(MediaArchiveCycle(
                tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent_id,
                folder_id=folder_id, cycle_number=1, state="archived",
            ))
        db.commit()
    response = client.get(f"/admin/photo-assets/{photo_id}/preview?size=thumbnail")
    assert response.status_code == 200
    assert response.content == paths["admin_preview"].read_bytes()


def test_admin_thumbnail_does_not_return_original_when_derivatives_are_missing(
    client: TestClient, overview_cover_media,
) -> None:
    _, _, photo_id, paths = overview_cover_media
    for path in paths.values():
        path.unlink()
    assert client.get(f"/admin/photo-assets/{photo_id}/preview?size=thumbnail").status_code == 404
    assert client.get(f"/admin/photo-assets/{photo_id}/preview?size=original").status_code == 422


def test_admin_thumbnail_rejects_anonymous_client_and_foreign_photo(
    client: TestClient, overview_cover_media,
) -> None:
    from fastapi import Response

    from app.auth import Role, Tenant, create_session

    _, _, photo_id, _ = overview_cover_media
    with SessionLocal() as db:
        other_tenant = Tenant(id=uuid4())
        db.add(other_tenant)
        db.flush()
        parent = ParentGallery(tenant_id=other_tenant.id, name="Conta alheia")
        db.add(parent)
        db.flush()
        folder = PhotoFolder(tenant_id=other_tenant.id, parent_gallery_id=parent.id, name="Outra pasta")
        db.add(folder)
        db.flush()
        photo = PhotoAsset(
            tenant_id=other_tenant.id, parent_gallery_id=parent.id, folder_id=folder.id,
            filename="foreign.jpg", storage_key=f"tenants/{other_tenant.id}/foreign.jpg",
        )
        db.add(photo)
        db.flush()
        foreign_photo_id = photo.id
        person = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente sintética", phone_e164="+5511999991111")
        db.add(person)
        db.flush()
        client_cookie = create_session(db, Response(), Role.CLIENT, person.id, tenant_id=FIXTURE_TENANT_ID)
        db.commit()
    assert client.get(f"/admin/photo-assets/{foreign_photo_id}/preview?size=thumbnail").status_code == 404
    client.cookies.clear()
    assert client.get(f"/admin/photo-assets/{photo_id}/preview?size=thumbnail").status_code == 403
    client.cookies.set(os.getenv("SESSION_COOKIE_NAME", "markina_session"), client_cookie)
    assert client.get(f"/admin/photo-assets/{photo_id}/preview?size=thumbnail").status_code == 403


def test_admin_validation_summary_counts_active_public_and_private_content_folders(
    client: TestClient,
) -> None:
    authenticate_admin(client)
    tenant_id = FIXTURE_TENANT_ID
    with SessionLocal() as db:
        owner = Client(
            tenant_id=tenant_id,
            full_name="Cliente da pasta restrita",
            phone_e164="+5511999999876",
        )
        parent = ParentGallery(tenant_id=tenant_id, name="Galeria de métricas")
        db.add_all([owner, parent])
        db.flush()
        private_folder_state = GalleryClientState(
            tenant_id=tenant_id,
            parent_gallery_id=parent.id,
            client_id=owner.id,
        )
        public_active = PhotoFolder(
            tenant_id=tenant_id,
            parent_gallery_id=parent.id,
            name="Pasta comum ativa",
            purpose="content",
            audience_scope="all",
            position=0,
        )
        private_active = PhotoFolder(
            tenant_id=tenant_id,
            parent_gallery_id=parent.id,
            name="Pasta restrita ativa",
            purpose="content",
            audience_scope="selected",
            position=1,
        )
        content_idle = PhotoFolder(
            tenant_id=tenant_id,
            parent_gallery_id=parent.id,
            name="Pasta sem job ativo",
            purpose="content",
            audience_scope="all",
            position=2,
        )
        cover_active = PhotoFolder(
            tenant_id=tenant_id,
            parent_gallery_id=parent.id,
            name="Ativos de capa",
            purpose="cover_assets",
            position=3,
        )
        empty_content = PhotoFolder(
            tenant_id=tenant_id,
            parent_gallery_id=parent.id,
            name="Pasta vazia",
            purpose="content",
            audience_scope="all",
            position=4,
        )
        db.add_all([
            private_folder_state,
            public_active,
            private_active,
            content_idle,
            cover_active,
            empty_content,
        ])
        db.flush()
        db.add(FolderClientGrant(
            tenant_id=tenant_id,
            folder_id=private_active.id,
            parent_gallery_id=parent.id,
            client_id=owner.id,
        ))
        photos = [
            PhotoAsset(tenant_id=tenant_id, parent_gallery_id=parent.id,
                       folder_id=public_active.id, filename="publica-ativa.jpg",
                       storage_key="summary/public-active.jpg"),
            PhotoAsset(tenant_id=tenant_id, parent_gallery_id=parent.id,
                       folder_id=public_active.id, filename="publica-pronta.jpg",
                       storage_key="summary/public-ready.jpg"),
            PhotoAsset(tenant_id=tenant_id, parent_gallery_id=parent.id,
                       folder_id=private_active.id, filename="restrita-ativa.jpg",
                       storage_key="summary/private-active.jpg"),
            PhotoAsset(tenant_id=tenant_id, parent_gallery_id=parent.id,
                       folder_id=content_idle.id, filename="parada.jpg",
                       storage_key="summary/idle.jpg"),
            PhotoAsset(tenant_id=tenant_id, parent_gallery_id=parent.id,
                       folder_id=cover_active.id, filename="capa.jpg",
                       storage_key="summary/cover.jpg"),
        ]
        db.add_all(photos)
        db.flush()
        db.add_all([
            MediaJob(tenant_id=tenant_id, photo_asset_id=photos[0].id, status="queued"),
            MediaJob(tenant_id=tenant_id, photo_asset_id=photos[1].id, status="completed"),
            MediaJob(tenant_id=tenant_id, photo_asset_id=photos[2].id, status="processing"),
            MediaJob(tenant_id=tenant_id, photo_asset_id=photos[3].id, status="failed"),
            MediaJob(tenant_id=tenant_id, photo_asset_id=photos[4].id, status="queued"),
        ])
        db.commit()

    response = client.get("/admin/validation-summary")
    assert response.status_code == 200
    counts = response.json()["counts"]
    assert counts["folders_with_active_imports"] == 2
    assert counts["photos_in_folders_with_active_imports"] == 3
    assert counts["imports"] == {"queued": 2, "completed": 1, "processing": 1, "failed": 1}


def test_admin_validation_summary_keeps_other_metrics_when_storage_is_unavailable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.storage_metrics import PhotoStorageMeasurement

    authenticate_admin(client)
    monkeypatch.setattr(
        "app.main.measure_owned_photo_storage",
        lambda db, *, tenant_id: PhotoStorageMeasurement(bytes=None, available=False),
    )
    response = client.get("/admin/validation-summary")
    assert response.status_code == 200
    assert response.json()["storage"] == {
        "photo_count": 0,
        "bytes": None,
        "available": False,
    }
    assert "counts" in response.json()


def test_parent_gallery_editor_is_backend_driven_and_contextual(client: TestClient) -> None:
    parent_id = UUID("00000000-0000-0000-0000-000000000001")
    assert client.get(f"/admin/parent-galleries/{parent_id}/editor").status_code == 403
    authenticate_admin(client)
    parent_id = UUID(
        client.post(
            "/admin/parent-galleries",
            json={"name": "Evento escolar", "event_name": "Festa 2026"},
        ).json()["id"]
    )
    editor = client.get(f"/admin/parent-galleries/{parent_id}/editor")
    assert editor.status_code == 200
    assert [step["label"] for step in editor.json()["steps"]] == [
        "Ajustes",
        "Vendas",
        "Detalhes",
        "Imagens",
        "Clientes",
    ]
    assert editor.json()["capabilities"] == {
        "sales_configuration": True,
        "visual_customization": True,
        "folder_management": True,
        "client_links": True,
    }
    assert "storage_key" not in editor.text
    assert client.get(f"/admin/parent-galleries/{parent_id}/sales").json()["available"] is True
    details = client.get(f"/admin/parent-galleries/{parent_id}/details").json()
    assert details["available"] is True
    assert details["capabilities"] == ["cover", "title"]
    assert "folder_display_mode" not in details["settings"]
    assert editor.json()["gallery"]["folder_display_mode"] == "individual"
    updated = client.patch(
        f"/admin/parent-galleries/{parent_id}/settings",
        json={"name": "Evento atualizado", "description": "Seleção das famílias"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Evento atualizado"
    create_folder_photo(client, parent_id)
    assert client.get(f"/admin/parent-galleries/{parent_id}/editor").json()["counts"]["folders"] == 1


def test_folder_and_photo_ownership_rejects_invalid_context(client: TestClient) -> None:
    authenticate_admin(client)
    missing = UUID("00000000-0000-0000-0000-000000000099")
    assert client.post(
        f"/admin/parent-galleries/{missing}/folders",
        json={"name": "Sem galeria", "access_duration_days": 7},
    ).status_code == 404
    first_parent = UUID(
        client.post("/admin/parent-galleries", json={"name": "Primeira"}).json()["id"]
    )
    second_parent = UUID(
        client.post("/admin/parent-galleries", json={"name": "Segunda"}).json()["id"]
    )
    folder_id, _ = create_folder_photo(client, first_parent)
    with SessionLocal() as db:
        assert any(
            constraint.referred_table.name == "photo_folder"
            for constraint in PhotoAsset.__table__.foreign_key_constraints
        )
        if engine.dialect.name == "sqlite":
            connection = db.connection()
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            foreign_keys = connection.exec_driver_sql(
                "PRAGMA foreign_key_list('photo_asset')"
            ).fetchall()
            assert any(row[2] == "photo_folder" for row in foreign_keys)
        db.add(
            PhotoAsset(
                tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=second_parent,
                folder_id=folder_id,
                filename="incoerente.jpg",
                storage_key="invalid/incoerente.jpg",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_folder_release_rejects_gallery_from_another_source(client: TestClient) -> None:
    authenticate_admin(client)
    owner_id = UUID(
        client.post(
            "/admin/clients",
            json={"full_name": "Responsável", "phone_e164": "+5511988877665"},
        ).json()["id"]
    )
    first_parent = UUID(
        client.post("/admin/parent-galleries", json={"name": "Primeira"}).json()["id"]
    )
    second_parent = UUID(
        client.post("/admin/parent-galleries", json={"name": "Segunda"}).json()["id"]
    )
    folder_id, _ = create_folder_photo(client, first_parent)
    second_folder_id, _ = create_folder_photo(
        client, second_parent, storage_key="events/second/img-0001.jpg", ready=True
    )
    assert client.post(
        f"/admin/photo-folders/{second_folder_id}/release",
        json={"gallery_ids": []},
    ).status_code == 200
    foreign_gallery = create_empty_private_gallery(
        client,
        parent_id=second_parent,
        client_id=owner_id,
        name="Destino incorreto",
    )
    response = client.post(
        f"/admin/photo-folders/{folder_id}/release",
        json={"gallery_ids": [str(foreign_gallery)]},
    )
    assert response.status_code == 410
    assert response.json()["detail"] == (
        "Destinos privados não são mais aceitos nesta ação. "
        "Publique a pasta e disponibilize fotos individualmente na etapa Clientes."
    )


def test_client_interactions_are_private_reversible_and_audited(client: TestClient):
    with SessionLocal() as db:
        person = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente", phone_e164="+5511666666666")
        db.add(person)
        db.commit()
    gallery_id, photo_id = create_gallery_for_client(client, person)
    authenticate_client(client, person.phone_e164)
    review = client.get(f"/gallery/{gallery_id}/review")
    assert review.status_code == 200
    assert review.json()["gallery"]["favorites_enabled"] is True
    assert review.json()["photos"][0]["folder_id"]
    assert review.json()["photos"][0]["selected"] is False
    assert client.post(f"/gallery/{gallery_id}/photos/{photo_id}/selection").status_code == 201
    assert client.post(f"/gallery/{gallery_id}/photos/{photo_id}/favorite").status_code == 201
    review = client.get(f"/gallery/{gallery_id}/review")
    assert review.json()["photos"][0]["selected"] is True
    assert review.json()["photos"][0]["favorited"] is True
    comment = client.post(
        f"/gallery/{gallery_id}/photos/{photo_id}/comments", json={"body": "Prefiro esta."}
    )
    assert comment.status_code == 201
    assert client.get(f"/gallery/{gallery_id}/comments").json()["comments"][0]["body"] == "Prefiro esta."

    client.cookies.clear()
    authenticate_admin(client)
    admin_photo = client.get(f"/admin/derived-galleries/{gallery_id}/photos").json()["photos"][0]
    assert admin_photo["favorited_by"] == [
        {"client_id": str(person.id), "client_name": "Cliente"}
    ]
    assert admin_photo["comments"] == [
        {
            "id": comment.json()["id"],
            "client_id": str(person.id),
            "client_name": "Cliente",
            "body": "Prefiro esta.",
        }
    ]

    client.cookies.clear()
    authenticate_client(client, person.phone_e164)
    assert client.delete(f"/gallery/{gallery_id}/photos/{photo_id}/selection").status_code == 204
    assert client.delete(f"/gallery/{gallery_id}/photos/{photo_id}/favorite").status_code == 204
    assert client.delete(f"/gallery/{gallery_id}/comments/{comment.json()['id']}").status_code == 204

    client.cookies.clear()
    authenticate_admin(client)
    admin_photo = client.get(f"/admin/derived-galleries/{gallery_id}/photos").json()["photos"][0]
    assert admin_photo["favorited_by"] == []
    assert admin_photo["comments"] == []
    with SessionLocal() as db:
        assert db.scalar(select(AuditEvent).where(AuditEvent.event == "photo_comment.removed_by_client"))


def test_expired_selection_and_foreign_client_interactions_are_denied(client: TestClient):
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente", phone_e164="+5511555555555")
        outsider = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Outro cliente", phone_e164="+5511444444444")
        db.add_all([owner, outsider])
        db.commit()
    gallery_id, photo_id = create_gallery_for_client(client, owner, expires=True)
    authenticate_client(client, owner.phone_e164)
    assert client.post(f"/gallery/{gallery_id}/photos/{photo_id}/selection").status_code == 404
    client.cookies.clear()
    authenticate_client(client, outsider.phone_e164)
    assert client.post(f"/gallery/{gallery_id}/photos/{photo_id}/favorite").status_code == 403


def test_expired_cart_keeps_selected_preview_but_blocks_folder_browsing(
    client: TestClient, tmp_path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    with SessionLocal() as db:
        owner = Client(
            tenant_id=FIXTURE_TENANT_ID,
            full_name="Cliente com carrinho expirado",
            phone_e164="+5511555555578",
        )
        db.add(owner)
        db.commit()
    gallery_id, photo_id = create_gallery_for_client(client, owner)
    expiry = now() - timedelta(minutes=1)
    with SessionLocal() as db:
        parent_id = db.get(DerivedGallery, gallery_id).parent_gallery_id
        photo = db.get(PhotoAsset, photo_id)
        folder = db.get(PhotoFolder, photo.folder_id)
        folder.access_expires_at = expiry
        unselected = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent_id,
            folder_id=folder.id,
            filename="IMG_0002.jpg",
            storage_key=f"events/{uuid4()}/IMG_0002.jpg",
        )
        db.add(unselected)
        db.flush()
        ensure_private_photo_reference(
            db, gallery_id=gallery_id, photo_id=unselected.id,
            origin="admin", tenant_id=FIXTURE_TENANT_ID,
        )
        unselected_id = unselected.id
        db.add(PhotoSelection(
            tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=gallery_id,
            photo_asset_id=photo_id,
            client_id=owner.id,
            created_at=expiry - timedelta(days=1),
        ))
        db.commit()

    authenticate_client(client, owner.phone_e164)
    import app.main as main_module
    preview_file = tmp_path / "selected-preview.jpg"
    preview_file.write_bytes(b"synthetic-preview")
    monkeypatch.setattr(main_module, "presentation_path", lambda _db, _derivative: preview_file)
    journey = next(
        item for item in client.get("/library").json()["journeys"]
        if item["id"] == str(parent_id)
    )
    assert journey["selection"]["quantity"] == 1
    item = journey["selection"]["items"][0]
    assert item["id"] == str(photo_id)
    assert item["media_state"] == "available"
    assert item["preview_url"] == f"/gallery/{gallery_id}/photos/{photo_id}/preview"
    assert client.get(f"/gallery/{gallery_id}/photos").json()["photos"] == []
    assert client.get(f"/gallery/{gallery_id}/review").json()["photos"] == []
    preview = client.get(item["preview_url"])
    assert preview.status_code == 200, preview.text
    assert preview.content == b"synthetic-preview"
    assert client.get(
        f"/gallery/{gallery_id}/photos/{unselected_id}/preview"
    ).status_code == 404
    removed = client.delete(
        f"/public-galleries/{parent_id}/photos/{photo_id}/selection"
    )
    assert removed.status_code == 200, removed.text
    assert removed.json()["cart"]["quantity"] == 0
    with SessionLocal() as db:
        assert db.scalar(select(PhotoSelection.id).where(
            PhotoSelection.derived_gallery_id == gallery_id,
            PhotoSelection.photo_asset_id == photo_id,
        )) is None


def test_expired_canonical_cart_keeps_only_selected_preview(
    client: TestClient, tmp_path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    phone = "+5511555555579"
    with SessionLocal() as db:
        owner = Client(
            tenant_id=FIXTURE_TENANT_ID,
            full_name="Cliente pública com carrinho",
            phone_e164=phone,
        )
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Galeria pública vencida")
        db.add_all([owner, parent])
        db.flush()
        db.add(ParentGalleryRegistration(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            client_id=owner.id,
            status="active",
        ))
        db.commit()
        parent_id, client_id = parent.id, owner.id

    authenticate_admin(client)
    folder_id, photo_id = create_folder_photo(client, parent_id, ready=True)
    assert client.post(f"/admin/photo-folders/{folder_id}/release", json={"gallery_ids": []}).status_code == 200
    authenticate_client(client, phone)
    selected = client.post(f"/public-galleries/{parent_id}/photos/{photo_id}/selection")
    assert selected.status_code == 201, selected.text
    assert selected.json()["selection_expires_at"] is None
    expiry = now() - timedelta(minutes=1)
    with SessionLocal() as db:
        db.get(PhotoFolder, folder_id).access_expires_at = expiry
        selection = db.scalar(select(PhotoSelection).where(
            PhotoSelection.parent_gallery_id == parent_id,
            PhotoSelection.client_id == client_id,
            PhotoSelection.photo_asset_id == photo_id,
        ))
        assert selection is not None
        selection.created_at = expiry - timedelta(days=1)
        unselected = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent_id,
            folder_id=folder_id,
            filename="IMG_0002.jpg",
            storage_key=f"events/{uuid4()}/IMG_0002.jpg",
        )
        db.add(unselected)
        db.flush()
        unselected_id = unselected.id
        db.commit()

    cart = client.get("/library/cart")
    import app.main as main_module
    preview_file = tmp_path / "canonical-selected-preview.jpg"
    preview_file.write_bytes(b"synthetic-preview")
    monkeypatch.setattr(main_module, "presentation_path", lambda _db, _derivative: preview_file)
    assert cart.status_code == 200, cart.text
    group = next(group for group in cart.json()["groups"] if group["gallery_id"] == str(parent_id))
    assert group["items"][0]["preview_url"] == (
        f"/public-galleries/{parent_id}/photos/{photo_id}/preview"
    )
    assert client.get(f"/public-galleries/{parent_id}/photos").json()["photos"] == []
    preview = client.get(group["items"][0]["preview_url"])
    assert preview.status_code == 200, preview.text
    assert preview.content == b"synthetic-preview"
    assert client.get(
        f"/public-galleries/{parent_id}/photos/{unselected_id}/preview"
    ).status_code == 404
    assert client.post(
        f"/public-galleries/{parent_id}/photos/{unselected_id}/selection"
    ).status_code != 201
    with SessionLocal() as db:
        assert db.scalar(select(PhotoSelection.id).where(
            PhotoSelection.parent_gallery_id == parent_id,
            PhotoSelection.client_id == client_id,
            PhotoSelection.photo_asset_id == unselected_id,
        )) is None
        db.add(MediaArchiveCycle(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent_id,
            folder_id=folder_id,
            cycle_number=1,
            state="archived",
        ))
        db.get(PhotoAsset, photo_id).available = False
        db.commit()
    assert client.get(group["items"][0]["preview_url"]).status_code == 404
    removed = client.delete(
        f"/public-galleries/{parent_id}/photos/{photo_id}/selection"
    )
    assert removed.status_code == 200, removed.text
    assert removed.json()["cart"]["quantity"] == 0
    with SessionLocal() as db:
        assert db.scalar(select(PhotoSelection.id).where(
            PhotoSelection.parent_gallery_id == parent_id,
            PhotoSelection.client_id == client_id,
            PhotoSelection.photo_asset_id == photo_id,
        )) is None


def test_expired_folder_rejects_checkout_of_selection_after_grace(client: TestClient):
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Expirada", phone_e164="+5511555555566")
        db.add(owner)
        db.commit()
    gallery_id, photo_id = create_gallery_for_client(client, owner, expires=True)
    with SessionLocal() as db:
        parent_id = db.get(DerivedGallery, gallery_id).parent_gallery_id
        photo = db.get(PhotoAsset, photo_id)
        expiry = now() - timedelta(days=31)
        db.get(PhotoFolder, photo.folder_id).access_expires_at = expiry
        db.add_all([
            PhotoSelection(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=gallery_id, photo_asset_id=photo_id,
                           client_id=owner.id, created_at=expiry - timedelta(days=1)),
            PriceRule(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent_id, minimum_quantity=1, maximum_quantity=None, unit_price_cents=500),
        ])
        db.commit()
    authenticate_client(client, owner.phone_e164)
    journey = next(
        item for item in client.get("/library").json()["journeys"]
        if item["id"] == str(parent_id)
    )
    assert journey["selection"]["items"][0]["preview_url"] is None
    assert client.get(f"/gallery/{gallery_id}/photos/{photo_id}/preview").status_code == 404
    assert client.get(f"/gallery/{gallery_id}/photos").json()["photos"] == []
    response = client.post(f"/gallery/{gallery_id}/checkout", json={"idempotency_key": "expired-checkout-key-0001"})
    assert response.status_code == 409


def test_expired_folder_keeps_open_order_payment_path_after_grace(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path
):
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Prazo", phone_e164="+5511555555567")
        db.add(owner)
        db.commit()
    gallery_id, photo_id = create_gallery_for_client(client, owner)
    with SessionLocal() as db:
        gallery = db.get(DerivedGallery, gallery_id)
        photo = db.get(PhotoAsset, photo_id)
        expiry = now() - timedelta(days=1)
        db.get(PhotoFolder, photo.folder_id).access_expires_at = expiry
        db.add_all(
            [
                PhotoSelection(tenant_id=FIXTURE_TENANT_ID,
                    derived_gallery_id=gallery_id,
                    photo_asset_id=photo_id,
                    client_id=owner.id,
                    created_at=expiry - timedelta(days=1),
                ),
                PriceRule(tenant_id=FIXTURE_TENANT_ID,
                    parent_gallery_id=gallery.parent_gallery_id,
                    minimum_quantity=1,
                    maximum_quantity=None,
                    unit_price_cents=500,
                ),
            ]
        )
        db.commit()
    authenticate_client(client, owner.phone_e164)
    checkout = client.post(
        f"/gallery/{gallery_id}/checkout",
        json={"idempotency_key": "draft-during-expiration-grace-0001"},
    )
    assert checkout.status_code == 201

    import app.checkout as checkout_module
    import app.folder_access as folder_access_module
    import app.main as main_module
    preview_file = tmp_path / "pending-order-preview.jpg"
    preview_file.write_bytes(b"synthetic-preview")
    monkeypatch.setattr(main_module, "presentation_path", lambda _db, _derivative: preview_file)

    after_grace = expiry + timedelta(days=31)
    monkeypatch.setattr(checkout_module, "now", lambda: after_grace)
    monkeypatch.setattr(folder_access_module, "now", lambda: after_grace)
    monkeypatch.setattr(main_module, "now", lambda: after_grace)
    pending = client.get(f"/gallery/{gallery_id}/orders/{checkout.json()['id']}")
    assert pending.status_code == 200
    assert pending.json()["items"][0]["media_state"] == "available"
    assert pending.json()["items"][0]["preview_url"] is None
    assert client.get(f"/gallery/{gallery_id}/photos/{photo_id}/preview").status_code == 404
    reported = client.post(
        f"/gallery/{gallery_id}/orders/{checkout.json()['id']}/payment-communications",
        json={"idempotency_key": "report-existing-order-after-grace-0001"},
    )
    assert reported.status_code == 201
    with SessionLocal() as db:
        order = db.get(SaleOrder, UUID(checkout.json()["id"]))
        assert order.frozen_at is not None
        assert db.scalar(
            select(PhotoSelection.id).where(
                PhotoSelection.derived_gallery_id == gallery_id,
                PhotoSelection.client_id == owner.id,
            )
        ) is None
    pending_after_report = client.get(f"/gallery/{gallery_id}/orders/{checkout.json()['id']}")
    assert pending_after_report.status_code == 200
    assert pending_after_report.json()["items"][0]["preview_url"] == (
        f"/gallery/{gallery_id}/photos/{photo_id}/preview"
    )
    preview = client.get(pending_after_report.json()["items"][0]["preview_url"])
    assert preview.status_code == 200, preview.text
    assert preview.content == b"synthetic-preview"


def test_private_photo_state_is_new_viewed_then_purchased(client: TestClient):
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente", phone_e164="+5511555555555")
        db.add(owner)
        db.commit()
    gallery_id, photo_id = create_gallery_for_client(client, owner)
    authenticate_client(client, owner.phone_e164)
    initial = client.get(f"/gallery/{gallery_id}/review").json()["photos"][0]
    assert initial["purchase_state"] == "nova"
    assert initial["commercial_state"] == "available"
    with SessionLocal() as db:
        db.add(PhotoView(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=gallery_id, client_id=owner.id, photo_asset_id=photo_id))
        db.commit()
    assert client.get(f"/gallery/{gallery_id}/review").json()["photos"][0]["purchase_state"] == "visualizada mas não comprada"
    with SessionLocal() as db:
        order = SaleOrder(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=gallery_id, client_id=owner.id, payment_status="confirmed", total_cents=100, confirmed_at=now())
        db.add(order)
        db.flush()
        db.add(SaleOrderItem(tenant_id=FIXTURE_TENANT_ID, sale_order_id=order.id, photo_asset_id=photo_id, filename_snapshot="IMG_0001.jpg", unit_price_cents=100))
        db.commit()
    purchased = client.get(f"/gallery/{gallery_id}/review").json()["photos"][0]
    assert purchased["purchase_state"] == "já comprada"
    assert purchased["commercial_state"] == "purchased"
    denied = client.post(f"/gallery/{gallery_id}/photos/{photo_id}/selection")
    assert denied.status_code == 409
    assert denied.json()["detail"] == "Foto indisponível para seleção."


def test_phone_change_preserves_gallery_owner_and_retires_old_phone(client: TestClient):
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente", phone_e164="+5511555555555")
        db.add(owner)
        db.commit()
    gallery_id, _ = create_gallery_for_client(client, owner)
    with SessionLocal() as db:
        stale_session = AuthSession(
            token_hash="old-phone-session",
            role="client",
            subject_id=owner.id,
            expires_at=now() + timedelta(days=1),
        tenant_id=FIXTURE_TENANT_ID, client_subject_id=owner.id)
        db.add(stale_session)
        db.commit()
        stale_session_id = stale_session.id
    authenticate_admin(client)
    with SessionLocal() as db:
        confirmation = AuthChallenge(tenant_id=FIXTURE_TENANT_ID, kind="client_otp", subject="+5511666666666",
            secret_hash=token_hash("123456"), expires_at=now() + timedelta(minutes=10))
        db.add(confirmation)
        db.commit()
        challenge = str(confirmation.id)
    assert client.post(f"/admin/clients/{owner.id}/phone", json={"phone_e164": "+5511666666666", "challenge_id": challenge, "code": "123456"}).status_code == 200
    with SessionLocal() as db:
        assert db.get(DerivedGallery, gallery_id).client_id == owner.id
        assert db.get(AuthSession, stale_session_id).revoked_at is not None
        phones = list(
            db.scalars(select(ClientPhone).where(ClientPhone.client_id == owner.id))
        )
        assert {phone.phone_e164: phone.active for phone in phones} == {
            "+5511555555555": False,
            "+5511666666666": True,
        }
    client.cookies.clear()
    authenticate_client(client, "+5511666666666")
    assert client.get(f"/gallery/{gallery_id}/review").status_code == 200
    client.cookies.clear()
    old = client.post("/auth/client/challenge", json={"full_name": owner.full_name, "phone": "+5511555555555"})
    assert old.status_code == 401
    with SessionLocal() as db:
        assert not db.scalar(select(ClientPhone).where(ClientPhone.phone_e164 == "+5511555555555", ClientPhone.active.is_(True)))


def test_unlisted_source_link_registers_client_without_exposing_photos(client: TestClient):
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente", phone_e164="+5511555555555")
        parent = ParentGallery(
            tenant_id=FIXTURE_TENANT_ID,
            name="Evento coletivo", access_mode="collective_protected"
        )
        db.add_all([owner, parent])
        db.flush()
        _, access_token = issue_gallery_capability(
            db, parent_gallery_id=parent.id, scope="public_gallery"
        , tenant_id=FIXTURE_TENANT_ID)
        db.commit()
    challenge = client.post(
        "/auth/client/challenge",
        json={
            "full_name": owner.full_name,
            "phone": owner.phone_e164,
            "access_token": access_token,
        },
    ).json()["challenge_id"]
    with SessionLocal() as db:
        db.get(AuthChallenge, UUID(challenge)).secret_hash = token_hash("123456")
        db.commit()
    assert client.post("/auth/client/verify", json={"challenge_id": challenge, "code": "123456", "access_token": access_token}).json() == {"destination": "/library?access=pending"}
    with SessionLocal() as db:
        assert db.scalar(select(ParentGalleryRegistration).where(ParentGalleryRegistration.parent_gallery_id == parent.id, ParentGalleryRegistration.client_id == owner.id)).status == "pending"


def test_legacy_clone_is_rejected_and_client_selection_remains_isolated(client: TestClient):
    with SessionLocal() as db:
        mother = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Mãe", phone_e164="+5511555555555")
        father = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Pai", phone_e164="+5511444444444")
        db.add_all([mother, father])
        db.commit()
    gallery_id, photo_id = create_gallery_for_client(client, mother)
    authenticate_admin(client)
    cloned = client.post(f"/admin/derived-galleries/{gallery_id}/clone", json={"client_id": str(father.id), "idempotency_key": "father-clone-key-0001"})
    assert cloned.status_code == 410
    with SessionLocal() as db:
        parent_id = db.get(DerivedGallery, gallery_id).parent_gallery_id
    father_gallery_id = str(create_empty_private_gallery(
        client, parent_id=parent_id, client_id=father.id, name="Fotos do Pai",
    ))
    client.cookies.clear()
    authenticate_client(client, father.phone_e164)
    assert client.post(f"/gallery/{father_gallery_id}/photos/{photo_id}/selection").status_code == 404
    with SessionLocal() as db:
        parent_id = db.get(DerivedGallery, UUID(father_gallery_id)).parent_gallery_id
    assert client.post(f"/public-galleries/{parent_id}/photos/{photo_id}/selection").status_code == 201
    client.cookies.clear()
    authenticate_client(client, mother.phone_e164)
    assert client.get(f"/gallery/{gallery_id}/review").json()["photos"][0]["selected"] is False
    client.cookies.clear()
    authenticate_admin(client)
    selection = client.get(f"/admin/derived-galleries/{father_gallery_id}/selection")
    assert selection.status_code == 200
    assert selection.json()["selection_count"] == 0
    with SessionLocal() as db:
        assert db.scalar(select(PhotoSelection.id).where(
            PhotoSelection.parent_gallery_id == parent_id,
            PhotoSelection.client_id == father.id,
            PhotoSelection.photo_asset_id == photo_id,
        )) is not None
    assert selection.json()["photos"] == []
    exported = client.get(f"/admin/derived-galleries/{father_gallery_id}/selection/export.txt")
    assert exported.status_code == 200
    assert "IMG_0001.jpg" not in exported.text
    assert client.get(f"/admin/derived-galleries/{father_gallery_id}/selection/export.csv").headers["content-type"].startswith("text/csv")
    assert client.get(f"/admin/derived-galleries/{father_gallery_id}/selection/export.html").status_code == 409
    overview = client.get("/admin/parent-galleries/overview?query=Evento")
    assert overview.status_code == 200
    assert overview.json()["parent_galleries"][0]["private_gallery_count"] == 2
    assert client.patch(f"/admin/derived-galleries/{father_gallery_id}", json={"access_enabled": False}).status_code == 200
    client.cookies.clear()
    authenticate_client(client, father.phone_e164)
    assert client.get(f"/gallery/{father_gallery_id}/review").status_code == 403
    client.cookies.clear()
    authenticate_client(client, mother.phone_e164)
    assert client.get(f"/gallery/{gallery_id}/review").status_code == 200


def test_legacy_gallery_link_redirects_only_its_client_to_canonical_collection(
    client: TestClient,
) -> None:
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Proprietária", phone_e164="+5511444444433")
        other = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Outra cliente", phone_e164="+5511444444422")
        db.add_all([owner, other])
        db.commit()
    gallery_id, _ = create_gallery_for_client(client, owner)
    with SessionLocal() as db:
        parent_id = db.get(DerivedGallery, gallery_id).parent_gallery_id
        registration = db.scalar(select(ParentGalleryRegistration).where(
            ParentGalleryRegistration.parent_gallery_id == parent_id,
            ParentGalleryRegistration.client_id == owner.id,
        ))
        if registration:
            registration.status = "active"
        else:
            db.add(ParentGalleryRegistration(tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent_id, client_id=owner.id, status="active"
            ))
        db.commit()
    client.cookies.clear()
    authenticate_client(client, other.phone_e164)
    assert client.get(f"/gallery/{gallery_id}").status_code == 403
    client.cookies.clear()
    authenticate_client(client, owner.phone_e164)
    response = client.get(f"/gallery/{gallery_id}")
    assert response.status_code == 200
    assert response.json()["redirect_url"] == f"/public-galleries/{parent_id}"
    with SessionLocal() as db:
        db.get(DerivedGallery, gallery_id).access_enabled = False
        db.commit()
    assert client.get(f"/gallery/{gallery_id}").json()["redirect_url"] == "/library/purchases"


def test_confirmed_purchase_download_embeds_preview_without_server_export(
    client: TestClient, tmp_path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    derivative_root = tmp_path / "derivatives"
    monkeypatch.setenv("MEDIA_DERIVATIVES_ROOT", str(derivative_root))
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Ana & Bia", phone_e164="+5511555555188")
        db.add(owner)
        db.commit()
        owner_id = owner.id
    gallery_id, photo_id = create_gallery_for_client(client, owner)
    authenticate_admin(client)
    endpoint = f"/admin/derived-galleries/{gallery_id}/selection/export.html"
    assert client.get(endpoint).status_code == 409
    image = BytesIO()
    Image.new("RGB", (12, 8), color=(20, 80, 120)).save(image, format="JPEG")
    preview = derivative_root / str(photo_id) / "admin_preview.jpg"
    preview.parent.mkdir(parents=True)
    preview.write_bytes(image.getvalue())
    with SessionLocal() as db:
        db.add(MediaDerivative(tenant_id=FIXTURE_TENANT_ID,
            photo_asset_id=photo_id, variant="admin_preview",
            relative_path=f"{photo_id}/admin_preview.jpg", status="ready", width=12, height=8,
        ))
        order = SaleOrder(tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=gallery_id, client_id=owner_id,
            payment_status="confirmed", total_cents=700, confirmed_at=now(),
        )
        db.add(order)
        db.flush()
        db.add(SaleOrderItem(tenant_id=FIXTURE_TENANT_ID,
            sale_order_id=order.id, photo_asset_id=photo_id,
            filename_snapshot="FOTO_001.jpg", unit_price_cents=700,
        ))
        db.commit()
    before = {path.relative_to(tmp_path) for path in tmp_path.rglob("*") if path.is_file()}
    exported = client.get(endpoint)
    after = {path.relative_to(tmp_path) for path in tmp_path.rglob("*") if path.is_file()}
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("text/html")
    assert exported.headers["content-disposition"] == 'attachment; filename="fotos-compradas-Ana-Bia.html"; filename*=UTF-8\'\'fotos-compradas-Ana%20%26%20Bia.html'
    assert exported.headers["cache-control"] == "private, no-store"
    assert "Ana &amp; Bia" in exported.text
    assert "FOTO_001.jpg" in exported.text
    assert "Gerado em:" in exported.text
    assert base64.b64encode(image.getvalue()).decode("ascii") in exported.text
    assert "<img src=\"data:image/jpeg;base64," in exported.text
    assert before == after


def test_purchased_photos_filename_safely_supports_unicode_and_special_characters():
    disposition = _purchased_photos_content_disposition('Ána / Bia:*? "Equipe" <foto>|\x01')

    assert disposition == 'attachment; filename="fotos-compradas-Ana-Bia-Equipe-foto.html"; filename*=UTF-8\'\'fotos-compradas-%C3%81na%20Bia%20Equipe%20foto.html'
    assert "\r" not in disposition and "\n" not in disposition
    assert disposition.endswith(".html")


def test_admin_gallery_deadline_write_paths_are_rejected(client: TestClient):
    with SessionLocal() as db:
        person = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente", phone_e164="+5511333333333")
        db.add(person)
        db.commit()
    gallery_id, _ = create_gallery_for_client(client, person, expires=True)
    authenticate_admin(client)
    frozen = client.get("/admin/derived-galleries?tab=frozen&query=Cliente")
    assert frozen.status_code == 200
    assert frozen.json()["total"] == 1
    listed_gallery = frozen.json()["galleries"][0]
    assert listed_gallery["client_count"] == 1
    assert listed_gallery["responsible_count"] == listed_gallery["client_count"]
    detail = client.get(f"/admin/derived-galleries/{gallery_id}")
    assert detail.status_code == 200
    assert detail.json()["client"] == detail.json()["responsible"]
    assert detail.json()["client"]["name"] == "Cliente"
    assert detail.json()["link"] is None
    with SessionLocal() as db:
        previous_legacy_expiry = db.get(DerivedGallery, gallery_id).selection_expires_at
        legacy_request = GalleryReopeningRequest(
            tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=gallery_id,
            requested_by_client_id=person.id,
            idempotency_key="legacy-reopening-no-folder-0001",
        )
        db.add(legacy_request)
        db.commit()
        legacy_request_id = legacy_request.id
    old_reopening = client.post(
        f"/admin/gallery-reopening-requests/{legacy_request_id}/decision",
        json={"decision": "approved", "access_duration_days": 7},
    )
    assert old_reopening.status_code == 409
    assert "não identifica uma pasta" in old_reopening.json()["detail"]
    with SessionLocal() as db:
        assert db.get(DerivedGallery, gallery_id).selection_expires_at == previous_legacy_expiry
        assert db.get(GalleryReopeningRequest, legacy_request_id).status == "pending"
    renewal = client.post(
        f"/admin/derived-galleries/{gallery_id}/renew",
        json={"selection_expires_at": (now() + timedelta(days=2)).isoformat()},
    )
    assert renewal.status_code == 410
    assert "individualmente por pasta" in renewal.json()["detail"]
    with SessionLocal() as db:
        assert db.get(DerivedGallery, gallery_id).selection_expires_at == previous_legacy_expiry
    assert client.get("/admin/derived-galleries?tab=frozen").json()["total"] == 1
    assert client.get("/admin/derived-galleries?tab=active").json()["total"] == 0




@pytest.mark.parametrize("path", [
    "/admin/statistics",
    "/admin/statistics/report",
    "/admin/statistics/csv-access",
    "/admin/statistics/report.html",
    "/admin/statistics/report.csv",
    "/admin/statistics/filters",
    "/admin/statistics/selected-not-purchased.txt",
    "/admin/statistics/purchased.txt",
])
def test_statistics_routes_are_retired(client: TestClient, path: str):
    assert client.get(path).status_code == 404


def test_admin_manages_preparing_folders_without_storage_urls(client: TestClient) -> None:
    authenticate_admin(client)
    parent_id = UUID(client.post("/admin/parent-galleries", json={"name": "Festa escolar"}).json()["id"])

    created = client.post(
        f"/admin/parent-galleries/{parent_id}/folders",
        json={"name": "Entrega inicial", "access_duration_days": 7},
    )
    assert created.status_code == 201
    folder_id = UUID(created.json()["id"])
    assert created.json() == {
        "id": str(folder_id),
        "status": "preparing",
        "position": 0,
        "access_duration_days": 7,
        "access_expires_at": None,
    }

    listing = client.get(f"/admin/parent-galleries/{parent_id}/folders")
    assert listing.status_code == 200
    assert listing.json() == {
        "total": 1,
        "folders": [
            {
                "id": str(folder_id),
                "name": "Entrega inicial",
                "audience_scope": "all",
                "status": "preparing",
                "access_duration_days": 7,
                "access_expires_at": None,
                    "position": 0,
                    "photo_count": 0,
                    "publication_counts": {
                        "published": 0,
                        "ready_to_publish": 0,
                        "processing": 0,
                        "failed": 0,
                    },
                    "preview_url": None,
                    "released_at": None,
                    "media_state": "available",
                    "can_renew_deadline": False,
            }
        ],
    }
    assert "storage_key" not in listing.text

    renamed = client.patch(f"/admin/photo-folders/{folder_id}", json={"name": "Dia da apresentação"})
    assert renamed.status_code == 200
    assert renamed.json() == {"id": str(folder_id), "name": "Dia da apresentação"}

    with SessionLocal() as db:
        db.get(PhotoFolder, folder_id).status = "released"  # type: ignore[union-attr]
        db.commit()
    renamed_released = client.patch(f"/admin/photo-folders/{folder_id}", json={"name": "  Lote corrigido  "})
    assert renamed_released.status_code == 200
    assert renamed_released.json() == {"id": str(folder_id), "name": "Lote corrigido"}


def test_rename_released_common_restricted_and_legacy_folders_preserves_audience_and_commerce(
    client: TestClient,
) -> None:
    authenticate_admin(client)
    with SessionLocal() as db:
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Evento renomeável")
        person = Client(
            tenant_id=FIXTURE_TENANT_ID,
            full_name="Cliente com pasta restrita",
            phone_e164="+5511999999123",
        )
        db.add_all([parent, person])
        db.flush()
        db.add(GalleryClientState(
            tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, client_id=person.id,
        ))
        public = PhotoFolder(
            tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id,
            name="Pasta comum", audience_scope="all", status="released", position=0,
        )
        restricted = PhotoFolder(
            tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id,
            name="Pasta restrita", audience_scope="selected", status="released", position=1,
        )
        legacy_gallery = DerivedGallery(
            tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id,
            client_id=person.id, name="Galeria privada legada",
        )
        db.add_all([public, restricted, legacy_gallery])
        db.flush()
        legacy_folder = PhotoFolder(
            tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id,
            derived_gallery_id=legacy_gallery.id, name="Pasta exclusiva", status="released",
        )
        db.add(legacy_folder)
        db.flush()
        public_photo = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, folder_id=public.id,
            filename="publica.jpg", storage_key="rename/publica.jpg",
        )
        restricted_photo = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, folder_id=restricted.id,
            filename="restrita.jpg", storage_key="rename/restrita.jpg",
        )
        legacy_photo = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id,
            derived_gallery_id=legacy_gallery.id, folder_id=legacy_folder.id,
            filename="exclusiva.jpg", storage_key="rename/exclusiva.jpg",
        )
        db.add_all([public_photo, restricted_photo, legacy_photo])
        db.flush()
        grant = FolderClientGrant(
            tenant_id=FIXTURE_TENANT_ID, folder_id=restricted.id,
            parent_gallery_id=parent.id, client_id=person.id,
        )
        selection = PhotoSelection(
            tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id,
            photo_asset_id=public_photo.id, client_id=person.id,
        )
        order = SaleOrder(
            tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, client_id=person.id,
            payment_status="confirmed", total_cents=700, confirmed_at=now(),
        )
        db.add_all([grant, selection, order])
        db.flush()
        order_item = SaleOrderItem(
            tenant_id=FIXTURE_TENANT_ID, sale_order_id=order.id, photo_asset_id=public_photo.id,
            filename_snapshot=public_photo.filename, folder_id_snapshot=public.id,
            folder_name_snapshot=public.name, unit_price_cents=700,
        )
        db.add(order_item)
        db.commit()
        parent_id = parent.id
        public_id, restricted_id = public.id, restricted.id
        legacy_folder_id = legacy_folder.id
        expected_photo_ids = {public_photo.id, restricted_photo.id, legacy_photo.id}
        expected_grant_id = grant.id
        expected_selection_id = selection.id
        expected_order_id, expected_item_id = order.id, order_item.id

    with SessionLocal() as db:
        before_commerce = (
            db.scalar(select(func.count()).select_from(PhotoSelection)),
            db.scalar(select(func.coalesce(func.sum(SaleOrder.total_cents), 0))),
        )

    renamed_public = client.patch(
        f"/admin/photo-folders/{public_id}", json={"name": "  Retratos comuns  "}
    )
    renamed_restricted = client.patch(
        f"/admin/photo-folders/{restricted_id}", json={"name": " Retratos da Ana "}
    )
    renamed_legacy = client.patch(
        f"/admin/photo-folders/{legacy_folder_id}", json={"name": " Retratos exclusivos "}
    )
    assert renamed_public.status_code == 200
    assert renamed_public.json() == {"id": str(public_id), "name": "Retratos comuns"}
    assert renamed_restricted.status_code == 200
    assert renamed_restricted.json() == {"id": str(restricted_id), "name": "Retratos da Ana"}
    assert renamed_legacy.status_code == 200
    assert renamed_legacy.json() == {"id": str(legacy_folder_id), "name": "Retratos exclusivos"}
    assert client.patch(f"/admin/photo-folders/{public_id}", json={"name": "   "}).status_code == 422
    assert client.patch(f"/admin/photo-folders/{public_id}", json={"name": "x" * 201}).status_code == 422

    with SessionLocal() as db:
        public_after = db.get(PhotoFolder, public_id)
        restricted_after = db.get(PhotoFolder, restricted_id)
        legacy_after = db.get(PhotoFolder, legacy_folder_id)
        assert public_after is not None and public_after.name == "Retratos comuns"
        assert restricted_after is not None and restricted_after.name == "Retratos da Ana"
        assert legacy_after is not None and legacy_after.name == "Retratos exclusivos"
        assert (public_after.status, public_after.audience_scope) == ("released", "all")
        assert (restricted_after.status, restricted_after.audience_scope) == ("released", "selected")
        assert (legacy_after.status, legacy_after.derived_gallery_id is not None) == ("released", True)
        assert set(db.scalars(select(PhotoAsset.id).where(
            PhotoAsset.folder_id.in_((public_id, restricted_id, legacy_folder_id))
        ))) == expected_photo_ids
        assert db.scalar(select(FolderClientGrant.id).where(
            FolderClientGrant.folder_id == restricted_id,
        )) == expected_grant_id
        assert db.scalar(select(PhotoSelection.id)) == expected_selection_id
        preserved_order = db.get(SaleOrder, expected_order_id)
        preserved_item = db.get(SaleOrderItem, expected_item_id)
        assert preserved_order is not None and preserved_order.total_cents == 700
        assert preserved_item is not None
        assert (preserved_item.folder_id_snapshot, preserved_item.folder_name_snapshot) == (
            public_id, "Pasta comum",
        )
        after_commerce = (
            db.scalar(select(func.count()).select_from(PhotoSelection)),
            db.scalar(select(func.coalesce(func.sum(SaleOrder.total_cents), 0))),
        )
        assert after_commerce == before_commerce
        assert db.get(ParentGallery, parent_id) is not None


def test_blocked_parent_gallery_rejects_new_folder_and_photo(client: TestClient) -> None:
    authenticate_admin(client)
    parent_id = UUID(client.post("/admin/parent-galleries", json={"name": "Evento bloqueado"}).json()["id"])
    client.patch(f"/admin/parent-galleries/{parent_id}/settings", json={"active": False})
    rejected_folder = client.post(
        f"/admin/parent-galleries/{parent_id}/folders",
        json={"name": "Nova rodada", "access_duration_days": 7},
    )
    assert rejected_folder.status_code == 409
    assert rejected_folder.json()["detail"] == "A galeria está bloqueada para novas pastas."

    with SessionLocal() as db:
        folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent_id, name="Rodada anterior")
        db.add(folder)
        db.commit()
        folder_id = folder.id
    rejected_photo = register_legacy_photo(client,
        f"/admin/photo-folders/{folder_id}/photos",
        json={"filename": "BLOQUEADA.jpg", "storage_key": "blocked/BLOQUEADA.jpg"},
    )
    assert rejected_photo.status_code == 409
    assert rejected_photo.json()["detail"] == "A galeria está bloqueada para novas fotos."
    with SessionLocal() as db:
        parent = db.get(ParentGallery, parent_id)
        assert parent is not None
        parent.lifecycle_status = "deleting"
        db.commit()
    rename_rejected = client.patch(f"/admin/photo-folders/{folder_id}", json={"name": "Bloqueada"})
    assert rename_rejected.status_code == 409


def test_folder_upload_accepts_only_preparing_jpeg_and_reports_file_state(
    client: TestClient, tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("MEDIA_SOURCE_ROOT", str(tmp_path / "source"))
    authenticate_admin(client)
    parent_response = client.post("/admin/parent-galleries", json={"name": "Formatura"})
    assert parent_response.status_code == 201, parent_response.text
    parent_id = UUID(parent_response.json()["id"])
    folder_id = UUID(
        client.post(
            f"/admin/parent-galleries/{parent_id}/folders",
            json={"name": "Lote 1", "access_duration_days": 7},
        ).json()["id"]
    )
    image = BytesIO()
    Image.new("RGB", (16, 16), color=(10, 20, 30)).save(image, format="JPEG")
    fingerprint = sha256(image.getvalue()).hexdigest()
    photo_id = UUID(
        register_legacy_photo(client,
            f"/admin/photo-folders/{folder_id}/photos",
            json={"filename": "IMG_001.jpg", "storage_key": f"formatura/lote-1/{fingerprint}.jpg"},
        ).json()["id"]
    )
    rejected = client.put(
        f"/admin/photo-assets/{photo_id}/source", content=b"not-a-jpeg", headers={"content-type": "image/jpeg"}
    )
    assert rejected.status_code == 409
    assert rejected.json()["detail"] == "A imagem não corresponde à identidade cadastrada."
    rejected_raw = client.put(
        f"/admin/photo-assets/{photo_id}/source",
        content=b"synthetic-raw",
        headers={"content-type": "application/octet-stream"},
    )
    assert rejected_raw.status_code == 415
    assert rejected_raw.json()["detail"] == "Envie uma imagem JPEG."

    uploaded = client.put(
        f"/admin/photo-assets/{photo_id}/source",
        content=image.getvalue(),
        headers={"content-type": "image/jpeg"},
    )
    assert uploaded.status_code == 202
    listing = client.get(f"/admin/photo-folders/{folder_id}/photos")
    assert listing.json()["photos"] == [
        {
            "id": str(photo_id),
            "name": "IMG_001.jpg",
            "content_fingerprint": fingerprint,
            "preview_url": None,
            "status": "queued",
            "publication_state": "processing",
            "available": False,
            "width": None,
            "height": None,
            "error": None,
            "can_delete": True,
            "is_cover": False,
        }
    ]
    assert "storage_key" not in listing.text

    with SessionLocal() as db:
        db.get(PhotoFolder, folder_id).status = "released"  # type: ignore[union-attr]
        db.commit()
    assert register_legacy_photo(client,
        f"/admin/photo-folders/{folder_id}/photos",
        json={"filename": "IMG_002.jpg", "storage_key": "formatura/lote-1/IMG_002.jpg"},
    ).status_code == 201
    assert client.put(
        f"/admin/photo-assets/{photo_id}/source",
        content=image.getvalue(),
        headers={"content-type": "image/jpeg"},
    ).status_code == 202


def test_folder_publish_is_idempotent_and_private_assignment_is_explicit(client: TestClient) -> None:
    from datetime import timedelta

    owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Dona da galeria", phone_e164="+5511999998888")
    with SessionLocal() as db:
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Evento público")
        db.add_all([owner, parent])
        db.flush()
        private_gallery = DerivedGallery(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id, client_id=owner.id, name="Fotos da família"
        )
        folder = PhotoFolder(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            name="Rodada 1",
            access_duration_days=7,
        )
        db.add_all([private_gallery, folder])
        db.flush()
        photo = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            folder_id=folder.id,
            filename="FILHO_001.jpg",
            storage_key="event/round-1/FILHO_001.jpg",
            available=False,
        )
        db.add(photo)
        db.commit()
        parent_id, owner_id = parent.id, owner.id
        gallery_id, folder_id, photo_id = private_gallery.id, folder.id, photo.id

    authenticate_admin(client)
    mark_photo_ready(photo_id)
    first = client.post(f"/admin/photo-folders/{folder_id}/publish", json={})
    assert first.status_code == 200
    assert first.json()["status"] == "released"
    assert first.json()["published_count"] == 1
    with SessionLocal() as db:
        released_folder = db.get(PhotoFolder, folder_id)
        first_released_at = released_folder.released_at
        first_access_expires_at = released_folder.access_expires_at
        assert first_released_at is not None
        assert first_access_expires_at - first_released_at == timedelta(days=7)
    second = client.post(f"/admin/photo-folders/{folder_id}/publish", json={})
    assert second.status_code == 200
    assert second.json()["published_count"] == 0
    with SessionLocal() as db:
        released_folder = db.get(PhotoFolder, folder_id)
        assert released_folder.released_at == first_released_at
        assert released_folder.access_expires_at == first_access_expires_at
        assert db.scalar(
            select(DerivedGalleryPhoto).where(
                DerivedGalleryPhoto.derived_gallery_id == gallery_id
            )
        ) is None
    assigned = client.post(
        "/admin/derived-galleries",
        json={
            "parent_gallery_id": str(parent_id),
            "client_id": str(owner_id),
            "name": "Fotos da família",
            "photo_ids": [str(photo_id)],
        },
    )
    assert assigned.status_code == 410
    linked_gallery_id = create_empty_private_gallery(
        client,
        parent_id=parent_id,
        client_id=owner_id,
        name="Fotos da família",
    )
    assert linked_gallery_id == gallery_id
    attach_legacy_admin_reference(gallery_id, photo_id)

    client.cookies.clear()
    authenticate_client(client, "+5511999998888")
    visible = client.get(f"/gallery/{gallery_id}/photos")
    assert visible.status_code == 200
    assert visible.json()["photos"] == [
        {"id": str(photo_id), "name": "FILHO_001.jpg", "preview_url": f"/gallery/{gallery_id}/photos/{photo_id}/preview", "width": 1200, "height": 800}
    ]
    private_folders = client.get(f"/gallery/{gallery_id}/folders").json()
    assert private_folders["total"] == 1
    folder_payload = private_folders["folders"][0]
    assert folder_payload["id"] == str(folder_id)
    assert folder_payload["name"] == "Rodada 1"
    assert folder_payload["photo_count"] == 1
    assert folder_payload["audience_scope"] == "all"
    assert folder_payload["access_duration_days"] == 7
    assert folder_payload["access_expires_at"] is not None
    assert folder_payload["access_open"] is True
    assert folder_payload["media_state"] == "available"
    assert folder_payload["can_request_reopening"] is False
    assert folder_payload["reopening_request"] is None
    expected_deadlines = [{
        "folder_id": str(folder_id),
        "folder_name": "Rodada 1",
        "expires_at": folder_payload["access_expires_at"],
    }]
    expected_private = [{
        "id": str(gallery_id),
        "name": "Fotos da família",
        "message": "",
        "selection_expires_at": None,
        "gallery_status": "active",
        "membership_status": "active",
        "browse_url": f"/gallery/{gallery_id}",
        "origin_removed": False,
        "origin": {
                "id": str(parent_id),
                "name": "Evento público",
                "available": True,
                "browse_url": f"/public-galleries/{parent_id}",
        },
        "folders": [{"id": str(folder_id), "name": "Rodada 1"}],
        "selection_deadlines": expected_deadlines,
    }]
    library = client.get("/library").json()
    assert [item["id"] for item in library["public_galleries"]] == [str(parent_id)]
    assert library["public_galleries"][0]["browse_url"] == f"/public-galleries/{parent_id}"
    assert library["public_galleries"][0]["selection_deadlines"] == expected_deadlines
    assert library["private_galleries"] == expected_private
    assert library["galleries"] == expected_private
    assert len(library["journeys"]) == 1
    journey = library["journeys"][0]
    assert journey["id"] == str(parent_id)
    assert journey["primary_surface"] == "public"
    assert journey["browse_url"] == f"/public-galleries/{parent_id}"
    assert journey["private_gallery"]["id"] == str(gallery_id)
    assert journey["selection_deadlines"] == expected_deadlines
    assert journey["selection"]["quantity"] == 0
    assert journey["has_prepared_photos"] is True
    assert journey["actions"] == {
        "continue_url": f"/public-galleries/{parent_id}",
        "review_url": None,
        "orders_url": None,
        "prepared_url": f"/gallery/{gallery_id}",
        "fallback_url": None,
    }


def test_synthetic_gallery_flow_keeps_the_second_folder_administrative(client: TestClient) -> None:
    """Fluxo de aceite: uma rodada liberada não torna a próxima visível."""
    authenticate_admin(client)
    parent_id = UUID(client.post("/admin/parent-galleries", json={"name": "Evento de teste"}).json()["id"])
    first_folder_id = UUID(
        client.post(
            f"/admin/parent-galleries/{parent_id}/folders",
            json={"name": "Rodada 1", "access_duration_days": 7},
        ).json()["id"]
    )
    second_folder_id = UUID(
        client.post(
            f"/admin/parent-galleries/{parent_id}/folders",
            json={"name": "Rodada 2", "access_duration_days": 7},
        ).json()["id"]
    )
    client_id = UUID(
        client.post(
            "/admin/clients", json={"full_name": "Cliente sintética", "phone_e164": "+5511999991234"}
        ).json()["id"]
    )
    photo_id = UUID(
        register_legacy_photo(client,
            f"/admin/photo-folders/{first_folder_id}/photos",
            json={"filename": "TESTE_001.jpg", "storage_key": "synthetic/round-1/TESTE_001.jpg"},
        ).json()["id"]
    )
    preparing_photo_id = UUID(
        register_legacy_photo(client,
            f"/admin/photo-folders/{second_folder_id}/photos",
            json={"filename": "AINDA_NAO_LIBERADA.jpg", "storage_key": "synthetic/round-2/AINDA_NAO_LIBERADA.jpg"},
        ).json()["id"]
    )
    mark_photo_ready(photo_id)
    with SessionLocal() as db:
        db.add(MediaDerivative(tenant_id=FIXTURE_TENANT_ID, photo_asset_id=photo_id, variant="admin_preview", relative_path=f"{photo_id}/admin_preview.jpg", status="ready", width=1200, height=800))
        db.commit()
    released = client.post(
        f"/admin/photo-folders/{first_folder_id}/release", json={"gallery_ids": []}
    )
    assert released.status_code == 200, released.json()
    derived_gallery_id = create_empty_private_gallery(
        client,
        parent_id=parent_id,
        client_id=client_id,
        name="Histórico da cliente sintética",
    )
    attach_legacy_admin_reference(derived_gallery_id, photo_id)
    folders = client.get(f"/admin/parent-galleries/{parent_id}/folders").json()["folders"]
    assert {
        key: value for key, value in folders[0].items()
        if key not in {"released_at", "access_duration_days", "access_expires_at"}
    } == {
        "id": str(first_folder_id),
        "name": "Rodada 1",
        "audience_scope": "all",
        "status": "released",
        "position": 0,
        "photo_count": 1,
        "preview_url": f"/admin/photo-assets/{photo_id}/watermarked-preview",
        "media_state": "available",
        "can_renew_deadline": False,
        "publication_counts": {
            "published": 1,
            "ready_to_publish": 0,
            "processing": 0,
            "failed": 0,
        },
    }
    assert folders[0]["released_at"] is not None
    assert folders[0]["access_duration_days"] == 7
    assert folders[0]["access_expires_at"] is not None
    assert folders[1:] == [
        {
            "id": str(second_folder_id),
            "name": "Rodada 2",
            "audience_scope": "all",
            "status": "preparing",
            "access_duration_days": 7,
            "access_expires_at": None,
            "position": 1,
            "photo_count": 1,
            "preview_url": None,
            "media_state": "available",
            "released_at": None,
            "can_renew_deadline": False,
            "publication_counts": {
                "published": 0,
                "ready_to_publish": 0,
                "processing": 1,
                "failed": 0,
            },
        },
    ]

    with SessionLocal() as db:
        db.add(DerivedGalleryPhoto(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=derived_gallery_id, photo_asset_id=preparing_photo_id))
        db.commit()
    assert client.put(f"/admin/parent-galleries/{parent_id}/cover", json={"photo_id": str(photo_id)}).status_code == 200

    client.cookies.clear()
    authenticate_client(client, "+5511999991234")
    assert client.get(f"/gallery/{derived_gallery_id}/photos").json()["photos"] == [
        {
            "id": str(photo_id),
                "name": "TESTE_001.jpg",
                "preview_url": f"/gallery/{derived_gallery_id}/photos/{photo_id}/preview",
                "width": 1200,
                "height": 800,
            }
    ]
    private_folder_rows = client.get(f"/gallery/{derived_gallery_id}/folders").json()["folders"]
    assert len(private_folder_rows) == 1
    assert private_folder_rows[0]["id"] == str(first_folder_id)
    assert private_folder_rows[0]["name"] == "Rodada 1"
    assert private_folder_rows[0]["photo_count"] == 1
    review = client.get(f"/gallery/{derived_gallery_id}/review")
    assert review.status_code == 200
    assert review.json()["gallery"]["cover_preview_url"] == f"/gallery/{derived_gallery_id}/cover-preview"
    assert review.json()["gallery"]["folder_display_mode"] == "individual"
    assert review.json()["gallery"]["cover_title_font"] == "system-sans"
    assert [photo["id"] for photo in review.json()["photos"]] == [str(photo_id)]


@pytest.mark.parametrize("clean_ready", [True, False])
def test_private_gallery_serves_dedicated_cover_without_exposing_it_as_content(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path, clean_ready
) -> None:
    derivative_root = tmp_path / "derivatives"
    monkeypatch.setenv("MEDIA_DERIVATIVES_ROOT", str(derivative_root))
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente da capa", phone_e164="+5511555554123")
        parent = ParentGallery(
            tenant_id=FIXTURE_TENANT_ID,
            name="Evento com capa dedicada",
            folder_display_mode="sequential",
            cover_title_font="handwritten-caveat",
        )
        db.add_all([owner, parent])
        db.flush()
        content_folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            name="Conteúdo",
            purpose="content",
            status="released",
        )
        cover_folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            name="Ativos de capa",
            purpose="cover_assets",
            position=-1,
        )
        db.add_all([content_folder, cover_folder])
        db.flush()
        content = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            folder_id=content_folder.id,
            filename="conteudo.jpg",
            storage_key="tests/conteudo-capa-dedicada.jpg",
            available=True,
        )
        cover = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            folder_id=cover_folder.id,
            filename="capa.jpg",
            storage_key="tests/capa-dedicada.jpg",
            available=False,
        )
        db.add_all([content, cover])
        db.flush()
        parent.cover_photo_id = cover.id
        gallery = DerivedGallery(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            client_id=owner.id,
            name="Privada com capa",
        )
        db.add(gallery)
        db.flush()
        db.add(DerivedGalleryPhoto(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=gallery.id, photo_asset_id=content.id))
        for photo in (content, cover):
            relative_path = f"{photo.id}/client_preview.jpg"
            target = derivative_root / relative_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"preview-protegida")
            db.add(
                MediaDerivative(tenant_id=FIXTURE_TENANT_ID,
                    photo_asset_id=photo.id,
                    variant="client_preview",
                    relative_path=relative_path,
                    status="ready",
                    width=1600,
                    height=900,
                )
            )
        if clean_ready:
            clean_path = f"{cover.id}/admin_preview.jpg"
            (derivative_root / clean_path).write_bytes(b"capa-limpa")
            db.add(MediaDerivative(tenant_id=FIXTURE_TENANT_ID, photo_asset_id=cover.id, variant="admin_preview", relative_path=clean_path, status="ready", width=900, height=1600))
        db.commit()
        gallery_id = gallery.id
        cover_id = cover.id
        content_id = content.id

    assert client.get(f"/gallery/{gallery_id}/cover-preview").status_code in {401, 403}

    authenticate_client(client, "+5511555554123")
    review = client.get(f"/gallery/{gallery_id}/review")
    assert review.status_code == 200
    assert review.json()["gallery"]["cover_preview_url"] == (f"/gallery/{gallery_id}/cover-preview" if clean_ready else None)
    assert review.json()["gallery"]["folder_display_mode"] == "sequential"
    assert review.json()["gallery"]["cover_title_font"] == "handwritten-caveat"
    assert [photo["name"] for photo in review.json()["photos"]] == ["conteudo.jpg"]
    response = client.get(f"/gallery/{gallery_id}/cover-preview")
    assert response.status_code == (200 if clean_ready else 404)
    if clean_ready:
        assert response.content == b"capa-limpa"
    assert client.get(f"/gallery/{gallery_id}/photos/{content_id}/preview").content == b"preview-protegida"
    assert client.get(f"/gallery/{gallery_id}/photos/{cover_id}/preview").status_code in {403, 404}


def test_admin_empty_private_request_keeps_only_public_client_link(client: TestClient) -> None:
    authenticate_admin(client)
    client_id = UUID(client.post("/admin/clients", json={"full_name": "Responsável", "phone_e164": "+5511999997777"}).json()["id"])
    parent_id = UUID(client.post("/admin/parent-galleries", json={"name": "Evento"}).json()["id"])
    created = client.post("/admin/derived-galleries", json={
        "parent_gallery_id": str(parent_id), "client_id": str(client_id), "name": "Histórico da família", "photo_ids": []
    })
    assert created.status_code == 201
    assert created.json()["private_gallery_id"] is None
    with SessionLocal() as db:
        assert db.scalar(select(DerivedGallery)) is None
        registration = db.scalar(select(ParentGalleryRegistration))
        assert registration.client_id == client_id
        assert registration.status == "active"


def test_admin_deletes_private_gallery_without_deleting_public_photo(client: TestClient) -> None:
    authenticate_admin(client)
    owner_id = UUID(client.post("/admin/clients", json={"full_name": "Responsável", "phone_e164": "+5511999996666"}).json()["id"])
    parent_id = UUID(client.post("/admin/parent-galleries", json={"name": "Evento seguro"}).json()["id"])
    empty_folder_id = UUID(client.post(
        f"/admin/parent-galleries/{parent_id}/folders",
        json={"name": "Vazia", "access_duration_days": 7},
    ).json()["id"])
    assert client.delete(f"/admin/photo-folders/{empty_folder_id}").status_code == 204

    folder_id, photo_id = create_folder_photo(
        client, parent_id, storage_key="event/preservada.jpg", ready=True
    )
    assert client.post(
        f"/admin/photo-folders/{folder_id}/release", json={"gallery_ids": []}
    ).status_code == 200
    gallery_id = create_empty_private_gallery(
        client, parent_id=parent_id, client_id=owner_id, name="Sem histórico"
    )
    attach_legacy_admin_reference(gallery_id, photo_id)
    assert client.delete(f"/admin/derived-galleries/{gallery_id}").status_code == 204

    protected_gallery_id = create_empty_private_gallery(
        client, parent_id=parent_id, client_id=owner_id, name="Com histórico"
    )
    attach_legacy_admin_reference(protected_gallery_id, photo_id)
    assert client.delete(f"/admin/derived-galleries/{protected_gallery_id}").status_code == 204
    with SessionLocal() as db:
        assert db.get(PhotoAsset, photo_id) is not None


def test_operational_folder_photos_support_cover_and_safe_deletion(client: TestClient, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MEDIA_SOURCE_ROOT", str(tmp_path / "source"))
    monkeypatch.setenv("MEDIA_DERIVATIVES_ROOT", str(tmp_path / "derivatives"))
    authenticate_admin(client)
    parent_id = UUID(client.post("/admin/parent-galleries", json={"name": "Festa de teste"}).json()["id"])
    folder_id, photo_id = create_folder_photo(
        client, parent_id, filename="FOTO_001.jpg", storage_key="festa/FOTO_001.jpg"
    )
    source = tmp_path / "source" / "festa" / "FOTO_001.jpg"
    preview = tmp_path / "derivatives" / str(photo_id) / "client_preview.jpg"
    source.parent.mkdir(parents=True)
    preview.parent.mkdir(parents=True)
    source.write_bytes(b"synthetic-jpeg")
    preview.write_bytes(b"watermarked-preview")
    with SessionLocal() as db:
        db.add_all(
            [
                MediaJob(tenant_id=FIXTURE_TENANT_ID, photo_asset_id=photo_id, status="completed"),
                MediaDerivative(tenant_id=FIXTURE_TENANT_ID,
                    photo_asset_id=photo_id,
                    variant="client_preview",
                    relative_path=f"{photo_id}/client_preview.jpg",
                    status="ready",
                    width=1200,
                    height=800,
                ),
                MediaDerivative(tenant_id=FIXTURE_TENANT_ID, photo_asset_id=photo_id, variant="admin_preview", relative_path=f"{photo_id}/admin_preview.jpg", status="ready", width=1200, height=800),
            ]
        )
        db.commit()

    listing = client.get(f"/admin/photo-folders/{folder_id}/photos")
    assert listing.status_code == 200
    assert listing.json()["photos"][0] == {
        "id": str(photo_id),
        "name": "FOTO_001.jpg",
        "content_fingerprint": None,
        "preview_url": f"/admin/photo-assets/{photo_id}/watermarked-preview",
        "status": "completed",
        "error": None,
        "can_delete": True,
        "is_cover": False,
        "available": False,
        "publication_state": "ready_to_publish",
        "width": 1200,
        "height": 800,
    }
    assert client.put(
        f"/admin/parent-galleries/{parent_id}/cover", json={"photo_id": str(photo_id)}
    ).status_code == 200
    summary = client.get(f"/admin/parent-galleries/{parent_id}/summary").json()
    assert summary["cover_preview_url"] == f"/admin/photo-assets/{photo_id}/preview"

    assert client.delete(f"/admin/photo-folders/{folder_id}/photos/{photo_id}").status_code == 204
    assert not source.exists()
    assert not preview.exists()
    assert client.get(f"/admin/parent-galleries/{parent_id}/summary").json()["cover_preview_url"] is None


def test_archived_folder_hides_administrative_photo_links_and_blocks_direct_previews(client: TestClient) -> None:
    authenticate_admin(client)
    parent_id = UUID(client.post("/admin/parent-galleries", json={"name": "Evento arquivado"}).json()["id"])
    folder_id, photo_id = create_folder_photo(
        client, parent_id, filename="ARQUIVADA.jpg", storage_key="evento/arquivada.jpg", ready=True
    )
    client_id = UUID(client.post(
        "/admin/clients", json={"full_name": "Cliente arquivada", "phone_e164": "+5511999999988"}
    ).json()["id"])
    gallery_id = create_empty_private_gallery(
        client, parent_id=parent_id, client_id=client_id, name="Privada arquivada",
    )
    private_folder_response = client.post(
        f"/admin/derived-galleries/{gallery_id}/folders",
        json={"name": "Pasta privada arquivada", "access_duration_days": 7},
    )
    assert private_folder_response.status_code == 201
    private_folder_id = UUID(private_folder_response.json()["id"])
    assert private_folder_response.json()["access_duration_days"] == 7
    assert private_folder_response.json()["access_expires_at"] is None
    private_photo_id = UUID(register_legacy_photo(
        client,
        f"/admin/photo-folders/{private_folder_id}/photos",
        json={
            "filename": "PRIVADA_ARQUIVADA.jpg",
            "storage_key": f"private/{gallery_id}/PRIVADA_ARQUIVADA.jpg",
        },
    ).json()["id"])
    assert client.put(
        f"/admin/parent-galleries/{parent_id}/clients/{client_id}"
    ).status_code == 200
    attach_legacy_admin_reference(gallery_id, photo_id)
    with SessionLocal() as db:
        folder = db.get(PhotoFolder, folder_id)
        folder.status = "released"
        private_folder = db.get(PhotoFolder, private_folder_id)
        private_folder.status = "released"
        private_folder.released_at = now()
        private_folder.access_expires_at = now() + timedelta(days=7)
        private_photo = db.get(PhotoAsset, private_photo_id)
        private_photo.available = True
        photo = db.get(PhotoAsset, photo_id)
        db.get(ParentGallery, parent_id).cover_photo_id = photo_id
        db.add_all([
            MediaDerivative(
                tenant_id=FIXTURE_TENANT_ID,
                photo_asset_id=photo_id,
                variant="admin_preview",
                relative_path=f"{photo_id}/admin_preview.jpg",
                status="ready",
                width=120,
                height=80,
            ),
            MediaArchiveCycle(
                tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=photo.parent_gallery_id,
                folder_id=folder_id,
                cycle_number=1,
                state="archived",
            ),
            MediaDerivative(
                tenant_id=FIXTURE_TENANT_ID,
                photo_asset_id=private_photo_id,
                variant="admin_preview",
                relative_path=f"{private_photo_id}/admin_preview.jpg",
                status="ready",
                width=120,
                height=80,
            ),
            MediaArchiveCycle(
                tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=photo.parent_gallery_id,
                folder_id=private_folder_id,
                cycle_number=1,
                state="archived",
            ),
        ])
        order = SaleOrder(
            tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=gallery_id,
            client_id=client_id,
            payment_status="confirmed",
            total_cents=700,
            confirmed_at=now(),
        )
        db.add(order)
        db.flush()
        pending_order = SaleOrder(
            tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=gallery_id,
            client_id=client_id,
            payment_status="pending",
            total_cents=700,
        )
        db.add(pending_order)
        db.flush()
        pending_order_id = pending_order.id
        archive_cycle = db.scalar(select(MediaArchiveCycle).where(
            MediaArchiveCycle.tenant_id == FIXTURE_TENANT_ID,
            MediaArchiveCycle.folder_id == folder_id,
        ))
        db.add(MediaArchiveObject(
            tenant_id=FIXTURE_TENANT_ID,
            cycle_id=archive_cycle.id,
            source_ref=f"cover:{photo_id}:admin_preview",
            object_type="cover_thumbnail",
            mime_type="image/jpeg",
            size_bytes=1,
            sha256="a" * 64,
            remote_object_id="cold-cover-thumbnail",
        ))
        db.add(SaleOrderItem(
            tenant_id=FIXTURE_TENANT_ID,
            sale_order_id=order.id,
            photo_asset_id=photo_id,
            photo_asset_id_snapshot=photo_id,
            folder_id_snapshot=folder_id,
            filename_snapshot="ARQUIVADA.jpg",
            folder_name_snapshot="Rodada 1",
            unit_price_cents=700,
        ))
        db.add(PhotoSelection(
            tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=gallery_id,
            photo_asset_id=photo_id,
            client_id=client_id,
        ))
        db.add(SaleOrderItem(
            tenant_id=FIXTURE_TENANT_ID,
            sale_order_id=pending_order_id,
            photo_asset_id=photo_id,
            photo_asset_id_snapshot=photo_id,
            folder_id_snapshot=folder_id,
            filename_snapshot="ARQUIVADA.jpg",
            folder_name_snapshot="Rodada 1",
            unit_price_cents=700,
        ))
        finalized_order = SaleOrder(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent_id,
            parent_gallery_id_snapshot=parent_id,
            parent_gallery_name_snapshot="Evento arquivado",
            derived_gallery_name_snapshot="",
            client_id=client_id,
            payment_status="not_required",
            payment_required_snapshot=False,
            frozen_at=now(),
            total_cents=0,
        )
        db.add(GalleryClientState(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent_id,
            client_id=client_id,
        ))
        db.flush()
        db.add(finalized_order)
        db.flush()
        finalized_order_item = SaleOrderItem(
            tenant_id=FIXTURE_TENANT_ID,
            sale_order_id=finalized_order.id,
            photo_asset_id=photo_id,
            photo_asset_id_snapshot=photo_id,
            folder_id_snapshot=folder_id,
            filename_snapshot="ARQUIVADA.jpg",
            folder_name_snapshot="Rodada 1",
            unit_price_cents=0,
        )
        db.add(finalized_order_item)
        db.flush()
        finalized_order_item_id = finalized_order_item.id
        db.commit()

    folders = client.get(f"/admin/parent-galleries/{parent_id}/folders").json()["folders"]
    archived_folder = next(item for item in folders if item["id"] == str(folder_id))
    assert archived_folder["media_state"] == "archived"
    assert archived_folder["preview_url"] is None
    archived_upload = client.put(
        f"/admin/photo-assets/{photo_id}/source",
        content=b"invalid bytes must not be parsed for an archived folder",
        headers={"content-type": "image/jpeg"},
    )
    assert archived_upload.status_code == 409
    assert archived_upload.json()["detail"] == "A pasta está em uma etapa de arquivo ou recuperação."

    photos = client.get(f"/admin/photo-folders/{folder_id}/photos").json()
    assert photos["folder"]["media_state"] == "archived"
    assert photos["photos"][0]["preview_url"] is None
    assert photos["photos"][0]["can_delete"] is False
    assert client.get(f"/admin/photo-assets/{photo_id}/media-status").json()["media_state"] == "archived"
    with SessionLocal() as db:
        archived_item = db.scalar(select(SaleOrderItem).where(
            SaleOrderItem.sale_order_id == pending_order_id,
            SaleOrderItem.photo_asset_id == photo_id,
        ))
        archived_item_id = archived_item.id
    assert client.get(
        f"/admin/orders/{pending_order_id}/items/{archived_item_id}/preview", params={"size": "preview"}
    ).status_code == 404
    assert client.get(f"/admin/photo-assets/{photo_id}/watermarked-preview").status_code == 404
    assert client.get(f"/admin/photo-assets/{photo_id}/preview").status_code == 404
    assert client.get(f"/admin/parent-galleries/{parent_id}/details").json()["settings"]["cover_preview_url"] is None
    assert client.get(f"/admin/parent-galleries/{parent_id}/available-photos").json()["photos"] == []
    private_folder = next(
        item for item in client.get(f"/admin/derived-galleries/{gallery_id}/folders").json()["folders"]
        if item["id"] == str(private_folder_id)
    )
    assert private_folder["released_at"] is not None
    assert private_folder["access_duration_days"] == 7
    assert private_folder["access_expires_at"] is not None
    archived_gallery_rows = client.get("/admin/derived-galleries?tab=frozen").json()["galleries"]
    archived_gallery_row = next(item for item in archived_gallery_rows if item["id"] == str(gallery_id))
    assert archived_gallery_row["selection_expires_at"] is None
    assert archived_gallery_row["cover_preview_url"] is None
    archived_gallery_detail = client.get(f"/admin/derived-galleries/{gallery_id}").json()
    assert archived_gallery_detail["selection_expires_at"] is None
    assert archived_gallery_detail["cover_preview_url"] is None
    private_photos = client.get(f"/admin/derived-galleries/{gallery_id}/photos").json()["photos"]
    archived_private_photo = next(item for item in private_photos if item["id"] == str(photo_id))
    assert archived_private_photo["media_state"] == "archived"
    assert archived_private_photo["preview_url"] is None
    archived_private_folder_photo = next(
        item for item in private_photos if item["id"] == str(private_photo_id)
    )
    assert archived_private_folder_photo["media_state"] == "archived"
    assert archived_private_folder_photo["preview_url"] is None
    selection = client.get(f"/admin/derived-galleries/{gallery_id}/selection").json()["photos"]
    archived_selection = next(item for item in selection if item["id"] == str(photo_id))
    assert archived_selection["media_state"] == "archived"
    assert archived_selection["preview_url"] is None
    exported_selection = client.get(f"/admin/derived-galleries/{gallery_id}/selection/export.html")
    assert exported_selection.status_code == 200
    assert "ARQUIVADA.jpg" in exported_selection.text
    assert "Prévia indisponível" in exported_selection.text
    assert '<img src="data:image/jpeg;base64,' not in exported_selection.text
    admin_history = client.get("/admin/purchases").json()["orders"]
    archived_order_item = next(
        item for entry in admin_history for item in entry["items"] if item["photo_id"] == str(photo_id)
    )
    assert archived_order_item["media_state"] == "archived"
    assert archived_order_item["preview_url"] is None
    assert archived_order_item["operational_media_available"] is False
    parent_client = next(
        item for item in client.get(f"/admin/parent-galleries/{parent_id}/clients").json()["clients"]
        if item["client_id"] == str(client_id)
    )
    finalized_item = parent_client["finalized_orders"][0]["items"][0]
    assert finalized_item["media_state"] == "archived"
    assert finalized_item["preview_url"] is None
    client.cookies.clear()
    authenticate_client(client, "+5511999999988")
    library_journey = next(
        item for item in client.get("/library").json()["journeys"]
        if item["id"] == str(parent_id)
    )
    assert library_journey["cover_preview_url"] is None
    archived_cart_item = library_journey["selection"]["items"][0]
    assert archived_cart_item["media_state"] == "archived"
    assert archived_cart_item["preview_url"] is None
    assert client.get(
        f"/library/purchases/items/{finalized_order_item_id}/preview"
    ).status_code == 404
    client_orders = client.get(f"/gallery/{gallery_id}/payment-communications").json()["orders"]
    archived_client_order_item = client_orders[0]["items"][0]
    assert archived_client_order_item["media_state"] == "archived"
    assert archived_client_order_item["preview_url"] is None
    pending_order = client.get(f"/gallery/{gallery_id}/orders/{pending_order_id}").json()
    assert pending_order["items"][0]["media_state"] == "archived"
    assert pending_order["items"][0]["preview_url"] is None

    client.cookies.clear()
    authenticate_admin(client)
    for cycle_state in ("archived", "archiving", "restoring", "reconciliation_required"):
        with SessionLocal() as db:
            cycle = db.scalar(select(MediaArchiveCycle).where(
                MediaArchiveCycle.tenant_id == FIXTURE_TENANT_ID,
                MediaArchiveCycle.folder_id == folder_id,
            ))
            assert cycle is not None
            cycle.state = cycle_state
            db.commit()

        folder_delete = client.delete(f"/admin/photo-folders/{folder_id}")
        assert folder_delete.status_code == 409
        assert folder_delete.json()["detail"] == "A pasta está em uma etapa de arquivo ou recuperação."
        photo_delete = client.delete(f"/admin/photo-folders/{folder_id}/photos/{photo_id}")
        assert photo_delete.status_code == 409
        assert photo_delete.json()["detail"] == "A pasta está em uma etapa de arquivo ou recuperação."
        upload = client.post(
            f"/admin/photo-folders/{folder_id}/photos",
            json={
                "filename": f"BLOQUEADA_{cycle_state}.jpg",
                "storage_key": f"cold/{folder_id}/{cycle_state}.jpg",
            },
        )
        assert upload.status_code == 409
        assert upload.json()["detail"] == "A pasta está em uma etapa de arquivo ou recuperação."
        publish = client.post(f"/admin/photo-folders/{folder_id}/publish", json={})
        assert publish.status_code == 409
        assert publish.json()["detail"] == "A pasta está em uma etapa de arquivo ou recuperação."
        with SessionLocal() as db:
            assert db.get(PhotoFolder, folder_id) is not None
            assert db.get(PhotoAsset, photo_id) is not None
            assert db.scalar(select(func.count()).select_from(PhotoAsset).where(
                PhotoAsset.tenant_id == FIXTURE_TENANT_ID,
                PhotoAsset.folder_id == folder_id,
            )) == 1
            cycle = db.scalar(select(MediaArchiveCycle).where(
                MediaArchiveCycle.tenant_id == FIXTURE_TENANT_ID,
                MediaArchiveCycle.folder_id == folder_id,
            ))
            assert cycle is not None and cycle.state == cycle_state
            assert db.scalar(select(func.count()).select_from(MediaArchiveObject).where(
                MediaArchiveObject.tenant_id == FIXTURE_TENANT_ID,
                MediaArchiveObject.cycle_id == cycle.id,
            )) == 1


def test_private_gallery_keeps_only_cover_thumbnail_while_another_folder_is_active(
    client: TestClient, tmp_path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    derivative_root = tmp_path / "derivatives"
    monkeypatch.setenv("MEDIA_DERIVATIVES_ROOT", str(derivative_root))
    authenticate_admin(client)
    client_id = UUID(client.post(
        "/admin/clients",
        json={"full_name": "Cliente da capa", "phone_e164": "+5511999999961"},
    ).json()["id"])
    parent_id = UUID(client.post(
        "/admin/parent-galleries", json={"name": "Evento com capa arquivada"},
    ).json()["id"])
    cover_folder_id, cover_photo_id = create_folder_photo(
        client, parent_id, folder_name="Pasta vencida", filename="capa.jpg",
        storage_key="evento/capa-arquivada.jpg", ready=True,
    )
    active_folder_id, _active_photo_id = create_folder_photo(
        client, parent_id, folder_name="Pasta ativa", filename="ativa.jpg",
        storage_key="evento/pasta-ativa.jpg", ready=True,
    )
    for folder_id in (cover_folder_id, active_folder_id):
        assert client.post(
            f"/admin/photo-folders/{folder_id}/release", json={"gallery_ids": []},
        ).status_code == 200

    gallery_id = create_empty_private_gallery(
        client, parent_id=parent_id, client_id=client_id, name="Galeria privada",
    )
    attach_legacy_admin_reference(gallery_id, cover_photo_id)
    admin_preview = derivative_root / f"{cover_photo_id}/admin_preview.jpg"
    admin_preview.parent.mkdir(parents=True, exist_ok=True)
    admin_preview.write_bytes(b"miniatura-da-capa")
    with SessionLocal() as db:
        parent = db.get(ParentGallery, parent_id)
        parent.cover_photo_id = cover_photo_id
        db.get(PhotoFolder, cover_folder_id).access_expires_at = now() - timedelta(minutes=1)
        db.add(MediaDerivative(
            tenant_id=FIXTURE_TENANT_ID,
            photo_asset_id=cover_photo_id,
            variant="admin_preview",
            relative_path=f"{cover_photo_id}/admin_preview.jpg",
            status="ready",
            width=320,
            height=240,
        ))
        db.add(MediaArchiveCycle(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent_id,
            folder_id=cover_folder_id,
            cycle_number=1,
            state="archived",
        ))
        db.commit()

    client.cookies.clear()
    authenticate_client(client, "+5511999999961")
    review = client.get(f"/gallery/{gallery_id}/review")
    assert review.status_code == 200
    assert review.json()["gallery"]["cover_preview_url"] == f"/gallery/{gallery_id}/cover-preview"
    assert cover_photo_id not in {UUID(photo["id"]) for photo in review.json()["photos"]}
    cover = client.get(f"/gallery/{gallery_id}/cover-preview")
    assert cover.status_code == 200
    assert cover.content == b"miniatura-da-capa"
    assert client.get(
        f"/gallery/{gallery_id}/photos/{cover_photo_id}/preview",
    ).status_code in {403, 404}


def test_photo_deletion_rejects_other_folder_and_preserves_confirmed_purchase(client: TestClient) -> None:
    authenticate_admin(client)
    client_id = UUID(
        client.post("/admin/clients", json={"full_name": "Ana", "phone_e164": "+5511999999911"}).json()["id"]
    )
    parent_id = UUID(client.post("/admin/parent-galleries", json={"name": "Evento"}).json()["id"])
    first_folder, first_photo = create_folder_photo(client, parent_id, storage_key="evento/primeira.jpg", ready=True)
    second_folder, second_photo = create_folder_photo(
        client, parent_id, folder_name="Segunda", storage_key="evento/segunda.jpg"
    )
    assert client.post(
        f"/admin/photo-folders/{first_folder}/release", json={"gallery_ids": []}
    ).status_code == 200
    gallery_id = create_empty_private_gallery(
        client, parent_id=parent_id, client_id=client_id, name="Ana"
    )
    attach_legacy_admin_reference(gallery_id, first_photo)
    with SessionLocal() as db:
        order = SaleOrder(tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=gallery_id,
            client_id=client_id,
            payment_status="confirmed",
            total_cents=1000,
            confirmed_at=now(),
        )
        db.add(order)
        db.flush()
        db.add(
            SaleOrderItem(tenant_id=FIXTURE_TENANT_ID,
                sale_order_id=order.id,
                photo_asset_id=first_photo,
                filename_snapshot="primeira.jpg",
                unit_price_cents=1000,
            )
        )
        db.commit()

    assert client.delete(f"/admin/photo-folders/{second_folder}/photos/{first_photo}").status_code == 404
    blocked = client.delete(f"/admin/photo-folders/{first_folder}/photos/{first_photo}")
    assert blocked.status_code == 204
    assert client.delete(f"/admin/photo-folders/{first_folder}").status_code == 204
    with SessionLocal() as db:
        assert db.get(PhotoFolder, first_folder) is None
        assert db.get(PhotoAsset, first_photo) is None
        assert db.scalar(select(SaleOrder)).payment_status == "confirmed"
        assert db.scalar(select(SaleOrderItem)).filename_snapshot == "primeira.jpg"
    assert client.delete(f"/admin/photo-folders/{second_folder}/photos/{second_photo}").status_code == 204


def test_photo_bulk_deletion_preserves_confirmed_history(client: TestClient) -> None:
    authenticate_admin(client)
    parent_id = UUID(client.post("/admin/parent-galleries", json={"name": "Evento em lote"}).json()["id"])
    folder_id, first_photo = create_folder_photo(client, parent_id, storage_key="evento/lote-1.jpg", ready=True)
    second_photo = UUID(register_legacy_photo(client, f"/admin/photo-folders/{folder_id}/photos", json={"filename": "lote-2.jpg", "storage_key": "evento/lote-2.jpg"}).json()["id"])
    mark_photo_ready(second_photo)
    assert client.post(
        f"/admin/photo-folders/{folder_id}/release", json={"gallery_ids": []}
    ).status_code == 200
    client_id = UUID(client.post("/admin/clients", json={"full_name": "Cliente Lote", "phone_e164": "+5511999999988"}).json()["id"])
    gallery_id = create_empty_private_gallery(
        client, parent_id=parent_id, client_id=client_id, name="Lote"
    )
    attach_legacy_admin_reference(gallery_id, second_photo)
    with SessionLocal() as db:
        order = SaleOrder(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=gallery_id, client_id=client_id, payment_status="confirmed", total_cents=1000, confirmed_at=now())
        db.add(order)
        db.flush()
        db.add(SaleOrderItem(tenant_id=FIXTURE_TENANT_ID, sale_order_id=order.id, photo_asset_id=second_photo, filename_snapshot="lote-2.jpg", unit_price_cents=1000))
        db.commit()
    response = client.request("DELETE", f"/admin/photo-folders/{folder_id}/photos", json={"photo_ids": [str(first_photo), str(second_photo)]})
    assert response.status_code == 200
    assert response.json()["deleted_ids"] == [str(first_photo), str(second_photo)]
    assert response.json()["blocked_ids"] == []
    with SessionLocal() as db:
        assert db.scalar(select(SaleOrder)).payment_status == "confirmed"
        assert db.scalar(select(SaleOrderItem)).filename_snapshot == "lote-2.jpg"


def test_client_binding_is_alphabetical_and_idempotent_for_same_event(client: TestClient) -> None:
    authenticate_admin(client)
    ana_id = UUID(client.post("/admin/clients", json={"full_name": "Ana", "phone_e164": "+5511999999901"}).json()["id"])
    client.post("/admin/clients", json={"full_name": "Zuleica", "phone_e164": "+5511999999902"})
    assert [item["name"] for item in client.get("/admin/clients").json()["clients"]] == ["Ana", "Zuleica"]
    parent_id = UUID(client.post("/admin/parent-galleries", json={"name": "Formatura"}).json()["id"])
    first = client.put(f"/admin/parent-galleries/{parent_id}/clients/{ana_id}")
    second = client.put(f"/admin/parent-galleries/{parent_id}/clients/{ana_id}")
    assert first.status_code == second.status_code == 200
    assert first.json()["registration_id"] == second.json()["registration_id"]
    summary = client.get(f"/admin/parent-galleries/{parent_id}/summary").json()
    assert summary["counts"] == {"folders": 0, "photos": 0, "clients": 1}
    registration_id = UUID(first.json()["registration_id"])
    with SessionLocal() as db:
        registration = db.get(ParentGalleryRegistration, registration_id)
    assert summary["clients"] == [
        {
            "client_id": str(ana_id),
            "name": "Ana",
            "phone": "+5511999999901",
            "phone_verified": False,
            "registration_status": "active",
            "membership_status": None,
            "access_status": "active",
            "derived_gallery_id": None,
            "available_count": 0,
            "selected_count": 0,
            "purchased_count": 0,
            "gallery_status": "pending_registration",
            "commercial_status": "no_order",
            "reopening_status": None,
            "financial_orders": [],
            "selection_expires_at": None,
            "last_access_at": registration.created_at.isoformat(),
        }
    ]


def test_parent_gallery_clients_aggregates_commercial_precedence_in_constant_queries(
    client: TestClient,
) -> None:
    authenticate_admin(client)
    parent_id = UUID(
        client.post("/admin/parent-galleries", json={"name": "Estados comerciais"}).json()["id"]
    )
    labels = [
        "Revisão",
        "Aguardando",
        "Pago",
        "Prazo legado",
        "Cancelado",
        "Sem pedido",
        "Pago sem galeria",
    ]
    client_ids = {
        label: UUID(
            client.post(
                "/admin/clients",
                json={
                    "full_name": label,
                    "phone_e164": f"+5511988000{index:04d}",
                },
            ).json()["id"]
        )
        for index, label in enumerate(labels)
    }
    for client_id in client_ids.values():
        assert client.put(
            f"/admin/parent-galleries/{parent_id}/clients/{client_id}"
        ).status_code == 200

    with SessionLocal() as db:
        for phone in db.scalars(
            select(ClientPhone).where(ClientPhone.client_id.in_(client_ids.values()))
        ):
            phone.verified_at = now()
        galleries = {
            label: DerivedGallery(
                tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent_id,
                client_id=client_ids[label],
                name=f"Privada {label}",
                selection_expires_at=(
                    now() - timedelta(days=1) if label == "Prazo legado" else None
                ),
            )
            for label in labels
            if label != "Sem pedido"
        }
        db.add_all(galleries.values())
        db.flush()
        db.add(
            DerivedGalleryMembership(tenant_id=FIXTURE_TENANT_ID,
                derived_gallery_id=galleries["Cancelado"].id,
                parent_gallery_id=parent_id,
                client_id=client_ids["Cancelado"],
                status="blocked",
                blocked_at=now(),
            )
        )

        def order(label: str, payment_status: str) -> SaleOrder:
            return SaleOrder(tenant_id=FIXTURE_TENANT_ID,
                derived_gallery_id=galleries[label].id,
                client_id=client_ids[label],
                payment_status=payment_status,
                total_cents=1000,
            )

        review_order = order("Revisão", "pending")
        db.add_all(
            [
                review_order,
                order("Revisão", "confirmed"),
                order("Aguardando", "pending"),
                order("Pago", "confirmed"),
                order("Cancelado", "cancelled"),
                order("Pago sem galeria", "confirmed"),
            ]
        )
        db.flush()
        db.add(
            PaymentCommunication(tenant_id=FIXTURE_TENANT_ID,
                sale_order_id=review_order.id,
                client_id=client_ids["Revisão"],
                idempotency_key="commercial-precedence-review",
                status="pending_review",
            )
        )
        db.commit()
        db.delete(galleries["Pago sem galeria"])
        db.commit()
        expired_gallery_id = galleries["Prazo legado"].id

    statement_count = 0
    context_statement_count = 0

    def count_statement(_conn, _cursor, statement, *_args) -> None:
        nonlocal statement_count, context_statement_count
        if statement.startswith(("SELECT tenant.", "SELECT tenant_admin.")):
            context_statement_count += 1
        else:
            statement_count += 1

    event.listen(engine, "before_cursor_execute", count_statement)
    try:
        response = client.get(f"/admin/parent-galleries/{parent_id}/clients")
    finally:
        event.remove(engine, "before_cursor_execute", count_statement)

    assert response.status_code == 200
    clients_by_name = {item["name"]: item for item in response.json()["clients"]}
    assert clients_by_name["Revisão"]["commercial_status"] == "pending_review"
    assert clients_by_name["Aguardando"]["commercial_status"] == "awaiting_payment"
    assert clients_by_name["Pago"]["commercial_status"] == "paid"
    assert clients_by_name["Prazo legado"]["commercial_status"] == "no_order"
    assert clients_by_name["Prazo legado"]["gallery_status"] == "no_selection"
    assert clients_by_name["Prazo legado"]["selection_expires_at"] is None
    assert clients_by_name["Cancelado"]["commercial_status"] == "cancelled"
    assert clients_by_name["Cancelado"]["membership_status"] == "blocked"
    assert clients_by_name["Cancelado"]["gallery_status"] == "blocked"
    assert clients_by_name["Sem pedido"]["commercial_status"] == "no_order"
    assert clients_by_name["Pago sem galeria"]["commercial_status"] == "paid"
    assert clients_by_name["Pago sem galeria"]["derived_gallery_id"] is None
    expired_selection = client.get(
        f"/admin/derived-galleries/{expired_gallery_id}/selection"
    )
    assert expired_selection.status_code == 200
    assert expired_selection.json()["gallery"]["selection_expires_at"] is None
    # Os agregados canônicos e de atividade usam consultas em lote, sem depender da quantidade de clientes.
    assert statement_count <= 23  # Inclui projeção de atividade e revalidações constantes do proprietário.
    assert context_statement_count <= 12


def test_parent_gallery_clients_order_by_latest_preview_with_registration_fallback(
    client: TestClient,
) -> None:
    authenticate_admin(client)
    parent_id = UUID(
        client.post("/admin/parent-galleries", json={"name": "Ordem de acesso"}).json()["id"]
    )
    client_ids = {
        name: UUID(
            client.post(
                "/admin/clients",
                json={"full_name": name, "phone_e164": f"+5511977000{index:04d}"},
            ).json()["id"]
        )
        for index, name in enumerate(("Cliente antiga", "Cliente recente", "Sem prévia"))
    }
    for client_id in client_ids.values():
        assert client.put(
            f"/admin/parent-galleries/{parent_id}/clients/{client_id}"
        ).status_code == 200
    _, photo_id = create_folder_photo(client, parent_id, storage_key="ordem/preview.jpg")

    with SessionLocal() as db:
        for index, client_id in enumerate(client_ids.values()):
            registration = db.scalar(select(ParentGalleryRegistration).where(
                ParentGalleryRegistration.parent_gallery_id == parent_id,
                ParentGalleryRegistration.client_id == client_id,
            ))
            assert registration
            registration.created_at = datetime(2026, 9, 1 + index, tzinfo=UTC)
        db.add_all(
            [
                PhotoView(
                    tenant_id=FIXTURE_TENANT_ID,
                    parent_gallery_id=parent_id,
                    client_id=client_ids["Cliente antiga"],
                    photo_asset_id=photo_id,
                    first_viewed_at=datetime(2026, 10, 1, tzinfo=UTC),
                    last_viewed_at=datetime(2026, 10, 1, tzinfo=UTC),
                ),
                PhotoView(
                    tenant_id=FIXTURE_TENANT_ID,
                    parent_gallery_id=parent_id,
                    client_id=client_ids["Cliente recente"],
                    photo_asset_id=photo_id,
                    first_viewed_at=datetime(2026, 10, 2, tzinfo=UTC),
                    last_viewed_at=datetime(2026, 10, 2, tzinfo=UTC),
                ),
            ]
        )
        db.commit()

    response = client.get(f"/admin/parent-galleries/{parent_id}/clients")

    assert response.status_code == 200
    rows = response.json()["clients"]
    assert [row["name"] for row in rows] == [
        "Cliente recente",
        "Cliente antiga",
        "Sem prévia",
    ]
    assert rows[0]["last_access_at"] == "2026-10-02T00:00:00"
    assert rows[2]["last_access_at"] == "2026-09-03T00:00:00"


def test_admin_queues_empty_parent_gallery_deletion(client: TestClient) -> None:
    authenticate_admin(client)
    empty_id = UUID(client.post("/admin/parent-galleries", json={"name": "Rascunho"}).json()["id"])
    response = client.delete(
        f"/admin/parent-galleries/{empty_id}",
        headers={"Idempotency-Key": "delete-empty-parent"},
    )
    assert response.status_code == 202
    assert response.json()["status"] == "queued"


def test_complete_administrative_gallery_flow_is_contextual_and_idempotent(client: TestClient) -> None:
    """Exercita o ciclo administrativo antes de venda, WhatsApp ou biometria."""
    authenticate_admin(client)
    parent_id = UUID(client.post("/admin/parent-galleries", json={"name": "Evento completo"}).json()["id"])
    _, cover_photo = create_folder_photo(
        client, parent_id, folder_name="Lote inicial", filename="CAPA.jpg", storage_key="evento/capa.jpg"
    )
    second_folder, removable_photo = create_folder_photo(
        client, parent_id, folder_name="Lote complementar", filename="REMOVER.jpg", storage_key="evento/remover.jpg"
    )
    # A capa só pode ser escolhida com dimensões horizontais verificadas.
    with SessionLocal() as db:
        db.add(MediaJob(tenant_id=FIXTURE_TENANT_ID, photo_asset_id=cover_photo, status="completed"))
        db.add(MediaDerivative(tenant_id=FIXTURE_TENANT_ID, photo_asset_id=cover_photo, variant="client_preview", relative_path=f"{cover_photo}/preview.jpg", status="ready", width=1200, height=800))
        db.add(MediaDerivative(tenant_id=FIXTURE_TENANT_ID, photo_asset_id=cover_photo, variant="admin_preview", relative_path=f"{cover_photo}/admin_preview.jpg", status="ready", width=1200, height=800))
        db.commit()
    assert client.put(f"/admin/parent-galleries/{parent_id}/cover", json={"photo_id": str(cover_photo)}).status_code == 200
    first_folder = client.get(f"/admin/parent-galleries/{parent_id}/folders").json()["folders"][0]["id"]
    assert client.post(
        f"/admin/photo-folders/{first_folder}/release", json={"gallery_ids": []}
    ).status_code == 200

    created = client.post("/admin/clients", json={"full_name": "Cliente Fluxo", "phone_e164": "+5511999994321"})
    assert created.status_code == 201
    client_id = UUID(created.json()["id"])
    assert client.get("/admin/clients?query=99994321").json()["clients"][0]["id"] == str(client_id)
    first_link = create_empty_private_gallery(
        client, parent_id=parent_id, client_id=client_id, name="Galeria da cliente",
    )
    second_link = create_empty_private_gallery(
        client, parent_id=parent_id, client_id=client_id, name="Galeria da cliente",
    )
    assert first_link == second_link

    summary = client.get(f"/admin/parent-galleries/{parent_id}/summary")
    assert summary.status_code == 200
    assert summary.json()["counts"] == {"folders": 2, "photos": 2, "clients": 1}
    assert summary.json()["cover_preview_url"] == f"/admin/photo-assets/{cover_photo}/preview"
    assert summary.json()["clients"][0]["name"] == "Cliente Fluxo"
    assert client.delete(f"/admin/photo-folders/{second_folder}/photos/{removable_photo}").status_code == 204
    assert client.get(f"/admin/parent-galleries/{parent_id}/summary").json()["counts"]["photos"] == 1
    assert client.get(f"/admin/parent-galleries/{parent_id}/folders").json()["folders"][0]["name"] == "Lote inicial"

    occupied_id = UUID(client.post("/admin/parent-galleries", json={"name": "Com pasta"}).json()["id"])
    create_folder_photo(client, occupied_id, storage_key="ocupada/foto.jpg")
    queued = client.delete(
        f"/admin/parent-galleries/{occupied_id}",
        headers={"Idempotency-Key": "delete-occupied-parent"},
    )
    assert queued.status_code == 202
    assert queued.json()["inventory"]["remove"]["photos"] == 1


def test_pending_checkout_keeps_cart_editable_until_payment_is_reported(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
):
    from app import checkout as checkout_module

    locked_clients = []
    original_lock_folders = checkout_module.lock_selected_content_folders

    def track_folder_locks(db, *, tenant_id, client_id):
        locked_clients.append((tenant_id, client_id))
        return original_lock_folders(
            db, tenant_id=tenant_id, client_id=client_id,
        )

    monkeypatch.setattr(
        checkout_module, "lock_selected_content_folders", track_folder_locks,
    )
    set_test_global_pix(instructions="Confirme com o fotógrafo.")
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente PIX", phone_e164="+5511555554321")
        db.add(owner)
        db.commit()
    gallery_id, photo_id = create_gallery_for_client(client, owner)
    authenticate_client(client, owner.phone_e164)
    assert client.post(f"/gallery/{gallery_id}/photos/{photo_id}/selection").status_code == 201
    with SessionLocal() as db:
        gallery = db.get(DerivedGallery, gallery_id)
        db.add_all([
            PriceRule(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=gallery.parent_gallery_id, minimum_quantity=1, maximum_quantity=None, unit_price_cents=700),
        ])
        db.commit()
        order = create_pending_checkout(db, gallery=gallery, client=owner, checkout_key="checkout-test-0001")
        db.commit()
        repeated = create_pending_checkout(db, gallery=gallery, client=owner, checkout_key="checkout-test-0001")
        assert repeated.id == order.id
        assert order.total_cents == 700
        assert order.price_rule_snapshot["unit_price_cents"] == 700
        assert order.pix_copy_paste_snapshot == VALID_PIX_A
        assert order.pix_instructions_snapshot == "Confirme com o fotógrafo."
        assert order.frozen_at is None
        assert db.scalar(select(PhotoSelection).where(PhotoSelection.derived_gallery_id == gallery_id))
        assert db.scalar(select(SaleOrderItem).where(SaleOrderItem.sale_order_id == order.id)).unit_price_cents == 700
        assert locked_clients == [
            (FIXTURE_TENANT_ID, owner.id),
            (FIXTURE_TENANT_ID, owner.id),
        ]


def test_checkout_reuses_and_resynchronizes_the_open_draft(client: TestClient):
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Rascunho", phone_e164="+5511555554320")
        db.add(owner)
        db.commit()
    gallery_id, first_photo_id = create_gallery_for_client(client, owner)
    with SessionLocal() as db:
        gallery = db.get(DerivedGallery, gallery_id)
        first_photo = db.get(PhotoAsset, first_photo_id)
        second_photo = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=gallery.parent_gallery_id,
            folder_id=first_photo.folder_id,
            filename="IMG_0002.jpg",
            storage_key="events/one/img-0002.jpg",
        )
        db.add(second_photo)
        db.flush()
        ensure_private_photo_reference(
            db, gallery_id=gallery.id, photo_id=second_photo.id, origin="admin"
        , tenant_id=FIXTURE_TENANT_ID)
        db.add_all(
            [
                PriceRule(tenant_id=FIXTURE_TENANT_ID,
                    parent_gallery_id=gallery.parent_gallery_id,
                    minimum_quantity=1,
                    maximum_quantity=None,
                    unit_price_cents=700,
                ),
                PhotoSelection(tenant_id=FIXTURE_TENANT_ID,
                    derived_gallery_id=gallery.id,
                    client_id=owner.id,
                    photo_asset_id=first_photo_id,
                ),
            ]
        )
        db.commit()
        first = create_pending_checkout(
            db, gallery=gallery, client=owner, checkout_key="draft-first-key"
        )
        db.commit()
        assert client_carts_by_gallery_payload(
            db, galleries=[gallery], client_id=owner.id
        )[gallery.id]["draft_order_id"] == str(first.id)
        db.add(
            PhotoSelection(tenant_id=FIXTURE_TENANT_ID,
                derived_gallery_id=gallery.id,
                client_id=owner.id,
                photo_asset_id=second_photo.id,
            )
        )
        db.commit()
        assert client_carts_by_gallery_payload(
            db, galleries=[gallery], client_id=owner.id
        )[gallery.id]["draft_order_id"] is None
        refreshed = create_pending_checkout(
            db, gallery=gallery, client=owner, checkout_key="draft-second-key"
        )
        db.commit()
        assert refreshed.id == first.id
        assert refreshed.total_cents == 1400
        assert len(
            list(
                db.scalars(
                    select(SaleOrderItem).where(
                        SaleOrderItem.sale_order_id == refreshed.id
                    )
                )
            )
        ) == 2
        second_selection = db.scalar(
            select(PhotoSelection).where(
                PhotoSelection.derived_gallery_id == gallery.id,
                PhotoSelection.client_id == owner.id,
                PhotoSelection.photo_asset_id == second_photo.id,
            )
        )
        db.delete(second_selection)
        db.commit()
        assert client_carts_by_gallery_payload(
            db, galleries=[gallery], client_id=owner.id
        )[gallery.id]["draft_order_id"] is None
        reduced = create_pending_checkout(
            db, gallery=gallery, client=owner, checkout_key="draft-third-key"
        )
        db.commit()
        assert reduced.id == first.id
        assert client_carts_by_gallery_payload(
            db, galleries=[gallery], client_id=owner.id
        )[gallery.id]["draft_order_id"] == str(first.id)
        assert reduced.total_cents == 700
        assert len(
            list(
                db.scalars(
                    select(SaleOrderItem).where(
                        SaleOrderItem.sale_order_id == reduced.id
                    )
                )
            )
        ) == 1
        assert len(
            list(
                db.scalars(
                    select(PhotoSelection).where(
                        PhotoSelection.derived_gallery_id == gallery.id,
                        PhotoSelection.client_id == owner.id,
                    )
                )
            )
        ) == 1


def test_checkout_key_is_unique_for_the_same_client_and_gallery(client: TestClient):
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Concorrência", phone_e164="+5511555554322")
        db.add(owner)
        db.commit()
    gallery_id, _ = create_gallery_for_client(client, owner)
    with SessionLocal() as db:
        db.add(SaleOrder(tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=gallery_id,
            client_id=owner.id,
            payment_status="pending",
            total_cents=100,
            checkout_key="same-checkout-key-0001",
        ))
        db.commit()
        db.add(SaleOrder(tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=gallery_id,
            client_id=owner.id,
            payment_status="pending",
            total_cents=100,
            checkout_key="same-checkout-key-0001",
        ))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_client_cart_and_checkout_are_private(client: TestClient):
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Carrinho", phone_e164="+5511555554333")
        db.add(owner)
        db.commit()
    gallery_id, photo_id = create_gallery_for_client(client, owner)
    with SessionLocal() as db:
        gallery = db.get(DerivedGallery, gallery_id)
        parent_id = gallery.parent_gallery_id
        first_photo = db.get(PhotoAsset, photo_id)
        second_photo = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent_id,
            folder_id=first_photo.folder_id,
            filename="IMG_0002.jpg",
            storage_key="events/cart/img-0002.jpg",
        )
        db.add(second_photo)
        db.flush()
        ensure_private_photo_reference(
            db, gallery_id=gallery_id, photo_id=second_photo.id, origin="admin"
        , tenant_id=FIXTURE_TENANT_ID)
        db.add(PriceRule(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent_id, minimum_quantity=1, maximum_quantity=None, unit_price_cents=500))
        db.commit()
        second_photo_id = second_photo.id
    authenticate_client(client, owner.phone_e164)
    assert client.post(f"/gallery/{gallery_id}/photos/{photo_id}/selection").status_code == 201
    cart = client.get(f"/gallery/{gallery_id}/cart")
    assert cart.status_code == 200
    assert cart.json()["total_cents"] == 500
    checkout = client.post(f"/gallery/{gallery_id}/checkout", json={"idempotency_key": "client-checkout-0001"})
    assert checkout.status_code == 201
    assert checkout.json()["payment_status"] == "pending"
    assert client.post(f"/gallery/{gallery_id}/checkout", json={"idempotency_key": "client-checkout-0001"}).json()["id"] == checkout.json()["id"]
    assert client.post(
        f"/gallery/{gallery_id}/photos/{second_photo_id}/selection"
    ).status_code == 201
    updated = client.get(
        f"/gallery/{gallery_id}/orders/{checkout.json()['id']}"
    ).json()
    assert updated["total_cents"] == 1000
    assert {item["photo_id"] for item in updated["items"]} == {
        str(photo_id),
        str(second_photo_id),
    }
    assert client.delete(
        f"/gallery/{gallery_id}/photos/{second_photo_id}/selection"
    ).status_code == 204
    reduced = client.get(
        f"/gallery/{gallery_id}/orders/{checkout.json()['id']}"
    ).json()
    assert reduced["total_cents"] == 500
    assert [item["photo_id"] for item in reduced["items"]] == [str(photo_id)]


def test_pending_order_is_private_and_preserves_pix_snapshot(client: TestClient):
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Pedido", phone_e164="+5511555554344")
        other = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Outra Cliente", phone_e164="+5511555554355")
        db.add_all([owner, other])
        db.commit()
    gallery_id, photo_id = create_gallery_for_client(client, owner)
    with SessionLocal() as db:
        parent_id = db.get(DerivedGallery, gallery_id).parent_gallery_id
        db.add_all([
            PriceRule(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent_id, minimum_quantity=1, maximum_quantity=None, unit_price_cents=1_200),
        ])
        db.commit()
    authenticate_client(client, owner.phone_e164)
    assert client.post(f"/gallery/{gallery_id}/photos/{photo_id}/selection").status_code == 201
    order = client.post(f"/gallery/{gallery_id}/checkout", json={"idempotency_key": "client-order-0001"}).json()
    private_order = client.get(f"/gallery/{gallery_id}/orders/{order['id']}")
    assert private_order.status_code == 200
    assert private_order.json()["pix"]["copy_paste"] == VALID_PIX_A
    assert private_order.json()["pix"]["confirmation"] == "A confirmação do pagamento é manual pelo fotógrafo."
    authenticate_client(client, other.phone_e164)
    denied = client.get(f"/gallery/{gallery_id}/orders/{order['id']}")
    assert denied.status_code == 403
    assert VALID_PIX_A not in denied.text


def test_client_reports_own_pending_payment_idempotently(client: TestClient, monkeypatch):
    monkeypatch.setenv("WHATSAPP_PHOTOGRAPHER_PHONE_E164", "+5511555554000")
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Comunica", phone_e164="+5511555554388")
        db.add(owner)
        db.commit()
    gallery_id, photo_id = create_gallery_for_client(client, owner)
    with SessionLocal() as db:
        parent_id = db.get(DerivedGallery, gallery_id).parent_gallery_id
        db.add_all([PriceRule(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent_id, minimum_quantity=1, maximum_quantity=None, unit_price_cents=500), PhotoSelection(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=gallery_id, photo_asset_id=photo_id, client_id=owner.id)])
        db.commit()
    authenticate_client(client, owner.phone_e164)
    library_before_checkout = client.get("/library").json()
    assert library_before_checkout["journeys"][0]["selection"]["quantity"] == 1
    assert client.get("/library/purchases").json() == {"orders": [], "payment_groups": [], "removed_movements": []}
    order = client.post(f"/gallery/{gallery_id}/checkout", json={"idempotency_key": 'unit-test-idempotency-key-unique-001'}).json()
    library_before_communication = client.get("/library").json()
    assert library_before_communication["journeys"][0]["selection"]["quantity"] == 1
    assert client.get("/library/purchases").json() == {"orders": [], "payment_groups": [], "removed_movements": []}
    first = client.post(f"/gallery/{gallery_id}/orders/{order['id']}/payment-communications", json={"idempotency_key": "payment-report-key-0001"})
    second = client.post(f"/gallery/{gallery_id}/orders/{order['id']}/payment-communications", json={"idempotency_key": "payment-report-key-0001"})
    third = client.post(f"/gallery/{gallery_id}/orders/{order['id']}/payment-communications", json={"idempotency_key": "payment-report-key-0002"})
    assert first.status_code == second.status_code == third.status_code == 201
    assert first.json()["id"] == second.json()["id"] == third.json()["id"]
    assert first.json()["notification_status"] == "queued"
    library_after_communication = client.get("/library").json()
    assert library_after_communication["journeys"][0]["selection"]["quantity"] == 0
    purchase_history = client.get("/library/purchases").json()["orders"]
    assert len(purchase_history) == 1
    assert purchase_history[0]["id"] == order["id"]
    assert purchase_history[0]["commercial_state"] == "payment_reported"
    assert purchase_history[0]["communicated_at"] is not None
    with SessionLocal() as db:
        persisted_order = db.get(SaleOrder, UUID(order["id"]))
        assert persisted_order.payment_status == "pending"
        assert persisted_order.frozen_at is not None
        assert not db.scalar(
            select(PhotoSelection).where(
                PhotoSelection.derived_gallery_id == gallery_id,
                PhotoSelection.client_id == owner.id,
            )
        )
        outboxes = list(db.scalars(select(PaymentNotificationOutbox)))
        assert len(outboxes) == 1
        assert outboxes[0].template_kind == "photographer_reported"
        assert outboxes[0].recipient_phone == "+5511555554000"
        first_item_ids = set(
            db.scalars(
                select(SaleOrderItem.photo_asset_id_snapshot).where(
                    SaleOrderItem.sale_order_id == persisted_order.id
                )
            )
        )
        first_photo = db.get(PhotoAsset, photo_id)
        complementary_photo = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=persisted_order.parent_gallery_id_snapshot,
            folder_id=first_photo.folder_id,
            filename="IMG_COMPLEMENTAR.jpg",
            storage_key="events/one/img-complementar.jpg",
        )
        db.add(complementary_photo)
        db.flush()
        db.add(DerivedGalleryPhoto(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=gallery_id, photo_asset_id=complementary_photo.id))
        db.commit()
        complementary_photo_id = complementary_photo.id
        parent_id = persisted_order.parent_gallery_id_snapshot
    private_status = client.get(f"/gallery/{gallery_id}/payment-communications")
    assert private_status.status_code == 200
    status_order = private_status.json()["orders"][0]
    assert status_order["communication"]["status"] == "pending_review"
    assert status_order["commercial_state"] == "payment_reported"
    assert status_order["frozen_at"] is not None
    assert status_order["items"] == [
        {
            "item_id": status_order["items"][0]["item_id"],
            "photo_id": str(photo_id),
            "name": "IMG_0001.jpg",
            "unit_price_cents": 500,
            "media_state": "available",
            "preview_url": f"/gallery/{gallery_id}/photos/{photo_id}/preview",
        }
    ]
    assert "+5511555554000" not in private_status.text
    review = client.get(f"/gallery/{gallery_id}/review").json()
    assert next(photo for photo in review["photos"] if photo["id"] == str(photo_id))[
        "commercial_state"
    ] == "payment_reported"
    assert client.post(f"/gallery/{gallery_id}/photos/{photo_id}/selection").status_code == 409
    selected = client.post(
        f"/gallery/{gallery_id}/photos/{complementary_photo_id}/selection"
    )
    assert selected.status_code == 201
    assert client.get(f"/gallery/{gallery_id}/cart").json()["quantity"] == 1
    complementary_order = client.post(
        f"/gallery/{gallery_id}/checkout",
        json={"idempotency_key": "cart" * 3},
    )
    assert complementary_order.status_code == 201
    assert complementary_order.json()["id"] != order["id"]
    with SessionLocal() as db:
        assert set(
            db.scalars(
                select(SaleOrderItem.photo_asset_id_snapshot).where(
                    SaleOrderItem.sale_order_id == UUID(order["id"])
                )
            )
        ) == first_item_ids


def test_frozen_legacy_pending_order_remains_resumable_without_cart(
    client: TestClient, monkeypatch
):
    monkeypatch.setenv("WHATSAPP_PHOTOGRAPHER_PHONE_E164", "+5511555554000")
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Legada", phone_e164="+5511555554387")
        db.add(owner)
        db.commit()
    gallery_id, photo_id = create_gallery_for_client(client, owner)
    with SessionLocal() as db:
        order = SaleOrder(tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=gallery_id,
            client_id=owner.id,
            payment_status="pending",
            total_cents=500,
            checkout_key="legacy-checkout-key",
            frozen_at=now(),
        )
        db.add(order)
        db.flush()
        db.add(
            SaleOrderItem(tenant_id=FIXTURE_TENANT_ID,
                sale_order_id=order.id,
                photo_asset_id=photo_id,
                unit_price_cents=500,
                filename_snapshot="IMG_LEGADA.jpg",
            )
        )
        db.commit()
        order_id = order.id
    authenticate_client(client, owner.phone_e164)

    detail = client.get(f"/gallery/{gallery_id}/orders/{order_id}")
    assert detail.status_code == 200
    assert detail.json()["items"][0]["name"] == "IMG_LEGADA.jpg"
    reported = client.post(
        f"/gallery/{gallery_id}/orders/{order_id}/payment-communications",
        json={"idempotency_key": "legacy-report-key"},
    )
    assert reported.status_code == 201
    with SessionLocal() as db:
        persisted = db.get(SaleOrder, order_id)
        assert persisted.frozen_at is not None
        assert persisted.total_cents == 500
        assert not db.scalar(
            select(PhotoSelection).where(
                PhotoSelection.derived_gallery_id == gallery_id,
                PhotoSelection.client_id == owner.id,
            )
        )


def test_admin_confirms_payment_communication_once(client: TestClient):
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Decide", phone_e164="+5511555554399")
        db.add(owner)
        db.commit()
    gallery_id, _ = create_gallery_for_client(client, owner)
    with SessionLocal() as db:
        order = SaleOrder(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=gallery_id, client_id=owner.id, payment_status="pending", total_cents=500, client_phone_snapshot="+5511555554001")
        db.add(order)
        db.flush()
        communication = PaymentCommunication(tenant_id=FIXTURE_TENANT_ID, sale_order_id=order.id, client_id=owner.id, idempotency_key="decision-key-0001")
        db.add(communication)
        db.commit()
        communication_id = communication.id
        order_id = order.id
    authenticate_admin(client)
    first = client.post(f"/admin/payment-communications/{communication_id}/decision", json={"decision": "confirmed"})
    second = client.post(f"/admin/payment-communications/{communication_id}/decision", json={"decision": "refused"})
    assert first.json()["status"] == second.json()["status"] == "confirmed"
    with SessionLocal() as db:
        assert db.get(SaleOrder, order_id).payment_status == "confirmed"
        assert db.scalar(select(AuditEvent).where(AuditEvent.event == "payment.communication_confirmed"))
        outboxes = list(db.scalars(select(PaymentNotificationOutbox)))
        assert len(outboxes) == 1
        assert outboxes[0].template_kind == "confirmed"
        assert outboxes[0].recipient_phone == owner.phone_e164


def test_admin_lists_and_refuses_payment_communication_without_confirming_order(client: TestClient, monkeypatch):
    from app.auth import NotificationDelivery
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Recusa", phone_e164="+5511555554400")
        db.add(owner)
        db.commit()
    gallery_id, _ = create_gallery_for_client(client, owner)
    with SessionLocal() as db:
        order = SaleOrder(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=gallery_id, client_id=owner.id, payment_status="pending", total_cents=500)
        db.add(order)
        db.flush()
        communication = PaymentCommunication(tenant_id=FIXTURE_TENANT_ID, sale_order_id=order.id, client_id=owner.id, idempotency_key="refusal-key-0001")
        db.add(communication)
        db.commit()
        communication_id, order_id = communication.id, order.id
    authenticate_admin(client)
    listed = client.get("/admin/payment-communications")
    assert listed.status_code == 200
    assert listed.json()["communications"][0]["id"] == str(communication_id)
    assert listed.json()["communications"][0]["client_name"] == "Cliente Recusa"
    assert owner.phone_e164 not in listed.text
    assert client.post(f"/admin/payment-communications/{communication_id}/decision", json={"decision": "refused"}).json()["status"] == "refused"
    assert client.post(f"/admin/payment-communications/{communication_id}/decision", json={"decision": "confirmed"}).json()["status"] == "refused"
    refused_summary = client.get("/admin/payment-communications").json()["summary"]
    assert refused_summary["selected_cents"] == 0
    assert refused_summary["reported_cents"] == 0
    assert refused_summary["confirmed_cents"] == 0
    with SessionLocal() as db:
        assert db.get(SaleOrder, order_id).payment_status == "cancelled"
        outboxes = list(db.scalars(select(PaymentNotificationOutbox)))
        assert len(outboxes) == 1
        assert outboxes[0].template_kind == "refused"
        outbox_id = outboxes[0].id
        outboxes[0].status = "failed"
        outboxes[0].attempts = 1
        delivery = db.scalar(select(NotificationDelivery).where(NotificationDelivery.channel == "whatsapp"))
        delivery.status, delivery.attempts = "failed", 1
        db.commit()
    monkeypatch.setenv("WHATSAPP_MAX_ATTEMPTS", "2")
    assert client.post(f"/admin/payment-notifications/{outbox_id}/retry").json()["status"] == "queued"
    with SessionLocal() as db:
        outbox = db.get(PaymentNotificationOutbox, outbox_id)
        outbox.status = "failed"
        outbox.attempts = 2
        db.commit()
    assert client.post(f"/admin/payment-notifications/{outbox_id}/retry").status_code == 409


def test_admin_payment_dashboard_groups_orders_uses_snapshots_and_paginates_without_n_plus_one(
    client: TestClient,
):
    reference = now()
    with SessionLocal() as db:
        ana = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Ana Pagamentos", phone_e164="+5511555554411")
        bia = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Bia Histórica", phone_e164="+5511555554422")
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Evento atual")
        db.add_all([ana, bia, parent])
        db.flush()
        gallery = DerivedGallery(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            client_id=ana.id,
            name="Privada da Ana",
        )
        db.add(gallery)
        db.flush()
        folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            name="Seleção atual",
            status="released",
            released_at=reference - timedelta(minutes=20),
        )
        db.add(folder)
        db.flush()
        photo = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            folder_id=folder.id,
            filename="selecionada.jpg",
            storage_key="dashboard/selecionada.jpg",
        )
        db.add(photo)
        db.flush()
        db.add_all(
            [
                PhotoSelection(tenant_id=FIXTURE_TENANT_ID,
                    derived_gallery_id=gallery.id,
                    photo_asset_id=photo.id,
                    client_id=ana.id,
                    created_at=reference - timedelta(minutes=20),
                ),
                PriceRule(tenant_id=FIXTURE_TENANT_ID,
                    parent_gallery_id=parent.id,
                    minimum_quantity=1,
                    maximum_quantity=None,
                    unit_price_cents=700,
                ),
            ]
        )
        reported = SaleOrder(tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=gallery.id,
            client_id=ana.id,
            payment_status="pending",
            total_cents=1200,
            created_at=reference - timedelta(minutes=10),
        )
        confirmed = SaleOrder(tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=gallery.id,
            client_id=ana.id,
            payment_status="confirmed",
            total_cents=800,
            confirmed_at=reference - timedelta(minutes=4),
            created_at=reference - timedelta(minutes=5),
        )
        removed_parent_id = uuid4()
        removed_gallery_id = uuid4()
        historical = SaleOrder(tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=None,
            derived_gallery_id_snapshot=removed_gallery_id,
            derived_gallery_name_snapshot="Galeria preservada",
            parent_gallery_id_snapshot=removed_parent_id,
            parent_gallery_name_snapshot="Evento removido",
            client_id=bia.id,
            client_name_snapshot=bia.full_name,
            payment_status="pending",
            total_cents=1500,
            created_at=reference,
        )
        editable_checkout = SaleOrder(tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=gallery.id,
            client_id=ana.id,
            payment_status="pending",
            total_cents=700,
            checkout_key="dashboard-editable-checkout",
            created_at=reference - timedelta(minutes=15),
        )
        db.add_all([reported, confirmed, historical, editable_checkout])
        db.flush()
        communication = PaymentCommunication(tenant_id=FIXTURE_TENANT_ID,
            sale_order_id=reported.id,
            client_id=ana.id,
            idempotency_key="dashboard-reported-0001",
        )
        db.add(communication)
        db.flush()
        db.add(
            PaymentNotificationOutbox(tenant_id=FIXTURE_TENANT_ID,
                payment_communication_id=communication.id,
                recipient_phone="+5511555554000",
                template_kind="photographer_reported",
                idempotency_key="dashboard-notice-0001",
                status="failed",
                attempts=1,
                last_error="Falha temporária sanitizada.",
            )
        )
        db.commit()
        communication_id = communication.id

    authenticate_admin(client)
    statement_count = 0
    context_statement_count = 0

    def count_statement(_conn, _cursor, statement, *_args) -> None:
        nonlocal statement_count, context_statement_count
        if statement.startswith(("SELECT tenant.", "SELECT tenant_admin.")):
            context_statement_count += 1
        else:
            statement_count += 1

    event.listen(engine, "before_cursor_execute", count_statement)
    try:
        first_page = client.get("/admin/payment-communications", params={"limit": 1})
    finally:
        event.remove(engine, "before_cursor_execute", count_statement)

    assert first_page.status_code == 200
    payload = first_page.json()
    assert payload["summary"] == {
        "clients": 2,
        "orders": 4,
        "total_cents": 1200,
        "selected_carts": 1,
        "selected_cents": 700,
        "selected_pricing_unavailable": 0,
        "reported_orders": 1,
        "reported_cents": 1200,
        "confirmed_orders": 1,
        "confirmed_cents": 800,
        "financial_statuses": {
            "awaiting_payment": 2,
                "confirmed_undelivered": 1,
            "reported": 1,
        },
    }
    assert len(payload["groups"]) == 1
    assert payload["groups"][0]["client"]["name"] == "Ana Pagamentos"
    assert payload["groups"][0]["financial_status"] == "reported"
    assert len(payload["groups"][0]["orders"]) == 3
    assert payload["page"]["next_cursor"]
    # Template e regras de preço acrescentam consultas constantes; o limite
    # continua independente da quantidade de clientes, pedidos, itens e comunicações.
    # A consulta adicional carrega todos os movimentos removidos em lote.
    assert statement_count <= 12  # Inclui duas revalidações de proprietário, sem query por pedido.
    assert context_statement_count <= 10

    second_page = client.get(
        "/admin/payment-communications",
        params={"limit": 1, "cursor": payload["page"]["next_cursor"]},
    )
    assert second_page.status_code == 200
    second_payload = second_page.json()
    assert second_payload["groups"][0]["client"]["name"] == "Bia Histórica"
    assert second_payload["groups"][0]["financial_status"] == "awaiting_payment"
    assert second_payload["groups"][0]["orders"][0]["gallery"] == {
        "id": str(removed_gallery_id),
        "name": "Galeria preservada",
        "removed": True,
    }
    assert len(second_payload["groups"][0]["orders"]) == 1
    assert second_payload["groups"][0]["totals"] == {
        "orders": 1,
        "total_cents": 0,
        "reported_orders": 0,
        "reported_cents": 0,
        "confirmed_orders": 0,
        "confirmed_cents": 0,
    }
    assert second_payload["selections_without_order"][0]["total_cents"] == 700
    assert payload["communications"][0]["id"] == str(communication_id)
    assert payload["communications"][0]["photographer_notification"]["last_error"] == "Falha temporária de entrega."
    assert second_payload["communications"] == []
    assert "Falha temporária sanitizada" not in second_page.text


def test_admin_payment_dashboard_combines_validated_filters(client: TestClient):
    reference = now()
    with SessionLocal() as db:
        ana = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Ana Filtro", phone_e164="+5511555554433")
        bia = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Bia Filtro", phone_e164="+5511555554444")
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Evento filtrável")
        other_parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Outro evento")
        db.add_all([ana, bia, parent, other_parent])
        db.flush()
        ana_gallery = DerivedGallery(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id, client_id=ana.id, name="Ana privada"
        )
        bia_gallery = DerivedGallery(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=other_parent.id, client_id=bia.id, name="Bia privada"
        )
        db.add_all([ana_gallery, bia_gallery])
        db.flush()
        ana_order = SaleOrder(tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=ana_gallery.id,
            client_id=ana.id,
            payment_status="pending",
            total_cents=1000,
            created_at=reference,
        )
        bia_order = SaleOrder(tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=bia_gallery.id,
            client_id=bia.id,
            payment_status="confirmed",
            total_cents=2000,
            confirmed_at=reference,
            created_at=reference,
        )
        db.add_all([ana_order, bia_order])
        db.flush()
        communication = PaymentCommunication(tenant_id=FIXTURE_TENANT_ID,
            sale_order_id=ana_order.id,
            client_id=ana.id,
            idempotency_key="combined-filter-0001",
        )
        db.add(communication)
        db.flush()
        db.add(
            PaymentNotificationOutbox(tenant_id=FIXTURE_TENANT_ID,
                payment_communication_id=communication.id,
                recipient_phone="+5511555554000",
                template_kind="photographer_reported",
                idempotency_key="combined-filter-notice-0001",
                status="failed",
                attempts=1,
            )
        )
        db.commit()
        parent_id = parent.id

    authenticate_admin(client)
    response = client.get(
        "/admin/payment-communications",
        params={
            "query": "ana",
            "parent_gallery_id": str(parent_id),
            "financial_status": "reported",
            "delivery_status": "failed",
            "created_from": (reference - timedelta(minutes=1)).isoformat(),
            "created_to": (reference + timedelta(minutes=1)).isoformat(),
        },
    )
    assert response.status_code == 200
    assert response.json()["summary"]["orders"] == 1
    assert response.json()["groups"][0]["client"]["name"] == "Ana Filtro"
    assert response.json()["facets"]["delivery_statuses"] == {"failed": 1}
    assert client.get(
        "/admin/payment-communications",
        params={"financial_status": "invalid"},
    ).status_code == 422
    assert client.get(
        "/admin/payment-communications",
        params={"created_from": reference.isoformat(), "created_to": (reference - timedelta(days=1)).isoformat()},
    ).status_code == 422
    assert client.get(
        "/admin/payment-communications", params={"cursor": "não-é-cursor"}
    ).status_code == 422


def test_admin_payment_templates_are_controlled_and_have_safe_defaults(client: TestClient):
    authenticate_admin(client)
    defaults = client.get("/admin/payment-message-templates")
    assert defaults.status_code == 200
    assert set(defaults.json()["templates"]) == {"confirmed", "refused"}
    assert defaults.json()["allowed_variables"] == [
        "cliente",
        "contexto_pagamento",
        "galeria",
        "pedido",
    ]
    invalid = client.put(
        "/admin/payment-message-templates/confirmed",
        json={"body": "Acesse https://exemplo.invalid/{{pedido}}"},
    )
    assert invalid.status_code == 422
    saved = client.put(
        "/admin/payment-message-templates/confirmed",
        json={"body": "Olá {{cliente}}, o pedido {{pedido}} da {{galeria}} foi confirmado."},
    )
    assert saved.status_code == 200
    assert saved.json()["body"].startswith("Olá {{cliente}}")


def test_payment_communication_contracts_enforce_role_and_gallery_owner(client: TestClient):
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Autorizada", phone_e164="+5511555554477")
        other = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Terceira", phone_e164="+5511555554488")
        db.add_all([owner, other])
        db.commit()
    gallery_id, _ = create_gallery_for_client(client, owner)
    with SessionLocal() as db:
        order = SaleOrder(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=gallery_id, client_id=owner.id, payment_status="pending", total_cents=500)
        db.add(order)
        db.commit()
        order_id = order.id

    authenticate_client(client, other.phone_e164)
    denied_status = client.get(f"/gallery/{gallery_id}/payment-communications")
    denied_report = client.post(
        f"/gallery/{gallery_id}/orders/{order_id}/payment-communications",
        json={"idempotency_key": "unauthorized-report-0001"},
    )
    denied_admin = client.get("/admin/payment-communications")
    assert denied_status.status_code == denied_report.status_code == denied_admin.status_code == 403
    assert "Cliente Autorizada" not in denied_status.text + denied_report.text + denied_admin.text


def test_admin_pricing_requires_contiguous_tiers_and_returns_jump_warning(client: TestClient):
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Preço", phone_e164="+5511555554366")
        db.add(owner)
        db.commit()
    gallery_id, _ = create_gallery_for_client(client, owner)
    with SessionLocal() as db:
        parent_id = db.get(DerivedGallery, gallery_id).parent_gallery_id
    authenticate_admin(client)
    invalid = client.put(
        f"/admin/parent-galleries/{parent_id}/pricing",
        json={"tiers": [{"minimum_quantity": 2, "maximum_quantity": None, "unit_price_cents": 500}]},
    )
    assert invalid.status_code == 422
    saved = client.put(
        f"/admin/parent-galleries/{parent_id}/pricing",
        json={
            "tiers": [
                {"minimum_quantity": 1, "maximum_quantity": 10, "unit_price_cents": 700},
                {"minimum_quantity": 11, "maximum_quantity": None, "unit_price_cents": 500},
            ],
        },
    )
    assert saved.status_code == 200
    assert saved.json()["has_downward_jump"] is False
    inherited = client.get(f"/admin/derived-galleries/{gallery_id}/pricing")
    assert inherited.json()["pix"]["scope"] == "global"
    assert inherited.json()["inherited_from_parent_gallery_id"] == str(parent_id)
    assert inherited.json()["editable"] is False
    assert client.put(
        f"/admin/derived-galleries/{gallery_id}/pricing",
        json={
            "tiers": [
                {
                    "minimum_quantity": 1,
                    "maximum_quantity": None,
                    "unit_price_cents": 100,
                }
            ],
        },
    ).status_code == 409


def test_private_gallery_uses_parent_sales_configuration_without_legacy_deadline_inheritance(
    client: TestClient,
):
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Herança", phone_e164="+5511555554367")
        db.add(owner)
        db.commit()
        owner_id = owner.id
    authenticate_admin(client)
    parent_id = UUID(
        client.post(
            "/admin/parent-galleries", json={"name": "Galeria pública herdada"}
        ).json()["id"]
    )
    settings = client.get(f"/admin/parent-galleries/{parent_id}/settings")
    assert settings.status_code == 200
    assert "selection_duration_days" not in settings.json()
    sales_settings = client.get(f"/admin/parent-galleries/{parent_id}/sales")
    assert sales_settings.status_code == 200
    assert "selection_duration_days" not in sales_settings.json()
    assert "selection_deadline" not in sales_settings.json()["capabilities"]
    assert client.patch(
        f"/admin/parent-galleries/{parent_id}/settings",
        json={"selection_duration_days": 14},
    ).status_code == 422
    assert client.put(
        f"/admin/parent-galleries/{parent_id}/sales",
        json={"selection_duration_days": 14},
    ).status_code == 422
    folder_id, photo_id = create_folder_photo(
        client, parent_id, storage_key="inheritance/photo.jpg", ready=True
    )
    assert client.post(
        f"/admin/photo-folders/{folder_id}/release", json={"gallery_ids": []}
    ).status_code == 200

    initial = client.put(
        f"/admin/parent-galleries/{parent_id}/sales",
        json={
            "tiers": [
                {
                    "minimum_quantity": 1,
                    "maximum_quantity": None,
                    "unit_price_cents": 700,
                }
            ],
            "sales_message": "Mensagem A",
            "favorites_enabled": True,
            "comments_enabled": True,
        },
    )
    assert initial.status_code == 200
    gallery_id = create_empty_private_gallery(
        client, parent_id=parent_id, client_id=owner_id, name="Privada herdada",
    )
    with SessionLocal() as db:
        gallery = db.get(DerivedGallery, gallery_id)
        assert gallery.selection_expires_at is None
        folder_deadline = db.get(PhotoFolder, folder_id).access_expires_at
        assert folder_deadline is not None

    rejected_override = client.patch(
        f"/admin/derived-galleries/{gallery_id}",
        json={"custom_message": "Override proibido", "favorites_enabled": False},
    )
    assert rejected_override.status_code == 422

    client.cookies.clear()
    authenticate_client(client, "+5511555554367")
    review = client.get(f"/gallery/{gallery_id}/review").json()["gallery"]
    assert review["selection_expires_at"] is None
    assert review["selection_open"] is True
    assert review["message"] == "Mensagem A"
    assert review["favorites_enabled"] is True
    assert review["comments_enabled"] is True
    with SessionLocal() as db:
        db.add(DerivedGalleryPhoto(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=gallery_id, photo_asset_id=photo_id))
        db.commit()
    assert client.post(
        f"/gallery/{gallery_id}/photos/{photo_id}/selection"
    ).status_code == 201

    client.cookies.clear()
    authenticate_admin(client)
    set_test_global_pix(VALID_PIX_B, "Instrução B")
    changed_before_checkout = client.put(
        f"/admin/parent-galleries/{parent_id}/sales",
        json={
            "tiers": [
                {
                    "minimum_quantity": 1,
                    "maximum_quantity": None,
                    "unit_price_cents": 900,
                }
            ],
            "sales_message": "Mensagem B",
            "favorites_enabled": False,
            "comments_enabled": False,
        },
    )
    assert changed_before_checkout.status_code == 200
    with SessionLocal() as db:
        assert db.get(DerivedGallery, gallery_id).selection_expires_at is None
        assert db.get(PhotoFolder, folder_id).access_expires_at == folder_deadline

    client.cookies.clear()
    authenticate_client(client, "+5511555554367")
    review = client.get(f"/gallery/{gallery_id}/review").json()["gallery"]
    assert review["selection_expires_at"] is None
    assert review["message"] == "Mensagem B"
    assert review["favorites_enabled"] is False
    order = client.post(
        f"/gallery/{gallery_id}/checkout",
        json={"idempotency_key": "inherited-checkout-0001"},
    )
    assert order.status_code == 201
    order_id = order.json()["id"]

    client.cookies.clear()
    authenticate_admin(client)
    set_test_global_pix(VALID_PIX_A, "Instrução C")
    assert client.put(
        f"/admin/parent-galleries/{parent_id}/sales",
        json={
            "tiers": [
                {
                    "minimum_quantity": 1,
                    "maximum_quantity": None,
                    "unit_price_cents": 1_100,
                }
            ],
            "sales_message": "Mensagem C",
            "favorites_enabled": False,
            "comments_enabled": False,
        },
    ).status_code == 200

    client.cookies.clear()
    authenticate_client(client, "+5511555554367")
    frozen = client.get(f"/gallery/{gallery_id}/orders/{order_id}")
    assert frozen.status_code == 200
    assert frozen.json()["total_cents"] == 900
    assert frozen.json()["sales_message"] == "Mensagem B"
    assert frozen.json()["pix"]["copy_paste"] == VALID_PIX_B
    assert frozen.json()["pix"]["instructions"] == "Instrução B"


def test_admin_sees_pending_order_snapshots_without_confirming_it(client: TestClient):
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Conferência", phone_e164="+5511555554377")
        db.add(owner)
        db.commit()
    gallery_id, photo_id = create_gallery_for_client(client, owner)
    with SessionLocal() as db:
        gallery = db.get(DerivedGallery, gallery_id)
        db.add_all([
            PriceRule(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=gallery.parent_gallery_id, minimum_quantity=1, maximum_quantity=None, unit_price_cents=900),
            PhotoSelection(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=gallery_id, photo_asset_id=photo_id, client_id=owner.id),
        ])
        db.commit()
        create_pending_checkout(db, gallery=gallery, client=owner, checkout_key="admin-order-snapshot-0001")
        db.commit()
    authenticate_admin(client)
    response = client.get(f"/admin/derived-galleries/{gallery_id}/orders")
    assert response.status_code == 200
    order = response.json()["orders"][0]
    assert order["payment_status"] == "pending"
    assert order["total_cents"] == 900
    assert order["price_rule"]["unit_price_cents"] == 900
    assert order["pix"]["copy_paste"] == VALID_PIX_A
    assert order["items"] == [{"photo_id": str(photo_id), "name": "IMG_0001.jpg", "unit_price_cents": 900}]
    with SessionLocal() as db:
        assert db.scalar(select(SaleOrder).where(SaleOrder.derived_gallery_id == gallery_id)).payment_status == "pending"


def test_real_selection_routes_keep_public_and_private_counters_in_sync_through_payment(
    client: TestClient,
) -> None:
    """Contrato da change: uma projeção, inclusive para seleção originada do filtro facial."""
    from app.auth import (
        FacialSearchCandidate,
        FacialSearchRequest,
        GalleryFacialPolicy,
    )

    authenticate_admin(client)
    owner_id = UUID(
        client.post(
            "/admin/clients",
            json={"full_name": "Cliente Contadores", "phone_e164": "+5511555591001"},
        ).json()["id"]
    )
    parent_id = UUID(
        client.post("/admin/parent-galleries", json={"name": "Evento Contadores"}).json()["id"]
    )
    assert client.put(f"/admin/parent-galleries/{parent_id}/clients/{owner_id}").status_code == 200
    folder_id, first_photo_id = create_folder_photo(client, parent_id, ready=True)
    second_photo_id = UUID(
        register_legacy_photo(client,
            f"/admin/photo-folders/{folder_id}/photos",
            json={
                "filename": "IMG_0002.jpg",
                "storage_key": "events/counters/img-0002.jpg",
            },
        ).json()["id"]
    )
    mark_photo_ready(second_photo_id)
    assert client.post(f"/admin/photo-folders/{folder_id}/release", json={"gallery_ids": []}).status_code == 200

    with SessionLocal() as db:
        owner = db.get(Client, owner_id)
        policy = GalleryFacialPolicy(tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent_id,
            status="active",
            legal_notice_version="test-notice",
            legal_basis_reference="test-authority",
            retention_policy_version="test-retention",
            model_version="test-model",
            quality_version="test-quality",
            actor_admin_id=db.scalar(select(AdminUser.id)),
            activated_at=now(),
        )
        db.add(policy)
        db.flush()
        search = FacialSearchRequest(tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent_id,
            client_id=owner_id,
            policy_id=policy.id,
            status="ready",
            consent_version="test-consent",
            legal_notice_version="test-notice",
            subject_declaration="adult",
            model_version="test-model",
            quality_version="test-quality",
            index_generation=1,
            snapshot_total=1,
            snapshot_ready=1,
            compare_total=1,
            compare_done=1,
            expires_at=now() + timedelta(hours=1),
        )
        db.add(search)
        db.flush()
        db.add(
            FacialSearchCandidate(tenant_id=FIXTURE_TENANT_ID,
                search_request_id=search.id,
                parent_gallery_id=parent_id,
                client_id=owner_id,
                photo_asset_id=second_photo_id,
                rank=1,
                quality_band="best",
                expires_at=search.expires_at,
            )
        )
        db.add(
            PriceRule(tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent_id,
                minimum_quantity=1,
                maximum_quantity=None,
                unit_price_cents=500,
            )
        )
        db.commit()
        search_id = search.id
        owner_phone = owner.phone_e164

    client.cookies.clear()
    authenticate_client(client, owner_phone)
    first = client.post(f"/public-galleries/{parent_id}/photos/{first_photo_id}/selection")
    assert first.status_code == 201
    assert first.json()["private_gallery_id"] is None
    facial = client.post(
        f"/public-galleries/{parent_id}/facial-searches/{search_id}"
        f"/candidates/{second_photo_id}/selection"
    )
    assert facial.status_code == 201

    client.cookies.clear()
    authenticate_admin(client)
    public_card = client.get(f"/admin/parent-galleries/{parent_id}/clients").json()["clients"][0]
    assert public_card["selected_count"] == 2
    assert public_card["purchased_count"] == 0
    selected_summary = client.get("/admin/payment-communications").json()["summary"]
    assert selected_summary["selected_cents"] == 1_000
    assert selected_summary["reported_cents"] == 0
    assert selected_summary["confirmed_cents"] == 0

    client.cookies.clear()
    authenticate_client(client, owner_phone)
    order = client.post("/library/cart/prepare")
    assert order.status_code == 200, order.text
    payment = order.json()["payment"]
    reported = client.post(
        f"/library/payments/{payment['id']}/report",
        json={"revision": payment["revision"], "idempotency_key": "counter-payment-0001"},
    )
    assert reported.status_code == 200, reported.text

    client.cookies.clear()
    authenticate_admin(client)
    communication_id = UUID(reported.json()["id"])
    reported_summary = client.get("/admin/payment-communications").json()["summary"]
    assert reported_summary["selected_cents"] == 0
    assert reported_summary["reported_cents"] == 1_000
    assert reported_summary["confirmed_cents"] == 0
    assert client.post(
        f"/admin/payment-communications/{communication_id}/decision",
        json={"decision": "confirmed", "payment_group_id": payment["id"]},
    ).status_code == 200
    confirmed_summary = client.get("/admin/payment-communications").json()["summary"]
    assert confirmed_summary["selected_cents"] == 0
    assert confirmed_summary["reported_cents"] == 0
    assert confirmed_summary["confirmed_cents"] == 1_000
    public_confirmed = client.get(f"/admin/parent-galleries/{parent_id}/clients").json()[
        "clients"
    ][0]
    assert public_confirmed["purchased_count"] == 2

    corrected = client.post(
        f"/admin/payment-communications/{communication_id}/correction",
        json={"idempotency_key": "counter-correction-0001", "payment_group_id": payment["id"]},
    )
    assert corrected.status_code == 200
    corrected_summary = client.get("/admin/payment-communications").json()["summary"]
    assert corrected_summary["selected_cents"] == 0
    assert corrected_summary["reported_cents"] == 1_000
    assert corrected_summary["confirmed_cents"] == 0
    public_corrected = client.get(f"/admin/parent-galleries/{parent_id}/clients").json()[
        "clients"
    ][0]
    assert public_corrected["purchased_count"] == 0


def test_same_client_commercial_journey_stays_isolated_across_two_galleries_and_folders(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pedidos, decisões e falhas de mensagem não atravessam a fronteira da Galeria pública."""
    from app.auth import NotificationDelivery, NotificationEvent
    from app.messaging import WhatsAppDeliveryError
    from app.worker import process_next_payment_notification

    class FailingProvider:
        def send_transactional(self, phone_e164, message, *, idempotency_key):
            del phone_e164, message, idempotency_key
            raise WhatsAppDeliveryError("Provedor temporariamente indisponível.", transient=False)

    monkeypatch.setenv("WHATSAPP_MAX_ATTEMPTS", "1")
    from app.whatsapp_binding import provider_for as owned_provider
    monkeypatch.setattr("app.worker.provider_for", lambda db, *, tenant_id, adapter=None: owned_provider(db, tenant_id=tenant_id, adapter=FailingProvider()))
    monkeypatch.setattr("app.notification_delivery.provider_for", lambda db, *, tenant_id, adapter=None: owned_provider(db, tenant_id=tenant_id, adapter=FailingProvider()))
    authenticate_admin(client)
    owner_id = UUID(
        client.post(
            "/admin/clients",
            json={"full_name": "Cliente Duas Galerias", "phone_e164": "+5511555591099"},
        ).json()["id"]
    )
    first_parent_id = UUID(
        client.post("/admin/parent-galleries", json={"name": "Evento A"}).json()["id"]
    )
    second_parent_id = UUID(
        client.post("/admin/parent-galleries", json={"name": "Evento B"}).json()["id"]
    )
    for parent_id in (first_parent_id, second_parent_id):
        assert client.put(f"/admin/parent-galleries/{parent_id}/clients/{owner_id}").status_code == 200

    first_folder_id, first_photo_id = create_folder_photo(
        client,
        first_parent_id,
        folder_name="Cerimônia",
        storage_key="events/journey-a/cerimonia.jpg",
        ready=True,
    )
    second_folder_id, second_photo_id = create_folder_photo(
        client,
        first_parent_id,
        folder_name="Confraternização",
        storage_key="events/journey-a/confraternizacao.jpg",
        ready=True,
    )
    third_folder_id, third_photo_id = create_folder_photo(
        client,
        second_parent_id,
        folder_name="Retratos",
        storage_key="events/journey-b/retrato.jpg",
        ready=True,
    )
    for folder_id in (first_folder_id, second_folder_id, third_folder_id):
        assert client.post(f"/admin/photo-folders/{folder_id}/release", json={"gallery_ids": []}).status_code == 200
    with SessionLocal() as db:
        db.add_all(
            [
                PriceRule(tenant_id=FIXTURE_TENANT_ID,
                    parent_gallery_id=first_parent_id,
                    minimum_quantity=1,
                    maximum_quantity=None,
                    unit_price_cents=500,
                ),
                PriceRule(tenant_id=FIXTURE_TENANT_ID,
                    parent_gallery_id=second_parent_id,
                    minimum_quantity=1,
                    maximum_quantity=None,
                    unit_price_cents=700,
                ),
            ]
        )
        owner_phone = db.get(Client, owner_id).phone_e164
        db.commit()

    # Regressão da compatibilidade legada: o fluxo canônico já não cria derivadas.
    with SessionLocal() as db:
        first_gallery = DerivedGallery(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=first_parent_id, client_id=owner_id, name="Evento A privado"
        )
        second_gallery = DerivedGallery(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=second_parent_id, client_id=owner_id, name="Evento B privado"
        )
        db.add_all([first_gallery, second_gallery])
        db.flush()
        first_gallery_id, second_gallery_id = first_gallery.id, second_gallery.id
        db.add_all([
            DerivedGalleryPhoto(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=first_gallery_id, photo_asset_id=first_photo_id),
            DerivedGalleryPhoto(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=first_gallery_id, photo_asset_id=second_photo_id),
            DerivedGalleryPhoto(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=second_gallery_id, photo_asset_id=third_photo_id),
        ])
        db.commit()
    client.cookies.clear()
    authenticate_client(client, owner_phone)
    first_selection = client.post(f"/gallery/{first_gallery_id}/photos/{first_photo_id}/selection")
    second_selection = client.post(f"/gallery/{first_gallery_id}/photos/{second_photo_id}/selection")
    third_selection = client.post(f"/gallery/{second_gallery_id}/photos/{third_photo_id}/selection")
    assert first_selection.status_code == second_selection.status_code == third_selection.status_code == 201

    client.cookies.clear()
    authenticate_admin(client)
    assert client.get(f"/admin/parent-galleries/{first_parent_id}/clients").json()["clients"][0][
        "selected_count"
    ] == 2
    assert client.get(f"/admin/parent-galleries/{second_parent_id}/clients").json()["clients"][0][
        "selected_count"
    ] == 1
    client.cookies.clear()
    authenticate_client(client, owner_phone)

    first_order = client.post(
        f"/gallery/{first_gallery_id}/checkout",
        json={"idempotency_key": "two-gallery-order-a"},
    )
    second_order = client.post(
        f"/gallery/{second_gallery_id}/checkout",
        json={"idempotency_key": "two-gallery-order-b"},
    )
    assert first_order.status_code == second_order.status_code == 201
    assert first_order.json()["total_cents"] == 1_000
    assert second_order.json()["total_cents"] == 700
    first_report = client.post(
        f"/gallery/{first_gallery_id}/orders/{first_order.json()['id']}/payment-communications",
        json={"idempotency_key": "two-gallery-payment-a"},
    )
    second_report = client.post(
        f"/gallery/{second_gallery_id}/orders/{second_order.json()['id']}/payment-communications",
        json={"idempotency_key": "two-gallery-payment-b"},
    )
    assert first_report.status_code == second_report.status_code == 201

    client.cookies.clear()
    authenticate_admin(client)
    first_communication_id = UUID(first_report.json()["id"])
    second_communication_id = UUID(second_report.json()["id"])
    first_pending_member = client.get(
        f"/admin/derived-galleries/{first_gallery_id}/members"
    ).json()["members"][0]
    second_pending_member = client.get(
        f"/admin/derived-galleries/{second_gallery_id}/members"
    ).json()["members"][0]
    assert (first_pending_member["selected_count"], first_pending_member["purchased_count"]) == (
        2,
        0,
    )
    assert (
        second_pending_member["selected_count"],
        second_pending_member["purchased_count"],
    ) == (1, 0)
    first_pending_photos = client.get(
        f"/admin/derived-galleries/{first_gallery_id}/photos"
    ).json()["photos"]
    assert {
        state["state"]
        for photo in first_pending_photos
        for state in photo["commercial_states"]
    } == {"payment_reported"}
    with SessionLocal() as db:
        for notification in db.scalars(
            select(PaymentNotificationOutbox).where(
                PaymentNotificationOutbox.template_kind == "photographer_reported"
            )
        ):
            notification.status = "sent"
        # Agora o registro financeiro é projeção: simular aceite também na fila real.
        for delivery in db.scalars(select(NotificationDelivery).where(
            NotificationDelivery.event_id.in_(select(NotificationEvent.id).where(
                NotificationEvent.event_type == "payment_reported")),
            NotificationDelivery.channel == "whatsapp",
        )):
            delivery.status = "accepted"
        db.commit()

    assert client.post(
        f"/admin/payment-communications/{first_communication_id}/decision",
        json={"decision": "confirmed"},
    ).status_code == 200
    mixed_summary = client.get("/admin/payment-communications").json()["summary"]
    assert mixed_summary["selected_cents"] == 0
    assert mixed_summary["reported_cents"] == 700
    assert mixed_summary["confirmed_cents"] == 1_000
    assert process_next_payment_notification() is True
    with SessionLocal() as db:
        first_order_row = db.get(SaleOrder, UUID(first_order.json()["id"]))
        failed_notice = db.scalar(
            select(PaymentNotificationOutbox).where(
                PaymentNotificationOutbox.payment_communication_id == first_communication_id,
                PaymentNotificationOutbox.template_kind == "confirmed",
            )
        )
        assert first_order_row.payment_status == "confirmed"
        assert failed_notice.status == "failed"

    assert client.post(
        f"/admin/payment-communications/{second_communication_id}/decision",
        json={"decision": "confirmed"},
    ).status_code == 200
    with SessionLocal() as db:
        notices_before_correction = list(
            db.scalars(
                select(PaymentNotificationOutbox).where(
                    PaymentNotificationOutbox.payment_communication_id == first_communication_id
                )
            )
        )
    corrected = client.post(
        f"/admin/payment-communications/{first_communication_id}/correction",
        json={"idempotency_key": "two-gallery-correction-a"},
    )
    assert corrected.status_code == 200
    corrected_summary = client.get("/admin/payment-communications").json()["summary"]
    assert corrected_summary["selected_cents"] == 0
    assert corrected_summary["reported_cents"] == 1_000
    assert corrected_summary["confirmed_cents"] == 700
    with SessionLocal() as db:
        assert db.get(SaleOrder, UUID(first_order.json()["id"])).payment_status == "pending"
        assert db.get(SaleOrder, UUID(second_order.json()["id"])).payment_status == "confirmed"
        assert len(
            list(
                db.scalars(
                    select(PaymentNotificationOutbox).where(
                        PaymentNotificationOutbox.payment_communication_id == first_communication_id
                    )
                )
            )
        ) == len(notices_before_correction)

    assert client.post(
        f"/admin/payment-communications/{first_communication_id}/decision",
        json={"decision": "confirmed"},
    ).status_code == 200
    with SessionLocal() as db:
        assert db.get(SaleOrder, UUID(first_order.json()["id"])).payment_status == "confirmed"
        first_decision_notices = list(
            db.scalars(
                select(PaymentNotificationOutbox).where(
                    PaymentNotificationOutbox.payment_communication_id == first_communication_id,
                    PaymentNotificationOutbox.template_kind == "confirmed",
                )
            )
        )
        assert len(first_decision_notices) == 2
        assert len({notice.idempotency_key for notice in first_decision_notices}) == 2

    first_card = client.get(f"/admin/parent-galleries/{first_parent_id}/clients").json()["clients"][0]
    second_card = client.get(f"/admin/parent-galleries/{second_parent_id}/clients").json()["clients"][0]
    assert (first_card["selected_count"], first_card["purchased_count"]) == (0, 2)
    assert (second_card["selected_count"], second_card["purchased_count"]) == (0, 1)
    first_purchased_photos = client.get(
        f"/admin/derived-galleries/{first_gallery_id}/photos"
    ).json()["photos"]
    assert {
        state["state"]
        for photo in first_purchased_photos
        for state in photo["commercial_states"]
    } == {"purchased"}

    dashboard = client.get("/admin/payment-communications").json()
    gallery_groups = {
        order["parent_gallery"]["id"]: order
        for group in dashboard["groups"]
        for order in group["orders"]
    }
    assert set(gallery_groups) == {str(first_parent_id), str(second_parent_id)}
    assert {folder["name"] for folder in gallery_groups[str(first_parent_id)]["folders"]} == {
        "Cerimônia",
        "Confraternização",
    }


def test_client_cart_projection_is_batched_and_isolated_between_members() -> None:
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente do carrinho", phone_e164="+5511777777711")
        other = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Outra cliente", phone_e164="+5511777777722")
        db.add_all([owner, other])
        db.flush()
        galleries: list[DerivedGallery] = []
        for position in range(5):
            parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name=f"Evento {position}")
            db.add(parent)
            db.flush()
            db.add(
                PriceRule(tenant_id=FIXTURE_TENANT_ID,
                    parent_gallery_id=parent.id,
                    minimum_quantity=1,
                    maximum_quantity=None,
                    unit_price_cents=500 + position,
                )
            )
            folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id,
                name="Fotos",
                status="released",
            )
            gallery = DerivedGallery(
                tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id,
                client_id=owner.id,
                name=f"Privada {position}",
            )
            db.add_all([folder, gallery])
            db.flush()
            photo = PhotoAsset(
                tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id,
                folder_id=folder.id,
                filename=f"IMG_{position}.jpg",
                storage_key=f"batched/{position}.jpg",
            )
            db.add(photo)
            db.flush()
            db.add_all(
                [
                    PhotoSelection(tenant_id=FIXTURE_TENANT_ID,
                        derived_gallery_id=gallery.id,
                        photo_asset_id=photo.id,
                        client_id=owner.id,
                    ),
                    PhotoSelection(tenant_id=FIXTURE_TENANT_ID,
                        derived_gallery_id=gallery.id,
                        photo_asset_id=photo.id,
                        client_id=other.id,
                    ),
                ]
            )
            galleries.append(gallery)
        db.commit()

        statement_count = 0

        def count_statement(*_args) -> None:
            nonlocal statement_count
            statement_count += 1

        event.listen(engine, "before_cursor_execute", count_statement)
        try:
            payload = client_carts_by_gallery_payload(
                db, galleries=galleries, client_id=owner.id
            )
        finally:
            event.remove(engine, "before_cursor_execute", count_statement)

        assert statement_count <= 8  # seis consultas em lote + duas revalidações de conta
        assert len(payload) == 5
        assert all(cart["quantity"] == 1 for cart in payload.values())
        assert {
            item["name"]
            for cart in payload.values()
            for item in cart["items"]
        } == {f"IMG_{position}.jpg" for position in range(5)}


def test_client_library_and_purchase_history_queries_remain_batched(
    client: TestClient,
) -> None:
    phone = "+5511777777733"
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente", phone_e164=phone)
        db.add(owner)
        db.commit()
        owner_id = owner.id

    def add_gallery(position: int) -> None:
        with SessionLocal() as db:
            parent = ParentGallery(
                tenant_id=FIXTURE_TENANT_ID,
                name=f"Evento da biblioteca {position}",
                event_name=f"Evento {position}",
            )
            db.add(parent)
            db.flush()
            folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id,
                name="Fotos",
                status="released",
                purpose="content",
            )
            gallery = DerivedGallery(
                tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id,
                client_id=owner_id,
                name=f"Privada {position}",
            )
            db.add_all(
                [
                    folder,
                    gallery,
                    ParentGalleryRegistration(tenant_id=FIXTURE_TENANT_ID,
                        parent_gallery_id=parent.id,
                        client_id=owner_id,
                        status="active",
                    ),
                ]
            )
            db.flush()
            photo = PhotoAsset(
                tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id,
                folder_id=folder.id,
                filename=f"IMG_{position:04d}.jpg",
                storage_key=f"library-batched/{position}.jpg",
            )
            db.add(photo)
            db.flush()
            db.add(
                DerivedGalleryPhoto(tenant_id=FIXTURE_TENANT_ID,
                    derived_gallery_id=gallery.id,
                    photo_asset_id=photo.id,
                    origin="client",
                )
            )
            order = SaleOrder(tenant_id=FIXTURE_TENANT_ID,
                derived_gallery_id=gallery.id,
                derived_gallery_id_snapshot=gallery.id,
                derived_gallery_name_snapshot=gallery.name,
                parent_gallery_id_snapshot=parent.id,
                parent_gallery_name_snapshot=parent.name,
                client_id=owner_id,
                client_name_snapshot="Cliente",
                payment_status="pending",
                total_cents=700,
                frozen_at=now(),
            )
            db.add(order)
            db.flush()
            db.add(
                SaleOrderItem(tenant_id=FIXTURE_TENANT_ID,
                    sale_order_id=order.id,
                    photo_asset_id=photo.id,
                    photo_asset_id_snapshot=photo.id,
                    filename_snapshot=photo.filename,
                    folder_id_snapshot=folder.id,
                    folder_name_snapshot=folder.name,
                    unit_price_cents=700,
                )
            )
            db.add(
                PaymentCommunication(tenant_id=FIXTURE_TENANT_ID,
                    sale_order_id=order.id,
                    client_id=owner_id,
                    idempotency_key=f"library-batched-payment-{position}",
                )
            )
            db.commit()

    def measure(path: str) -> tuple[int, float, dict]:
        statement_count = 0

        def count_statement(*_args) -> None:
            nonlocal statement_count
            statement_count += 1

        event.listen(engine, "before_cursor_execute", count_statement)
        started_at = perf_counter()
        try:
            response = client.get(path)
        finally:
            elapsed = perf_counter() - started_at
            event.remove(engine, "before_cursor_execute", count_statement)
        assert response.status_code == 200
        return statement_count, elapsed, response.json()

    add_gallery(0)
    authenticate_client(client, phone)
    base_library_queries, base_library_seconds, base_library = measure("/library")
    base_history_queries, base_history_seconds, base_history = measure("/library/purchases")

    for position in range(1, 5):
        add_gallery(position)

    expanded_library_queries, expanded_library_seconds, expanded_library = measure("/library")
    expanded_history_queries, expanded_history_seconds, expanded_history = measure(
        "/library/purchases"
    )

    assert len(base_library["journeys"]) == len(base_history["orders"]) == 1
    assert len(expanded_library["journeys"]) == len(expanded_history["orders"]) == 5
    assert expanded_library_queries <= base_library_queries + 1
    assert expanded_history_queries <= base_history_queries + 1
    print(
        "library batching diagnostic:",
        {
            "library": {
                "one": [base_library_queries, round(base_library_seconds, 4)],
                "five": [expanded_library_queries, round(expanded_library_seconds, 4)],
            },
            "purchases": {
                "one": [base_history_queries, round(base_history_seconds, 4)],
                "five": [expanded_history_queries, round(expanded_history_seconds, 4)],
            },
        },
    )


def test_private_media_payment_correction_and_reopening_contracts_start_missing(
    client: TestClient,
) -> None:
    """Contratos HTTP ausentes antes da implementação não dependem de fixtures implícitas."""
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Operações", phone_e164="+5511555591002")
        db.add(owner)
        db.commit()
        owner_id = owner.id
        owner_phone = owner.phone_e164

    gallery_id, _ = create_gallery_for_client(client, owner)
    authenticate_admin(client)
    created_folder = client.post(
        f"/admin/derived-galleries/{gallery_id}/folders",
        json={"name": "Ensaio privado", "access_duration_days": 7},
    )
    assert created_folder.status_code == 201
    private_folder_id = UUID(created_folder.json()["id"])
    assert client.get(f"/admin/derived-galleries/{gallery_id}/folders").status_code == 200
    assert (
        register_legacy_photo(client,
            f"/admin/photo-folders/{private_folder_id}/photos",
            json={
                "filename": "PRIVADA_0001.jpg",
                "storage_key": f"private/{gallery_id}/private-0001.jpg",
            },
        ).status_code
        == 201
    )

    with SessionLocal() as db:
        gallery = db.get(DerivedGallery, gallery_id)
        gallery.selection_expires_at = now() + timedelta(days=30)
        folder = db.get(PhotoFolder, private_folder_id)
        folder.status = "released"
        folder.access_expires_at = now() - timedelta(minutes=1)
        order = SaleOrder(tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=gallery_id,
            client_id=owner_id,
            payment_status="confirmed",
            total_cents=500,
            confirmed_at=now(),
        )
        db.add(order)
        db.flush()
        communication = PaymentCommunication(tenant_id=FIXTURE_TENANT_ID,
            sale_order_id=order.id,
            client_id=owner_id,
            idempotency_key="operations-correction-source",
            status="confirmed",
            decided_by_admin_id=db.scalar(select(AdminUser.id)),
            decided_at=now(),
        )
        db.add(communication)
        db.commit()
        communication_id = communication.id

    corrected = client.post(
        f"/admin/payment-communications/{communication_id}/correction",
        json={"idempotency_key": 'unit-test-idempotency-key-unique-001'},
    )
    assert corrected.status_code == 200
    assert corrected.json()["status"] == "pending_review"

    client.cookies.clear()
    authenticate_client(client, owner_phone)
    requested = client.post(
        f"/gallery/{gallery_id}/reopening-requests",
        json={"folder_id": str(private_folder_id), "idempotency_key": "operations-reopening-0001"},
    )
    repeated = client.post(
        f"/gallery/{gallery_id}/reopening-requests",
        json={"folder_id": str(private_folder_id), "idempotency_key": "operations-reopening-0002"},
    )
    assert requested.status_code == repeated.status_code == 201
    assert requested.json()["id"] == repeated.json()["id"]
    reopening_id = requested.json()["id"]
    status_response = client.get(
        f"/gallery/{gallery_id}/reopening-requests", params={"folder_id": str(private_folder_id)}
    )
    assert status_response.status_code == 200
    assert status_response.json()["request"]["id"] == reopening_id
    assert client.get(
        f"/gallery/{gallery_id}/reopening-requests", params={"folder_id": str(uuid4())}
    ).status_code == 404
    with SessionLocal() as db:
        gallery = db.get(DerivedGallery, gallery_id)
        second_folder = PhotoFolder(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=gallery.parent_gallery_id,
            derived_gallery_id=gallery.id,
            name="Ensaio privado adicional",
            purpose="content",
            status="released",
            position=1,
            access_duration_days=7,
            access_expires_at=now() - timedelta(minutes=1),
        )
        db.add(second_folder)
        db.flush()
        second_request = GalleryReopeningRequest(
            tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=gallery.id,
            photo_folder_id=second_folder.id,
            requested_by_client_id=owner_id,
            idempotency_key="operations-reopening-list-0002",
        )
        db.add(second_request)
        db.commit()
        second_reopening_id = str(second_request.id)
    client.cookies.clear()
    authenticate_admin(client)
    related_query_counts = {"notifications": 0, "folders": 0}

    def count_related_queries(_conn, _cursor, statement, *_args) -> None:
        normalized = statement.lower()
        if not normalized.lstrip().startswith("select"):
            return
        if "from gallery_reopening_notification_outbox" in normalized:
            related_query_counts["notifications"] += 1
        if "from photo_folder" in normalized:
            related_query_counts["folders"] += 1

    event.listen(engine, "before_cursor_execute", count_related_queries)
    try:
        listed = client.get("/admin/gallery-reopening-requests", params={"status": "pending"})
    finally:
        event.remove(engine, "before_cursor_execute", count_related_queries)
    assert listed.status_code == 200
    assert {item["id"] for item in listed.json()["requests"]} == {
        reopening_id,
        second_reopening_id,
    }
    assert related_query_counts == {"notifications": 1, "folders": 1}
    listed_request = next(
        item for item in listed.json()["requests"] if item["id"] == reopening_id
    )
    assert listed_request["folder_id"] == str(private_folder_id)
    assert listed_request["folder_name"] == "Ensaio privado"
    assert listed_request["folder_access_scope"] == "client"
    assert listed_request["requested_by_client_name"] == "Cliente Operações"
    assert listed_request["approved_duration_days"] is None
    approved = client.post(
        f"/admin/gallery-reopening-requests/{reopening_id}/decision",
        json={"decision": "approved", "access_duration_days": 3},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["folder_id"] == str(private_folder_id)
    assert approved.json()["approved_duration_days"] == 3
    with SessionLocal() as db:
        persisted_reopening = db.get(GalleryReopeningRequest, UUID(reopening_id))
        assert persisted_reopening.approved_duration_days == 3
        assert persisted_reopening.approved_until.replace(tzinfo=UTC) > now()

    client.cookies.clear()
    authenticate_client(client, owner_phone)
    assert client.post(
        f"/gallery/{gallery_id}/reopening-requests",
        json={"folder_id": str(private_folder_id), "idempotency_key": "operations-reopening-after-approval"},
    ).status_code == 409


def test_private_media_scope_constraints_reject_cross_gallery_ownership() -> None:
    with SessionLocal() as db:
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Evento Escopo")
        first_client = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Primeira", phone_e164="+5511555591011")
        second_client = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Segunda", phone_e164="+5511555591012")
        db.add_all([parent, first_client, second_client])
        db.flush()
        first_gallery = DerivedGallery(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            client_id=first_client.id,
            name="Privada A",
        )
        second_gallery = DerivedGallery(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            client_id=second_client.id,
            name="Privada B",
        )
        db.add_all([first_gallery, second_gallery])
        db.flush()
        public_folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            name="Pública",
            position=0,
        )
        first_folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            derived_gallery_id=first_gallery.id,
            name="Privada A",
            position=0,
        )
        second_folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            derived_gallery_id=second_gallery.id,
            name="Privada B",
            position=0,
        )
        db.add_all([public_folder, first_folder, second_folder])
        db.flush()
        with pytest.raises(IntegrityError), db.begin_nested():
            db.add(
                PhotoAsset(
                    tenant_id=FIXTURE_TENANT_ID,
                    parent_gallery_id=parent.id,
                    derived_gallery_id=second_gallery.id,
                    folder_id=first_folder.id,
                    filename="cross.jpg",
                    storage_key="private/cross.jpg",
                )
            )
            db.flush()


def test_financial_correction_and_reopening_constraints_are_idempotent() -> None:
    from app.auth import GalleryReopeningRequest, PaymentConfirmationCorrection

    with SessionLocal() as db:
        admin = fixture_admin(AdminUser(
            email="constraints@markina.test",
            password_hash="synthetic",
            email_verified=True,
            totp_secret="synthetic",
        ))
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Constraints", phone_e164="+5511555591013")
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Evento Constraints")
        db.add_all([admin, owner, parent])
        db.flush()
        gallery = DerivedGallery(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            client_id=owner.id,
            name="Privada Constraints",
            selection_expires_at=now() - timedelta(minutes=1),
        )
        db.add(gallery)
        db.flush()
        order = SaleOrder(tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=gallery.id,
            client_id=owner.id,
            payment_status="confirmed",
            total_cents=500,
        )
        db.add(order)
        db.flush()
        communication = PaymentCommunication(tenant_id=FIXTURE_TENANT_ID,
            sale_order_id=order.id,
            client_id=owner.id,
            idempotency_key="constraints-source",
            status="confirmed",
        )
        db.add(communication)
        db.flush()
        db.add(
            PaymentConfirmationCorrection(tenant_id=FIXTURE_TENANT_ID,
                payment_communication_id=communication.id,
                sale_order_id=order.id,
                actor_admin_id=admin.id,
                idempotency_key="constraints-correction",
                previous_communication_status="confirmed",
                previous_order_status="confirmed",
            )
        )
        db.add(
            GalleryReopeningRequest(tenant_id=FIXTURE_TENANT_ID,
                derived_gallery_id=gallery.id,
                requested_by_client_id=owner.id,
                idempotency_key="constraints-reopening-a",
            )
        )
        db.flush()
        with pytest.raises(IntegrityError), db.begin_nested():
            db.add(
                GalleryReopeningRequest(tenant_id=FIXTURE_TENANT_ID,
                    derived_gallery_id=gallery.id,
                    requested_by_client_id=owner.id,
                    idempotency_key="constraints-reopening-b",
                )
            )
            db.flush()


def test_private_upload_reuses_media_pipeline_without_entering_public_facial_scope(
    client: TestClient, tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MEDIA_SOURCE_ROOT", str(tmp_path / "source"))
    monkeypatch.setenv("MEDIA_DERIVATIVES_ROOT", str(tmp_path / "derivatives"))
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente Mídia Privada", phone_e164="+5511555591014")
        db.add(owner)
        db.commit()
        owner_phone = owner.phone_e164
    gallery_id, public_photo_id = create_gallery_for_client(client, owner)
    authenticate_admin(client)
    assert client.get(f"/admin/derived-galleries/{gallery_id}").json()["inherited_folder_display_mode"] == "individual"
    private_folder_id = UUID(
        client.post(
            f"/admin/derived-galleries/{gallery_id}/folders",
            json={"name": "Arquivos do dispositivo", "access_duration_days": 7},
        ).json()["id"]
    )
    private_photo_id = UUID(
        register_legacy_photo(client,
            f"/admin/photo-folders/{private_folder_id}/photos",
            json={
                "filename": "PRIVADA_0002.jpg",
                "storage_key": f"private/{gallery_id}/private-0002.jpg",
            },
        ).json()["id"]
    )
    image = BytesIO()
    Image.new("RGB", (48, 32), color=(40, 80, 120)).save(image, format="JPEG")
    assert client.put(
        f"/admin/photo-assets/{private_photo_id}/source",
        content=image.getvalue(),
        headers={"content-type": "image/jpeg"},
    ).status_code == 202
    with SessionLocal() as db:
        generate_derivatives(db, db.get(PhotoAsset, private_photo_id))
    published = client.post(f"/admin/photo-folders/{private_folder_id}/publish", json={})
    assert published.status_code == 200
    assert published.json()["available_count"] == 1
    assert published.json()["status"] == "released"

    private_listing = client.get(f"/admin/derived-galleries/{gallery_id}/photos").json()
    assert {item["id"] for item in private_listing["photos"]} == {
        str(public_photo_id),
        str(private_photo_id),
    }
    private_item = next(
        item for item in private_listing["photos"] if item["id"] == str(private_photo_id)
    )
    assert private_item["ownership"] == "private"
    with SessionLocal() as db:
        parent_id = db.get(DerivedGallery, gallery_id).parent_gallery_id
    public_catalog = client.get(
        f"/admin/parent-galleries/{parent_id}/available-photos"
    ).json()
    assert {item["id"] for item in public_catalog["photos"]} == {str(public_photo_id)}
    assert client.get(f"/admin/parent-galleries/{parent_id}/facial-index").json()[
        "progress"
    ]["total"] == 1
    assert client.get(f"/admin/derived-galleries/{gallery_id}/facial-index").json()[
        "progress"
    ]["total"] == 1

    client.cookies.clear()
    authenticate_client(client, owner_phone)
    client_photos = client.get(f"/gallery/{gallery_id}/photos").json()["photos"]
    assert {item["id"] for item in client_photos} == {
        str(public_photo_id),
        str(private_photo_id),
    }
    public_photos = client.get(f"/public-galleries/{parent_id}/photos")
    assert public_photos.status_code == 200
    assert {item["id"] for item in public_photos.json()["photos"]} == {str(public_photo_id)}
    assert client.get(
        f"/public-galleries/{parent_id}/photos/{private_photo_id}/preview"
    ).status_code == 404
    assert client.post(
        f"/gallery/{gallery_id}/photos/{private_photo_id}/selection"
    ).status_code == 201
    with SessionLocal() as db:
        other = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Outra cliente", phone_e164="+5511555591015")
        db.add(other)
        db.flush()
        db.add(ParentGalleryRegistration(tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent_id, client_id=other.id, status="active"
        ))
        db.commit()
    client.cookies.clear()
    authenticate_client(client, "+5511555591015")
    assert client.get(f"/public-galleries/{parent_id}/photos").status_code == 200
    assert client.get(
        f"/public-galleries/{parent_id}/photos/{private_photo_id}/preview"
    ).status_code == 404


def test_canonical_folder_audience_filters_list_preview_and_selection(
    client: TestClient, tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    derivatives = tmp_path / "derivatives"
    monkeypatch.setenv("MEDIA_DERIVATIVES_ROOT", str(derivatives))
    with SessionLocal() as db:
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Evento com públicos", favorites_enabled=True,
                               comments_enabled=True)
        people = [
            Client(tenant_id=FIXTURE_TENANT_ID, full_name=name, phone_e164=phone)
            for name, phone in (
                ("Ana", "+5511555592011"),
                ("Bia", "+5511555592012"),
                ("Cris", "+5511555592013"),
            )
        ]
        db.add_all([parent, *people])
        db.flush()
        for person in people:
            db.add(ParentGalleryRegistration(tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id, client_id=person.id, status="active"
            ))
            db.add(GalleryClientState(tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id, client_id=person.id, status="active"
            ))
        folders = [
            PhotoFolder(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, name=name, audience_scope=scope,
                        status=status, position=position)
            for position, (name, scope, status) in enumerate((
                ("Comum", "all", "released"),
                ("Restrita", "selected", "released"),
                ("Preparando", "selected", "preparing"),
            ))
        ]
        db.add_all(folders)
        db.flush()
        photos = [
            PhotoAsset(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, folder_id=folder.id,
                       filename=f"foto-{position}.jpg", storage_key=f"audience/{position}.jpg")
            for position, folder in enumerate(folders)
        ]
        db.add_all(photos)
        db.flush()
        for person in people[:2]:
            db.add(FolderClientGrant(tenant_id=FIXTURE_TENANT_ID,
                folder_id=folders[1].id, parent_gallery_id=parent.id, client_id=person.id
            ))
        db.add(FolderClientGrant(tenant_id=FIXTURE_TENANT_ID,
            folder_id=folders[2].id, parent_gallery_id=parent.id, client_id=people[0].id
        ))
        for photo in photos:
            path = derivatives / str(photo.id) / "client_preview.jpg"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"synthetic-preview")
            db.add(MediaDerivative(tenant_id=FIXTURE_TENANT_ID,
                photo_asset_id=photo.id, variant="client_preview",
                relative_path=f"{photo.id}/client_preview.jpg", status="ready", width=10, height=10
            ))
        db.commit()
        parent_id = parent.id
        ana_id = people[0].id
        bia_id = people[1].id
        common_folder_id = folders[0].id
        restricted_folder_id = folders[1].id
        common_id, restricted_id, preparing_id = (photo.id for photo in photos)
    client.cookies.clear()
    assert client.get(
        f"/public-galleries/{parent_id}/photos/{common_id}/preview"
    ).status_code == 403
    for phone, expected_ids in (
        ("+5511555592011", {common_id, restricted_id}),
        ("+5511555592012", {common_id, restricted_id}),
        ("+5511555592013", {common_id}),
    ):
        client.cookies.clear()
        authenticate_client(client, phone)
        listed = client.get(f"/public-galleries/{parent_id}/photos")
        assert listed.status_code == 200
        assert {UUID(item["id"]) for item in listed.json()["photos"]} == expected_ids
        assert {UUID(folder["id"]) for folder in listed.json()["folders"]} == (
            {common_folder_id, restricted_folder_id}
            if restricted_id in expected_ids else {common_folder_id}
        )
        assert all(folder["photo_count"] == 1 for folder in listed.json()["folders"])
        assert {UUID(item["folder_id"]) for item in listed.json()["photos"]} == (
            {common_folder_id, restricted_folder_id}
            if restricted_id in expected_ids else {common_folder_id}
        )
        assert "assigned_client_ids" not in listed.text
        if restricted_id not in expected_ids:
            assert str(restricted_folder_id) not in listed.text
        assert client.get(
            f"/public-galleries/{parent_id}/photos/{preparing_id}/preview"
        ).status_code == 404
        assert client.get(
            f"/public-galleries/{parent_id}/photos/{restricted_id}/preview"
        ).status_code == (200 if restricted_id in expected_ids else 404)
    assert client.post(
        f"/public-galleries/{parent_id}/photos/{restricted_id}/selection"
    ).status_code == 409
    assert client.post(
        f"/public-galleries/{parent_id}/photos/{restricted_id}/favorite"
    ).status_code == 404
    assert client.post(
        f"/public-galleries/{parent_id}/photos/{restricted_id}/comments",
        json={"body": "Não autorizado"},
    ).status_code == 404
    assert client.post(
        f"/public-galleries/{parent_id}/photos/{restricted_id}/view"
    ).status_code == 404
    with SessionLocal() as db:
        assert db.scalar(select(PhotoView)) is None
    with SessionLocal() as db:
        state = db.scalar(select(GalleryClientState).where(
            GalleryClientState.parent_gallery_id == parent_id,
            GalleryClientState.client_id == bia_id,
        ))
        state.status = "blocked"
        db.commit()
    client.cookies.clear()
    authenticate_client(client, "+5511555592012")
    assert client.get(f"/public-galleries/{parent_id}/photos").status_code == 403
    assert client.get(
        f"/public-galleries/{parent_id}/photos/{restricted_id}/preview"
    ).status_code == 403
    client.cookies.clear()
    authenticate_client(client, "+5511555592011")
    assert client.post(
        f"/public-galleries/{parent_id}/photos/{restricted_id}/selection"
    ).status_code == 201
    assert client.get(
        f"/public-galleries/{parent_id}/photos/{restricted_id}/preview"
    ).status_code == 200
    assert client.post(
        f"/public-galleries/{parent_id}/photos/{restricted_id}/favorite"
    ).status_code == 201
    assert client.post(
        f"/public-galleries/{parent_id}/photos/{restricted_id}/view"
    ).status_code == 200
    comment = client.post(
        f"/public-galleries/{parent_id}/photos/{restricted_id}/comments",
        json={"body": "Foto escolhida"},
    )
    assert comment.status_code == 201
    assert client.get(f"/public-galleries/{parent_id}/comments").json()["comments"] == [
        {"id": comment.json()["id"], "photo_id": str(restricted_id), "body": "Foto escolhida"}
    ]
    ana_photo = next(item for item in client.get(
        f"/public-galleries/{parent_id}/photos"
    ).json()["photos"] if item["id"] == str(restricted_id))
    assert ana_photo["selected"] is True
    assert ana_photo["favorited"] is True
    client.cookies.clear()
    authenticate_client(client, "+5511555592013")
    assert client.get(
        f"/public-galleries/{parent_id}/photos/{restricted_id}/preview"
    ).status_code == 404
    with SessionLocal() as db:
        bia_state = db.scalar(select(GalleryClientState).where(
            GalleryClientState.parent_gallery_id == parent_id,
            GalleryClientState.client_id == bia_id,
        ))
        bia_state.status = "active"
        db.commit()
    client.cookies.clear()
    authenticate_client(client, "+5511555592012")
    bia_photo = next(item for item in client.get(
        f"/public-galleries/{parent_id}/photos"
    ).json()["photos"] if item["id"] == str(restricted_id))
    assert bia_photo["selected"] is False
    assert bia_photo["favorited"] is False
    assert client.get(f"/public-galleries/{parent_id}/comments").json()["comments"] == []
    assert client.get("/library/cart").json()["quantity"] == 0
    assert client.post(
        f"/public-galleries/{parent_id}/photos/{restricted_id}/view"
    ).status_code == 200
    with SessionLocal() as db:
        assert {row.client_id for row in db.scalars(select(PhotoView).where(
            PhotoView.photo_asset_id == restricted_id
        ))} == {ana_id, bia_id}
    client.cookies.clear()
    authenticate_client(client, "+5511555592011")
    assert client.get("/library/cart").json()["quantity"] == 1
    assert client.get(f"/public-galleries/{parent_id}/comments").json()["comments"] == [
        {"id": comment.json()["id"], "photo_id": str(restricted_id), "body": "Foto escolhida"}
    ]
    with SessionLocal() as db:
        grant = db.scalar(select(FolderClientGrant).where(
            FolderClientGrant.client_id == ana_id,
            FolderClientGrant.folder_id == restricted_folder_id,
        ))
        db.delete(grant)
        db.commit()
    assert client.get(
        f"/public-galleries/{parent_id}/photos/{restricted_id}/preview"
    ).status_code == 404
    assert client.delete(
        f"/public-galleries/{parent_id}/photos/{restricted_id}/selection"
    ).status_code == 404
    assert client.delete(
        f"/public-galleries/{parent_id}/photos/{restricted_id}/favorite"
    ).status_code == 404
    assert client.get(f"/public-galleries/{parent_id}/comments").json()["comments"] == []
    with SessionLocal() as db:
        assert db.scalar(select(PhotoSelection.id).where(
            PhotoSelection.parent_gallery_id == parent_id,
            PhotoSelection.photo_asset_id == restricted_id,
        )) is not None
    client.cookies.clear()
    authenticate_client(client, "+5511555592013")
    assert client.get(f"/public-galleries/{parent_id}/comments").json()["comments"] == []


def test_revoking_restricted_folder_clears_only_pending_selection(
    client: TestClient,
) -> None:
    with SessionLocal() as db:
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Galeria com pasta compartilhada")
        ana = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Ana", phone_e164="+5511555592051")
        bia = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Bia", phone_e164="+5511555592052")
        db.add_all([parent, ana, bia])
        db.flush()
        folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, name="Retratos",
                             audience_scope="selected", status="released")
        db.add(folder)
        db.flush()
        photo = PhotoAsset(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, folder_id=folder.id,
                           filename="retrato.jpg", storage_key="synthetic/retrato.jpg")
        db.add(photo)
        for person in (ana, bia):
            db.add(ParentGalleryRegistration(tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id, client_id=person.id, status="active"
            ))
            db.add(GalleryClientState(tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id, client_id=person.id, status="active"
            ))
        db.flush()
        for person in (ana, bia):
            db.add(FolderClientGrant(tenant_id=FIXTURE_TENANT_ID,
                folder_id=folder.id, parent_gallery_id=parent.id, client_id=person.id
            ))
        db.commit()
        parent_id, folder_id, photo_id = parent.id, folder.id, photo.id
        ana_id, bia_id = ana.id, bia.id
    with SessionLocal() as db:
        assert select_canonical_photo(
            db, parent_gallery_id=parent_id, client_id=ana_id, photo_id=photo_id
        ).quantity == 1
        assert select_canonical_photo(
            db, parent_gallery_id=parent_id, client_id=bia_id, photo_id=photo_id
        ).quantity == 1
        db.commit()
    authenticate_admin(client)
    revoked = client.delete(
        f"/admin/parent-galleries/{parent_id}/folders/{folder_id}/clients/{ana_id}"
    )
    assert revoked.status_code == 204, revoked.text
    with SessionLocal() as db:
        remaining = list(db.scalars(select(PhotoSelection.client_id).where(
            PhotoSelection.photo_asset_id == photo_id
        )))
        assert remaining == [bia_id]
    client.cookies.clear()
    authenticate_client(client, "+5511555592051")
    assert client.get("/library/cart").json()["quantity"] == 0
    client.cookies.clear()
    authenticate_client(client, "+5511555592052")
    assert client.get("/library/cart").json()["quantity"] == 1


def test_canonical_admin_access_block_is_individual(client: TestClient) -> None:
    with SessionLocal() as db:
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Galeria compartilhada")
        people = [
            Client(tenant_id=FIXTURE_TENANT_ID, full_name="Ana", phone_e164="+5511555592041"),
            Client(tenant_id=FIXTURE_TENANT_ID, full_name="Bia", phone_e164="+5511555592042"),
        ]
        db.add_all([parent, *people])
        db.flush()
        deadline = now() + timedelta(days=7)
        for person in people:
            db.add(ParentGalleryRegistration(tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id, client_id=person.id, status="active"
            ))
            db.add(GalleryClientState(tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id, client_id=person.id,
                status="active", selection_expires_at=deadline,
            ))
        db.commit()
        parent_id, ana_id, bia_id = parent.id, people[0].id, people[1].id
    authenticate_admin(client)
    access = f"/admin/parent-galleries/{parent_id}/clients/{ana_id}/access"
    blocked = client.patch(access, json={"status": "blocked"})
    assert blocked.status_code == 200, blocked.text
    assert blocked.json() == {"status": "blocked"}
    assert client.patch(access, json={"status": "blocked"}).status_code == 200
    client.cookies.clear()
    authenticate_client(client, "+5511555592041")
    assert client.get(f"/public-galleries/{parent_id}/photos").status_code == 403
    client.cookies.clear()
    authenticate_client(client, "+5511555592042")
    assert client.get(f"/public-galleries/{parent_id}/photos").status_code == 200
    with SessionLocal() as db:
        ana = db.scalar(select(GalleryClientState).where(
            GalleryClientState.parent_gallery_id == parent_id,
            GalleryClientState.client_id == ana_id,
        ))
        bia = db.scalar(select(GalleryClientState).where(
            GalleryClientState.parent_gallery_id == parent_id,
            GalleryClientState.client_id == bia_id,
        ))
        assert ana.status == "blocked" and bia.status == "active"
        assert ana.selection_expires_at == bia.selection_expires_at
    client.cookies.clear()
    authenticate_admin(client)
    assert client.patch(access, json={"status": "active"}).json() == {"status": "active"}
    client.cookies.clear()
    authenticate_client(client, "+5511555592041")
    assert client.get(f"/public-galleries/{parent_id}/photos").status_code == 200


def test_restricted_folder_upload_uses_one_jpeg_pipeline_for_two_clients(
    client: TestClient, tmp_path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MEDIA_SOURCE_ROOT", str(tmp_path / "source"))
    monkeypatch.setenv("MEDIA_DERIVATIVES_ROOT", str(tmp_path / "derivatives"))
    authenticate_admin(client)
    parent_id = UUID(client.post(
        "/admin/parent-galleries", json={"name": "Acervo compartilhado"}
    ).json()["id"])
    recipients = []
    for name, phone in (("Ana Cliente", "+5511999955001"), ("Bia Cliente", "+5511999955002")):
        recipient_id = UUID(client.post(
            "/admin/clients", json={"full_name": name, "phone_e164": phone}
        ).json()["id"])
        assert client.put(
            f"/admin/parent-galleries/{parent_id}/clients/{recipient_id}"
        ).status_code == 200
        recipients.append((recipient_id, phone))
    folder_response = client.post(
        f"/admin/parent-galleries/{parent_id}/clients/{recipients[0][0]}/folders",
        json={"name": "Retratos exclusivos", "access_duration_days": 7},
    )
    assert folder_response.status_code == 201, folder_response.text
    folder_id = UUID(folder_response.json()["id"])
    empty_folders = client.get(
        f"/admin/parent-galleries/{parent_id}/clients/{recipients[0][0]}/folders"
    )
    assert empty_folders.status_code == 200, empty_folders.text
    assert empty_folders.json()["folders"][0]["preview_url"] is None
    with SessionLocal() as db:
        db.add(GalleryClientState(tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent_id, client_id=recipients[1][0], status="active",
        ))
        db.flush()
        db.add(FolderClientGrant(tenant_id=FIXTURE_TENANT_ID,
            folder_id=folder_id, parent_gallery_id=parent_id,
            client_id=recipients[1][0],
        ))
        db.commit()
    assert client.post(
        f"/admin/parent-galleries/{parent_id}/folders/{folder_id}/clients/{recipients[1][0]}"
    ).status_code == 201
    third_id = UUID(client.post(
        "/admin/clients", json={"full_name": "Terceira Cliente", "phone_e164": "+5511999955003"}
    ).json()["id"])
    assert client.put(
        f"/admin/parent-galleries/{parent_id}/clients/{third_id}"
    ).status_code == 200
    assert client.post(
        f"/admin/parent-galleries/{parent_id}/folders/{folder_id}/clients/{third_id}"
    ).status_code == 409
    photo_response = register_legacy_photo(client,
        f"/admin/photo-folders/{folder_id}/photos",
        json={"filename": "retrato.jpg", "storage_key": "synthetic/retrato.jpg"},
    )
    assert photo_response.status_code == 201, photo_response.text
    photo_id = UUID(photo_response.json()["id"])
    image = BytesIO()
    Image.new("RGB", (40, 30), color=(100, 70, 40)).save(image, format="JPEG")
    uploaded = client.put(
        f"/admin/photo-assets/{photo_id}/source", content=image.getvalue(),
        headers={"content-type": "image/jpeg"},
    )
    assert uploaded.status_code == 202, uploaded.text
    with SessionLocal() as db:
        generate_derivatives(db, db.get(PhotoAsset, photo_id))
        db.commit()
    listed_folders = client.get(
        f"/admin/parent-galleries/{parent_id}/clients/{recipients[0][0]}/folders"
    )
    assert listed_folders.status_code == 200, listed_folders.text
    assert listed_folders.json()["folders"][0]["preview_url"] == (
        f"/admin/photo-assets/{photo_id}/watermarked-preview"
    )
    published = client.post(f"/admin/photo-folders/{folder_id}/publish", json={})
    assert published.status_code == 200, published.text
    assert published.json()["available_count"] == 1
    with SessionLocal() as db:
        assert db.scalar(select(func.count(PhotoFolder.id)).where(
            PhotoFolder.parent_gallery_id == parent_id
        )) == 1
        assert db.scalar(select(func.count(PhotoAsset.id)).where(
            PhotoAsset.parent_gallery_id == parent_id
        )) == 1
        assert db.scalar(select(func.count(DerivedGallery.id))) == 0
        assert {row.variant for row in db.scalars(select(MediaDerivative).where(
            MediaDerivative.photo_asset_id == photo_id
        ))} >= {"admin_preview", "client_preview"}
    for _, phone in recipients:
        client.cookies.clear()
        authenticate_client(client, phone)
        listing = client.get(f"/public-galleries/{parent_id}/photos")
        assert listing.status_code == 200
        assert {row["id"] for row in listing.json()["photos"]} == {str(photo_id)}
        assert client.get(
            f"/public-galleries/{parent_id}/photos/{photo_id}/preview"
        ).status_code == 200


def test_canonical_first_selection_does_not_inherit_gallery_deadline(
    client: TestClient,
) -> None:
    with SessionLocal() as db:
        person = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente canônica", phone_e164="+5511555592030")
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Galeria canônica", selection_duration_days=14)
        db.add_all([person, parent])
        db.flush()
        db.add(ParentGalleryRegistration(tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id, client_id=person.id, status="active"
        ))
        folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, name="Coleção",
                             audience_scope="all", status="released")
        db.add(folder)
        db.flush()
        photo = PhotoAsset(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, folder_id=folder.id,
                           filename="synthetic.jpg", storage_key="canonical/synthetic.jpg")
        db.add(photo)
        db.commit()
        parent_id, client_id, photo_id = parent.id, person.id, photo.id
    with SessionLocal() as db:
        first = select_canonical_photo(
            db, parent_gallery_id=parent_id, client_id=client_id, photo_id=photo_id
        )
        db.commit()
        assert first.state_created is True
        assert first.selection_created is True
        assert first.quantity == 1
        assert first.state.selection_expires_at is None
    authenticate_client(client, "+5511555592030")
    assert client.get(f"/public-galleries/{parent_id}/photos").json()["photos"][0]["selected"] is True
    with SessionLocal() as db:
        repeated = select_canonical_photo(
            db, parent_gallery_id=parent_id, client_id=client_id, photo_id=photo_id
        )
        assert repeated.state_created is False
        assert repeated.selection_created is False
        assert repeated.quantity == 1
        assert db.scalar(select(DerivedGallery)) is None
        selection = db.scalar(select(PhotoSelection))
        assert selection.parent_gallery_id == parent_id
        assert selection.derived_gallery_id is None
        removed = unselect_canonical_photo(
            db, parent_gallery_id=parent_id, client_id=client_id, photo_id=photo_id
        )
        assert removed.selection_removed is True
        assert removed.quantity == 0
        assert unselect_canonical_photo(
            db, parent_gallery_id=parent_id, client_id=client_id, photo_id=photo_id
        ).selection_removed is False
        assert db.scalar(select(GalleryClientState)) is not None


def test_canonical_selection_start_tracks_each_new_cart(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with SessionLocal() as db:
        person = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente horário exato", phone_e164="+5511555592099")
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Galeria horário exato")
        db.add_all([person, parent])
        db.flush()
        db.add(ParentGalleryRegistration(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            client_id=person.id,
            status="active",
        ))
        folder = PhotoFolder(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            name="Seleção",
            audience_scope="all",
            status="released",
        )
        db.add(folder)
        db.flush()
        first_photo = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            folder_id=folder.id,
            filename="primeira.jpg",
            storage_key="selection-start/first.jpg",
        )
        second_photo = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            folder_id=folder.id,
            filename="segunda.jpg",
            storage_key="selection-start/second.jpg",
        )
        db.add_all([first_photo, second_photo])
        db.commit()
        parent_id, client_id = parent.id, person.id
        first_photo_id, second_photo_id = first_photo.id, second_photo.id

    start_one = datetime(2026, 11, 5, 12, 0, tzinfo=UTC)
    start_two = datetime(2026, 11, 5, 13, 30, tzinfo=UTC)
    timestamps = iter([start_one, start_two])
    monkeypatch.setattr("app.canonical_selection.now", lambda: next(timestamps))

    with SessionLocal() as db:
        first = select_canonical_photo(
            db, parent_gallery_id=parent_id, client_id=client_id, photo_id=first_photo_id
        )
        db.commit()
        assert first.state.selection_started_at == start_one

        second = select_canonical_photo(
            db, parent_gallery_id=parent_id, client_id=client_id, photo_id=second_photo_id
        )
        db.commit()
        assert second.state.selection_started_at == start_one

        removed = unselect_canonical_photo(
            db, parent_gallery_id=parent_id, client_id=client_id, photo_id=first_photo_id
        )
        db.commit()
        assert removed.quantity == 1
        state = db.scalar(select(GalleryClientState).where(
            GalleryClientState.parent_gallery_id == parent_id,
            GalleryClientState.client_id == client_id,
        ))
        assert state is not None
        assert state.selection_started_at == start_one

        emptied = unselect_canonical_photo(
            db, parent_gallery_id=parent_id, client_id=client_id, photo_id=second_photo_id
        )
        db.commit()
        assert emptied.quantity == 0

        restarted = select_canonical_photo(
            db, parent_gallery_id=parent_id, client_id=client_id, photo_id=first_photo_id
        )
        db.commit()
        assert restarted.state.selection_started_at == start_two


def test_first_selection_does_not_inherit_gallery_deadline_for_precreated_client_state(
    client: TestClient,
) -> None:
    with SessionLocal() as db:
        person = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente com pasta atribuída", phone_e164="+5511555592031")
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Galeria com prazo", selection_duration_days=14)
        db.add_all([person, parent])
        db.flush()
        db.add(ParentGalleryRegistration(tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id, client_id=person.id, status="active"
        ))
        state = GalleryClientState(tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id, client_id=person.id, status="active"
        )
        db.add(state)
        folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, name="Exclusiva",
                             audience_scope="selected", status="released")
        db.add(folder)
        db.flush()
        db.add(FolderClientGrant(tenant_id=FIXTURE_TENANT_ID,
            folder_id=folder.id, parent_gallery_id=parent.id, client_id=person.id
        ))
        photo = PhotoAsset(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, folder_id=folder.id,
                           filename="synthetic.jpg", storage_key="canonical/restricted.jpg")
        db.add(photo)
        db.commit()
        parent_id, client_id, photo_id = parent.id, person.id, photo.id
    with SessionLocal() as db:
        first = select_canonical_photo(
            db, parent_gallery_id=parent_id, client_id=client_id, photo_id=photo_id
        )
        assert first.state_created is False
        assert first.selection_created is True
        assert first.state.selection_expires_at is None
        db.commit()
    with SessionLocal() as db:
        repeated = select_canonical_photo(
            db, parent_gallery_id=parent_id, client_id=client_id, photo_id=photo_id
        )
        assert repeated.state.selection_expires_at is None
        assert db.scalar(select(DerivedGallery.id)) is None


@pytest.mark.parametrize("private", [False, True])
@pytest.mark.parametrize("released", [False, True])
def test_delete_content_folder_cleans_only_its_photos(client, tmp_path, monkeypatch, private, released):
    monkeypatch.setenv("MEDIA_SOURCE_ROOT", str(tmp_path / "source"))
    monkeypatch.setenv("MEDIA_DERIVATIVES_ROOT", str(tmp_path / "derivatives"))
    monkeypatch.setenv("MEDIA_HISTORY_ROOT", str(tmp_path / "history"))
    authenticate_admin(client)
    with SessionLocal() as db:
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Evento de exclusão")
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Cliente", phone_e164="+5511998765432")
        db.add_all([parent, owner]); db.flush()
        gallery = DerivedGallery(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, client_id=owner.id, name="Privada")
        db.add(gallery); db.flush()
        folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, derived_gallery_id=gallery.id if private else None,
                             name="Remover", status="released" if released else "preparing")
        other = PhotoFolder(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, name="Preservar", position=2)
        db.add_all([folder, other]); db.flush()
        photos = [PhotoAsset(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, derived_gallery_id=folder.derived_gallery_id,
                             folder_id=folder.id, filename=f"{i}.jpg", storage_key=f"remove/{i}.jpg") for i in range(2)]
        survivor = PhotoAsset(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, folder_id=other.id, filename="keep.jpg", storage_key="keep.jpg")
        db.add_all([*photos, survivor]); db.flush()
        for photo in photos:
            db.add(MediaJob(tenant_id=FIXTURE_TENANT_ID, photo_asset_id=photo.id, status="queued"))
            db.add(MediaDerivative(tenant_id=FIXTURE_TENANT_ID, photo_asset_id=photo.id, variant="client_preview", relative_path=f"{photo.id}/client_preview.jpg", status="ready", width=10, height=10))
            db.add(DerivedGalleryPhoto(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=gallery.id, photo_asset_id=photo.id))
            source = tmp_path / "source" / photo.storage_key
            source.parent.mkdir(parents=True, exist_ok=True); source.write_bytes(b"synthetic")
            preview = tmp_path / "derivatives" / str(photo.id) / "client_preview.jpg"
            preview.parent.mkdir(parents=True, exist_ok=True); preview.write_bytes(b"preview")
        if not private:
            parent.cover_photo_id = photos[0].id
            if released:
                order = SaleOrder(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=gallery.id, client_id=owner.id,
                                  payment_status="confirmed", total_cents=1000, confirmed_at=now())
                db.add(order); db.flush()
                db.add(SaleOrderItem(tenant_id=FIXTURE_TENANT_ID, sale_order_id=order.id, photo_asset_id=photos[0].id,
                                    filename_snapshot=photos[0].filename, unit_price_cents=1000))
        else:
            parent.lifecycle_status = "deleted"
        db.commit()
        folder_id, other_id, photo_ids, survivor_id, parent_id = folder.id, other.id, [p.id for p in photos], survivor.id, parent.id
    response = client.delete(f"/admin/photo-folders/{folder_id}")
    assert response.status_code == 204, response.text
    with SessionLocal() as db:
        assert db.get(PhotoFolder, folder_id) is None
        assert all(db.get(PhotoAsset, identifier) is None for identifier in photo_ids)
        assert db.get(PhotoFolder, other_id) is not None
        assert db.get(PhotoAsset, survivor_id) is not None
        assert db.get(ParentGallery, parent_id).cover_photo_id is None
        assert db.scalar(select(MediaJob)) is None
        assert db.scalar(select(DerivedGalleryPhoto)) is None
        assert db.scalar(select(AuditEvent).where(AuditEvent.event == "photo_folder.deleted")) is not None
    assert not any((tmp_path / "source" / "remove").glob("*.jpg"))
    assert not any((tmp_path / "derivatives").rglob("*.jpg"))
    if not private and released:
        from app.auth import CommercialHistoryMedia
        with SessionLocal() as db:
            item = db.scalar(select(SaleOrderItem))
            assert item.photo_asset_id is None
            assert db.scalar(select(SaleOrder)).payment_status == "confirmed"
            manifest = db.scalar(select(CommercialHistoryMedia))
            assert manifest is None or manifest.status == "purged"
            assert not any((tmp_path / "history").rglob("*.jpg"))
    assert client.delete(f"/admin/photo-folders/{folder_id}").status_code == 404


def test_folder_deletion_preserves_pending_and_reported_payments(client, monkeypatch, tmp_path):
    monkeypatch.setenv("MEDIA_SOURCE_ROOT", str(tmp_path))
    authenticate_admin(client)
    parent_id = UUID(client.post("/admin/parent-galleries", json={"name": "Bloqueio integral"}).json()["id"])
    folder_id, first = create_folder_photo(client, parent_id, storage_key="first.jpg")
    second = UUID(register_legacy_photo(client, f"/admin/photo-folders/{folder_id}/photos", json={"filename": "second.jpg", "storage_key": "second.jpg"}).json()["id"])
    (tmp_path / "first.jpg").write_bytes(b"preserve")
    with SessionLocal() as db:
        owner = Client(tenant_id=FIXTURE_TENANT_ID, full_name="Revisão", phone_e164="+5511987654321")
        db.add(owner); db.flush()
        gallery = DerivedGallery(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent_id, client_id=owner.id, name="Privada")
        db.add(gallery); db.flush()
        # Ordenação faz a primeira compra ser preparada antes de encontrar o bloqueio.
        for index, photo_id in enumerate(sorted([first, second])):
            order = SaleOrder(tenant_id=FIXTURE_TENANT_ID, derived_gallery_id=gallery.id, client_id=owner.id,
                              payment_status="pending", total_cents=1000)
            db.add(order); db.flush()
            db.add(SaleOrderItem(tenant_id=FIXTURE_TENANT_ID, sale_order_id=order.id, photo_asset_id=photo_id,
                                filename_snapshot="synthetic.jpg", unit_price_cents=1000))
            if index == 1:
                db.add(PaymentCommunication(tenant_id=FIXTURE_TENANT_ID, sale_order_id=order.id, client_id=owner.id,
                                           idempotency_key="folder-review"))
        db.commit()
    response = client.delete(f"/admin/photo-folders/{folder_id}")
    assert response.status_code == 204, response.text
    with SessionLocal() as db:
        assert db.get(PhotoFolder, folder_id) is None
        assert db.get(PhotoAsset, first) is None
        assert db.get(PhotoAsset, second) is None
        assert all(order.payment_status == "pending" for order in db.scalars(select(SaleOrder)))
        assert db.scalar(select(PaymentCommunication)).status == "pending_review"
        assert db.scalar(select(AuditEvent).where(AuditEvent.event == "photo_folder.deleted")) is not None
    assert not (tmp_path / "first.jpg").exists()



@pytest.mark.parametrize("status", ["preparing", "released"])
def test_delete_empty_folder(client, status):
    authenticate_admin(client)
    with SessionLocal() as db:
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Pasta vazia")
        db.add(parent); db.flush()
        folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, name="Vazia", status=status)
        db.add(folder); db.commit(); folder_id = folder.id
    assert client.delete(f"/admin/photo-folders/{folder_id}").status_code == 204
    with SessionLocal() as db:
        assert db.get(PhotoFolder, folder_id) is None


def test_folder_deletion_requires_admin_and_rejects_cover_assets(client):
    authenticate_admin(client)
    with SessionLocal() as db:
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Capa")
        db.add(parent); db.flush()
        folder = PhotoFolder(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id, name="Capa", purpose="cover_assets")
        db.add(folder); db.flush()
        photo = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            folder_id=folder.id,
            filename="capa.jpg",
            storage_key="cover-assets/capa.jpg",
        )
        db.add(photo); db.commit(); folder_id, photo_id = folder.id, photo.id
    assert client.delete(f"/admin/photo-folders/{folder_id}").status_code == 404
    assert client.delete(f"/admin/photo-folders/{folder_id}/photos/{photo_id}").status_code == 404
    with SessionLocal() as db:
        assert db.get(PhotoAsset, photo_id) is not None
    client.cookies.clear()
    assert client.delete(f"/admin/photo-folders/{folder_id}").status_code in {401, 403}



def test_folder_deletion_removes_temporary_highres_analysis(client, monkeypatch, tmp_path):
    from app.auth import PhotoAnalysis

    monkeypatch.setenv("MEDIA_SOURCE_ROOT", str(tmp_path))
    authenticate_admin(client)
    parent_id = UUID(client.post("/admin/parent-galleries", json={"name": "High-res temporário"}).json()["id"])
    folder_id, photo_id = create_folder_photo(client, parent_id, storage_key="highres.jpg")
    (tmp_path / "highres.jpg").write_bytes(b"synthetic")
    with SessionLocal() as db:
        db.add(PhotoAnalysis(tenant_id=FIXTURE_TENANT_ID, photo_asset_id=photo_id, source_fingerprint="a" * 64,
                             source_bytes=9, width=4000, height=3000,
                             expires_at=now() + timedelta(hours=1)))
        db.commit()
    assert client.delete(f"/admin/photo-folders/{folder_id}").status_code == 204
    with SessionLocal() as db:
        assert db.get(PhotoAnalysis, photo_id) is None
        assert db.get(PhotoAsset, photo_id) is None
    assert not (tmp_path / "highres.jpg").exists()


def test_admin_payment_dashboard_searches_phone_and_exact_client_without_exposing_phone(
    client: TestClient,
):
    reference = now()
    with SessionLocal() as db:
        target = Client(
            tenant_id=FIXTURE_TENANT_ID,
            full_name="Marta Telefone",
            phone_e164="+5511998765432",
        )
        other = Client(
            tenant_id=FIXTURE_TENANT_ID,
            full_name="Maria Outra",
            phone_e164="+5511888123456",
        )
        parent = ParentGallery(
            tenant_id=FIXTURE_TENANT_ID,
            name="Evento de busca por cliente",
        )
        db.add_all([target, other, parent])
        db.flush()
        target_gallery = DerivedGallery(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            client_id=target.id,
            name="Marta privada",
        )
        other_gallery = DerivedGallery(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            client_id=other.id,
            name="Maria privada",
        )
        db.add_all([target_gallery, other_gallery])
        db.flush()
        folder = PhotoFolder(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            name="Fotos",
        )
        db.add(folder)
        db.flush()
        photo = PhotoAsset(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            folder_id=folder.id,
            filename="selecionada.jpg",
            storage_key="payment-search/selecionada.jpg",
        )
        db.add(photo)
        db.flush()
        db.add_all(
            [
                PhotoSelection(
                    tenant_id=FIXTURE_TENANT_ID,
                    derived_gallery_id=target_gallery.id,
                    photo_asset_id=photo.id,
                    client_id=target.id,
                    created_at=reference,
                ),
                SaleOrder(
                    tenant_id=FIXTURE_TENANT_ID,
                    derived_gallery_id=target_gallery.id,
                    client_id=target.id,
                    payment_status="pending",
                    total_cents=1200,
                    created_at=reference,
                ),
                SaleOrder(
                    tenant_id=FIXTURE_TENANT_ID,
                    derived_gallery_id=other_gallery.id,
                    client_id=other.id,
                    payment_status="pending",
                    total_cents=900,
                    created_at=reference,
                ),
            ]
        )
        db.commit()
        target_id = target.id

    authenticate_admin(client)
    phone_search = client.get(
        "/admin/payment-communications", params={"query": "998765432"}
    )
    assert phone_search.status_code == 200
    phone_payload = phone_search.json()
    assert phone_payload["summary"]["orders"] == 1
    assert phone_payload["groups"][0]["client"]["name"] == "Marta Telefone"
    assert phone_payload["selections_without_order"][0]["client"]["name"] == "Marta Telefone"
    assert "+5511998765432" not in phone_search.text
    assert "998765432" not in phone_search.text

    exact_search = client.get(
        "/admin/payment-communications",
        params={"query": "Maria", "client_id": str(target_id)},
    )
    assert exact_search.status_code == 200
    exact_payload = exact_search.json()
    assert exact_payload["summary"]["orders"] == 1
    assert exact_payload["groups"][0]["client"]["name"] == "Marta Telefone"
    assert exact_payload["selections_without_order"][0]["client"]["name"] == "Marta Telefone"


def test_payment_dashboard_limits_purchase_interactions_to_client_photo_and_snapshot_scope(
    client: TestClient,
):
    reference = now()
    with SessionLocal() as db:
        target = Client(
            tenant_id=FIXTURE_TENANT_ID,
            full_name="Cliente com comentário",
            phone_e164="+5511998765001",
        )
        other = Client(
            tenant_id=FIXTURE_TENANT_ID,
            full_name="Outra cliente com comentário",
            phone_e164="+5511998765002",
        )
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Galeria do dashboard")
        db.add_all([target, other, parent])
        db.flush()
        target_gallery = DerivedGallery(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            client_id=target.id,
            name="Galeria privada da cliente",
        )
        other_gallery = DerivedGallery(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            client_id=other.id,
            name="Outra galeria privada",
        )
        db.add_all([target_gallery, other_gallery])
        db.flush()
        folder = PhotoFolder(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            name="Fotos compradas",
            status="released",
        )
        db.add(folder)
        db.flush()
        photos = [
            PhotoAsset(
                tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id,
                folder_id=folder.id,
                filename=f"foto-{index}.jpg",
                storage_key=f"payment-interactions/foto-{index}.jpg",
            )
            for index in (1, 2)
        ]
        db.add_all(photos)
        db.flush()
        order = SaleOrder(
            tenant_id=FIXTURE_TENANT_ID,
            derived_gallery_id=target_gallery.id,
            derived_gallery_id_snapshot=target_gallery.id,
            derived_gallery_name_snapshot=target_gallery.name,
            parent_gallery_id_snapshot=parent.id,
            parent_gallery_name_snapshot=parent.name,
            client_id=target.id,
            payment_status="pending",
            total_cents=1400,
            created_at=reference,
        )
        db.add(order)
        db.flush()
        order_items = [
            SaleOrderItem(
                tenant_id=FIXTURE_TENANT_ID,
                sale_order_id=order.id,
                photo_asset_id=photo.id,
                filename_snapshot=photo.filename,
                unit_price_cents=700,
            )
            for photo in photos
        ]
        db.add_all(order_items)
        long_comment = "C" * 70
        db.add_all([
            PhotoComment(
                tenant_id=FIXTURE_TENANT_ID,
                derived_gallery_id=target_gallery.id,
                photo_asset_id=photos[0].id,
                client_id=target.id,
                body="Comentário antigo",
                created_at=reference - timedelta(seconds=1),
            ),
            PhotoComment(
                tenant_id=FIXTURE_TENANT_ID,
                derived_gallery_id=target_gallery.id,
                photo_asset_id=photos[0].id,
                client_id=target.id,
                body=long_comment,
                created_at=reference,
            ),
            PhotoComment(
                tenant_id=FIXTURE_TENANT_ID,
                derived_gallery_id=target_gallery.id,
                photo_asset_id=photos[0].id,
                client_id=target.id,
                body="Comentário removido",
                created_at=reference + timedelta(seconds=1),
                removed_at=reference,
            ),
            PhotoComment(
                tenant_id=FIXTURE_TENANT_ID,
                derived_gallery_id=target_gallery.id,
                photo_asset_id=photos[0].id,
                client_id=other.id,
                body="Comentário de outra cliente",
            ),
            PhotoComment(
                tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id,
                photo_asset_id=photos[0].id,
                client_id=target.id,
                body="Comentário de outro escopo",
            ),
            PhotoComment(
                tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id,
                photo_asset_id=photos[1].id,
                client_id=target.id,
                body="Comentário de outra foto",
            ),
            PhotoFavorite(
                tenant_id=FIXTURE_TENANT_ID,
                derived_gallery_id=target_gallery.id,
                photo_asset_id=photos[0].id,
                client_id=target.id,
            ),
            PhotoFavorite(
                tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id,
                photo_asset_id=photos[1].id,
                client_id=target.id,
            ),
            PhotoFavorite(
                tenant_id=FIXTURE_TENANT_ID,
                derived_gallery_id=other_gallery.id,
                photo_asset_id=photos[0].id,
                client_id=target.id,
            ),
        ])
        db.commit()
        target_id = target.id

    authenticate_admin(client)
    response = client.get("/admin/payment-communications", params={"client_id": str(target_id)})
    assert response.status_code == 200
    items = response.json()["groups"][0]["orders"][0]["folders"][0]["items"]
    items_by_name = {item["name"]: item for item in items}
    annotated = items_by_name["foto-1.jpg"]
    unrelated = items_by_name["foto-2.jpg"]
    assert annotated["comment_preview"] == "C" * 49 + "…"
    assert len(annotated["comment_preview"]) == 50
    assert annotated["favorited"] is True
    assert unrelated["comment_preview"] is None
    assert unrelated["favorited"] is False


def test_archived_private_folder_reopening_requires_cold_media_restore(client: TestClient):
    with SessionLocal() as db:
        owner = Client(
            tenant_id=FIXTURE_TENANT_ID,
            full_name="Cliente com mídia arquivada",
            phone_e164="+5511555592014",
        )
        db.add(owner)
        db.commit()
        owner_phone = owner.phone_e164

    gallery_id, _photo_id = create_gallery_for_client(client, owner)
    authenticate_admin(client)
    folder_response = client.post(
        f"/admin/derived-galleries/{gallery_id}/folders",
        json={"name": "Pasta fria", "access_duration_days": 7},
    )
    assert folder_response.status_code == 201
    folder_id = UUID(folder_response.json()["id"])
    with SessionLocal() as db:
        folder = db.get(PhotoFolder, folder_id)
        folder.status = "released"
        folder.released_at = now() - timedelta(days=9)
        folder.access_expires_at = now() - timedelta(days=2)
        db.commit()

    client.cookies.clear()
    authenticate_client(client, owner_phone)
    requested = client.post(
        f"/gallery/{gallery_id}/reopening-requests",
        json={"folder_id": str(folder_id), "idempotency_key": "archived-reopen-flow-0001"},
    )
    assert requested.status_code == 201, requested.text
    request_id = UUID(requested.json()["id"])
    with SessionLocal() as db:
        db.add(MediaArchiveCycle(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=db.get(DerivedGallery, gallery_id).parent_gallery_id,
            folder_id=folder_id,
            cycle_number=1,
            state="archived",
        ))
        db.commit()

    client.cookies.clear()
    authenticate_admin(client)
    blocked = client.post(
        f"/admin/gallery-reopening-requests/{request_id}/decision",
        json={"decision": "approved", "access_duration_days": 7},
    )
    assert blocked.status_code == 409
    assert "mídia já está arquivada" in blocked.json()["detail"]
    with SessionLocal() as db:
        assert db.get(GalleryReopeningRequest, request_id).status == "pending"
        expiry = db.get(PhotoFolder, folder_id).access_expires_at
        assert expiry.replace(tzinfo=UTC) < now()


def test_private_folder_reopening_is_individual_and_archive_waits_for_latest_grant():
    set_test_global_pix()
    with SessionLocal() as db:
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Reabertura por pasta")
        clients = [
            Client(tenant_id=FIXTURE_TENANT_ID, full_name=name, phone_e164=phone)
            for name, phone in (
                ("Cliente A", "+5511555592011"),
                ("Cliente B", "+5511555592012"),
                ("Cliente C", "+5511555592013"),
            )
        ]
        db.add_all([parent, *clients])
        db.flush()
        folder_expiry = now() - timedelta(days=2)
        folder = PhotoFolder(
            tenant_id=FIXTURE_TENANT_ID,
            parent_gallery_id=parent.id,
            name="Seleção privada",
            status="released",
            audience_scope="selected",
            access_duration_days=7,
            access_expires_at=folder_expiry,
        )
        db.add(folder)
        db.flush()
        for client in clients:
            db.add(GalleryClientState(
                tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id,
                client_id=client.id,
                status="active",
            ))
        db.flush()

        first_until = now() + timedelta(days=3)
        latest_until = now() + timedelta(days=5)
        for client, approved_until, key, duration in (
            (clients[0], first_until, "private-folder-reopen-a", 3),
            (clients[1], latest_until, "private-folder-reopen-b", 5),
        ):
            db.add(GalleryReopeningRequest(
                tenant_id=FIXTURE_TENANT_ID,
                parent_gallery_id=parent.id,
                photo_folder_id=folder.id,
                requested_by_client_id=client.id,
                idempotency_key=key,
                status="approved",
                approved_until=approved_until,
                approved_duration_days=duration,
            ))
        db.flush()

        assert folder_effective_expiry(db, folder, client_id=clients[0].id) == first_until
        assert folder_effective_expiry(db, folder, client_id=clients[1].id) == latest_until
        assert folder_effective_expiry(db, folder, client_id=clients[2].id) == folder_expiry
        assert folder_effective_expiries_by_id(
            db, folder_ids={folder.id}, tenant_id=FIXTURE_TENANT_ID, client_id=clients[0].id,
        )[folder.id] == first_until
        assert folder_effective_expiries_by_id(
            db, folder_ids={folder.id}, tenant_id=FIXTURE_TENANT_ID, client_id=clients[1].id,
        )[folder.id] == latest_until
        assert folder_effective_expiries_by_id(
            db, folder_ids={folder.id}, tenant_id=FIXTURE_TENANT_ID, client_id=clients[2].id,
        )[folder.id] == folder_expiry
        assert folder_media_access_by_id(
            db, folder_ids={folder.id}, tenant_id=FIXTURE_TENANT_ID, client_id=clients[0].id,
        )[folder.id] == ("available", first_until)
        assert folder_media_access_by_id(
            db, folder_ids={folder.id}, tenant_id=FIXTURE_TENANT_ID, client_id=clients[1].id,
        )[folder.id] == ("available", latest_until)
        assert folder_media_access_by_id(
            db, folder_ids={folder.id}, tenant_id=FIXTURE_TENANT_ID, client_id=clients[2].id,
        )[folder.id] == ("available", folder_expiry)
        assert folder_archive_eligible_at(db, folder) == latest_until + timedelta(days=30)
        assert db.scalar(select(PhotoFolder.id).where(
            PhotoFolder.id == folder.id,
            folder_browsing_clause(clients[0].id),
        )) == folder.id
        assert db.scalar(select(PhotoFolder.id).where(
            PhotoFolder.id == folder.id,
            folder_browsing_clause(clients[1].id),
        )) == folder.id
        assert db.scalar(select(PhotoFolder.id).where(
            PhotoFolder.id == folder.id,
            folder_browsing_clause(clients[2].id),
        )) is None


def test_folder_checkout_grace_keeps_only_selections_created_before_expiry():
    expiry = now() - timedelta(days=4)
    folder = PhotoFolder(
        tenant_id=FIXTURE_TENANT_ID,
        parent_gallery_id=uuid4(),
        name="Pasta com janela de checkout",
        access_expires_at=expiry,
    )
    with SessionLocal() as db:
        assert folder_selection_checkout_allowed(
            db,
            folder,
            client_id=uuid4(),
            selected_at=expiry - timedelta(seconds=1),
        )
        assert not folder_selection_checkout_allowed(
            db,
            folder,
            client_id=uuid4(),
            selected_at=expiry + timedelta(seconds=1),
        )
        assert not folder_selection_checkout_allowed(
            db,
            folder,
            client_id=uuid4(),
            selected_at=expiry - timedelta(days=1),
            at=expiry + timedelta(days=30, seconds=1),
        )
        assert folder_selection_checkout_allowed(
            db,
            folder,
            client_id=uuid4(),
            selected_at=expiry - timedelta(days=1),
            existing_order_created_at=expiry + timedelta(days=29),
            at=expiry + timedelta(days=45),
        )
        assert not folder_selection_checkout_allowed(
            db,
            folder,
            client_id=uuid4(),
            selected_at=expiry - timedelta(days=1),
            existing_order_created_at=expiry + timedelta(days=30, seconds=1),
            at=expiry + timedelta(days=45),
        )


def test_folder_selected_preview_policy_preserves_active_and_grace_boundaries():
    expiry = now() + timedelta(days=1)
    assert folder_selected_media_preview_allowed(
        media_state="available",
        expiry=expiry,
        selected_at=None,
        at=expiry - timedelta(seconds=1),
    )
    assert folder_selected_media_preview_allowed(
        media_state="available",
        expiry=expiry,
        selected_at=None,
        at=expiry,
    )
    assert not folder_selected_media_preview_allowed(
        media_state="archived",
        expiry=expiry,
        selected_at=expiry - timedelta(days=1),
        at=expiry,
    )
    assert not folder_selected_media_preview_allowed(
        media_state="archiving",
        expiry=expiry,
        selected_at=expiry - timedelta(days=1),
        at=expiry - timedelta(seconds=1),
    )

    selected_at = expiry - timedelta(days=1)
    assert folder_selected_media_preview_allowed(
        media_state="available",
        expiry=expiry,
        selected_at=selected_at,
        at=expiry + timedelta(days=30),
    )
    assert not folder_selected_media_preview_allowed(
        media_state="available",
        expiry=expiry,
        selected_at=selected_at,
        at=expiry + timedelta(days=30, seconds=1),
    )
