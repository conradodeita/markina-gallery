import csv
from io import StringIO
from uuid import uuid4

import pytest

from app.auth import (
    MercadoPagoAccount,
    MercadoPagoPayment,
    ProviderPayment,
    SaleOrderItem,
    SessionLocal,
    Tenant,
)
from tests.test_payment_status_visual_groups import (  # noqa: F401
    FIXTURE_TENANT_ID,
    Client,
    DerivedGallery,
    ParentGallery,
    SaleOrder,
    admin_browser,
    clean_database,
)


@pytest.fixture
def mixed_methods(admin_browser):  # noqa: F811
    with SessionLocal() as db:
        parent = ParentGallery(tenant_id=FIXTURE_TENANT_ID, name="Evento sintético")
        account = MercadoPagoAccount(
            tenant_id=FIXTURE_TENANT_ID, seller_id="synthetic", public_key="synthetic",
            access_token_envelope={}, webhook_secret_envelope={}, test_account=False,
        )
        db.add_all([parent, account])
        db.flush()
        ids = {}
        for i, (provider, method) in enumerate([
            ("pix", "pix"), ("mercadopago", "pix"), ("mercadopago", "credit_card"),
        ]):
            client = Client(tenant_id=FIXTURE_TENANT_ID, full_name=f"Cliente {provider} {method}",
                            phone_e164=f"+55119999888{i:02d}")
            db.add(client)
            db.flush()
            gallery = DerivedGallery(tenant_id=FIXTURE_TENANT_ID, parent_gallery_id=parent.id,
                                     client_id=client.id, name=f"Privada {i}")
            db.add(gallery)
            db.flush()
            payment = None
            if provider == "mercadopago":
                payment = MercadoPagoPayment(
                    tenant_id=FIXTURE_TENANT_ID, client_id=client.id, account_id=account.id,
                    checkout_key=str(uuid4()), cart_revision=f"synthetic-{i}", total_cents=700,
                    method=method, state="pending",
                )
                db.add(payment)
                db.flush()
            order = SaleOrder(
                tenant_id=FIXTURE_TENANT_ID, client_id=client.id, derived_gallery_id=gallery.id,
                payment_status="pending", total_cents=700,
                mercadopago_payment_id=payment.id if payment else None,
            )
            db.add(order)
            db.flush()
            db.add(SaleOrderItem(tenant_id=FIXTURE_TENANT_ID, sale_order_id=order.id,
                                photo_asset_id_snapshot=uuid4(), filename_snapshot=f"{i}.jpg",
                                unit_price_cents=700))
            ids[(provider, method)] = str(order.id)
        db.commit()
    return ids


@pytest.mark.parametrize("own_history", [False, True])
@pytest.mark.parametrize("filters", [
    pytest.param({}, id="all-history"),
    pytest.param({"query": "sem-correspondencia"}, id="search"),
    pytest.param({"client_id": "00000000-0000-4000-8000-000000000991"}, id="client"),
    pytest.param({"parent_gallery_id": "00000000-0000-4000-8000-000000000992"}, id="gallery"),
    pytest.param({"created_from": "2100-01-01T00:00:00Z"}, id="future-period"),
    pytest.param({"created_to": "2000-01-01T00:00:00Z"}, id="past-period"),
    pytest.param({"financial_status": "reported"}, id="financial-status"),
    pytest.param({"payment_provider": "mercadopago"}, id="provider"),
])
def test_legacy_filter_availability_uses_only_own_history_independent_of_filters(
    admin_browser, own_history, filters,  # noqa: F811
):
    with SessionLocal() as db:
        tenant_id = FIXTURE_TENANT_ID if own_history else uuid4()
        if not own_history:
            db.add(Tenant(id=tenant_id, photographer_name="Outra conta sintética"))
            db.flush()
        client = Client(tenant_id=tenant_id, full_name="Histórico sintético", phone_e164="+5511999978881")
        parent = ParentGallery(tenant_id=tenant_id, name="Acervo sintético antigo")
        db.add_all([client, parent])
        db.flush()
        gallery = DerivedGallery(tenant_id=tenant_id, parent_gallery_id=parent.id, client_id=client.id, name="Legado")
        payment = ProviderPayment(tenant_id=tenant_id, client_id=client.id,
                                  checkout_key=str(uuid4()), cart_revision="synthetic",
                                  total_cents=700, handle_snapshot="retired-synthetic", configuration_version=1,
                                  verification_profile="synthetic-only", state="awaiting_payment")
        db.add_all([gallery, payment])
        db.flush()
        order = SaleOrder(tenant_id=tenant_id, client_id=client.id, derived_gallery_id=gallery.id,
                          payment_status="pending", total_cents=700, provider_payment_id=payment.id)
        db.add(order)
        db.flush()
        db.add(SaleOrderItem(tenant_id=tenant_id, sale_order_id=order.id,
                            photo_asset_id_snapshot=uuid4(), filename_snapshot="legacy.jpg", unit_price_cents=700))
        db.commit()
    response = admin_browser.get("/admin/payment-communications", params={**filters, "limit": 1})
    assert response.status_code == 200, response.text
    if filters or not own_history:
        assert response.json()["groups"] == []
    else:
        assert len(response.json()["groups"]) == 1
    assert response.json()["facets"]["legacy_provider_history"] is own_history


@pytest.mark.parametrize("provider,method", [
    ("pix", "pix"), ("mercadopago", "pix"), ("mercadopago", "credit_card"),
])
def test_list_and_both_csv_formats_filter_effective_provider_and_method(
    admin_browser, mixed_methods, provider, method,  # noqa: F811
):
    params = {"financial_status": "awaiting_payment", "payment_provider": provider,
              "payment_method": method, "limit": 1}
    response = admin_browser.get("/admin/payment-communications", params=params)
    assert response.status_code == 200, response.text
    orders = [order for group in response.json()["groups"] for order in group["orders"]]
    assert [order["id"] for order in orders] == [mixed_methods[(provider, method)]]
    assert response.json()["summary"]["orders"] == 1
    assert response.json()["selections_without_order"] == []
    for detailed in (False, True):
        export = admin_browser.get("/admin/payment-communications/export.csv", params={
            **params, "include_financial_details": detailed,
        })
        assert export.status_code == 200, export.text
        rows = list(csv.reader(StringIO(export.content.decode("utf-8-sig")), delimiter=";"))
        assert len(rows) == 2
        assert rows[1][0] == f"Cliente {provider} {method}"


def test_aggregate_compatibility_and_unknown_method_rejected(admin_browser, mixed_methods):  # noqa: F811
    response = admin_browser.get("/admin/payment-communications", params={"payment_provider": "mercadopago"})
    assert response.status_code == 200, response.text
    assert response.json()["summary"]["orders"] == 2
    empty = admin_browser.get("/admin/payment-communications", params={
        "payment_provider": "pix", "payment_method": "credit_card",
    })
    assert empty.status_code == 200, empty.text
    assert empty.json()["groups"] == []
    for path in ("/admin/payment-communications", "/admin/payment-communications/export.csv"):
        assert admin_browser.get(path, params={"payment_method": "invalid"}).status_code == 422
