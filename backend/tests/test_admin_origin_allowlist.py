import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.main import require_same_origin
from tests.test_tenant_foundation import tenant_db as foundation_tenant_db

tenant_db = foundation_tenant_db


def make_request(origin: str | None, *, host: str = "markina.pickyourpic.com.br") -> Request:
    headers = [(b"host", host.encode("ascii"))]
    if origin:
        headers.append((b"origin", origin.encode("ascii")))
    return Request(
        {
            "type": "http",
            "method": "POST",
            "scheme": "https",
            "server": (host, 443),
            "client": ("127.0.0.1", 12345),
            "headers": headers,
        }
    )


def test_canonical_origin_is_allowed(monkeypatch) -> None:
    monkeypatch.setenv("PUBLIC_APP_ORIGIN", "https://markina.pickyourpic.com.br")
    monkeypatch.delenv("PUBLIC_APP_ORIGINS", raising=False)

    assert require_same_origin(make_request("https://markina.pickyourpic.com.br")) is None


def test_explicit_old_origin_is_allowed_during_migration(monkeypatch) -> None:
    monkeypatch.setenv("PUBLIC_APP_ORIGIN", "https://markina.pickyourpic.com.br")
    monkeypatch.setenv(
        "PUBLIC_APP_ORIGINS", "https://markina-homolog.duckdns.org"
    )

    assert require_same_origin(make_request("https://markina-homolog.duckdns.org")) is None


def test_unconfigured_origin_is_rejected(monkeypatch) -> None:
    monkeypatch.setenv("PUBLIC_APP_ORIGIN", "https://markina.pickyourpic.com.br")
    monkeypatch.delenv("PUBLIC_APP_ORIGINS", raising=False)

    try:
        require_same_origin(make_request("https://attacker.invalid"))
    except HTTPException as exc:
        assert exc.status_code == 403
    else:
        raise AssertionError("origem não configurada deveria ser recusada")


def test_retired_duckdns_origin_is_rejected(monkeypatch) -> None:
    monkeypatch.setenv("PUBLIC_APP_ORIGIN", "https://markina.pickyourpic.com.br")
    monkeypatch.delenv("PUBLIC_APP_ORIGINS", raising=False)

    try:
        require_same_origin(make_request("https://markina-homolog.duckdns.org"))
    except HTTPException as exc:
        assert exc.status_code == 403
    else:
        raise AssertionError("origem DuckDNS aposentada deveria ser recusada")


def test_invalid_additional_origin_fails_closed(monkeypatch) -> None:
    monkeypatch.setenv("PUBLIC_APP_ORIGIN", "https://markina.pickyourpic.com.br")
    monkeypatch.setenv("PUBLIC_APP_ORIGINS", "https://*.example.invalid")

    try:
        require_same_origin(make_request("https://markina.pickyourpic.com.br"))
    except HTTPException as exc:
        assert exc.status_code == 403
    else:
        raise AssertionError("allowlist inválida deveria falhar fechada")


def test_originless_legacy_request_keeps_existing_behavior(monkeypatch) -> None:
    monkeypatch.setenv("PUBLIC_APP_ORIGIN", "https://markina.pickyourpic.com.br")
    monkeypatch.delenv("PUBLIC_APP_ORIGINS", raising=False)

    assert require_same_origin(make_request(None)) is None


@pytest.fixture
def wildcard_tenants(tenant_db, monkeypatch):
    from sqlalchemy.orm import sessionmaker

    from app import main
    from app.auth import Tenant

    monkeypatch.setenv("PUBLIC_APP_ORIGIN", "https://markina.pickyourpic.com.br")
    monkeypatch.delenv("PUBLIC_APP_ORIGINS", raising=False)
    monkeypatch.setattr(main, "SessionLocal", sessionmaker(bind=tenant_db.bind))
    tenant_db.add_all([
        Tenant(canonical_host=f"{prefix}.pickyourpic.com.br", canonical_host_status=state, status=status)
        for prefix, state, status in (
            ("studio-a", "ready", "active"),
            ("studio-b", "ready", "active"),
            ("reserved", "reserved", "active"),
            ("inactive", "ready", "suspended"),
            ("legacy", None, "active"),
            ("deep.studio-a", "ready", "active"),
            ("www", "ready", "active"),
            ("certificate-check", "ready", "active"),
        )
    ])
    tenant_db.commit()
    return tenant_db


def test_ready_tenant_can_use_its_exact_https_origin(wildcard_tenants):
    assert require_same_origin(
        make_request("https://studio-a.pickyourpic.com.br", host="studio-a.pickyourpic.com.br")
    ) is None


@pytest.mark.parametrize(("target", "source"), [
    ("studio-a", "https://studio-b"),
    ("studio-a", "https://markina"),
    ("studio-a", "http://studio-a"),
    ("markina", "https://studio-a"),
    ("reserved", "https://reserved"),
    ("inactive", "https://inactive"),
    ("unknown", "https://unknown"),
    ("legacy", "https://legacy"),
    ("www", "https://www"),
    ("certificate-check", "https://certificate-check"),
    ("deep.studio-a", "https://deep.studio-a"),
])
def test_wildcard_origin_needs_matching_ready_host(wildcard_tenants, target, source):
    with pytest.raises(HTTPException) as exc:
        require_same_origin(make_request(f"{source}.pickyourpic.com.br", host=f"{target}.pickyourpic.com.br"))
    assert exc.value.status_code == 403


def test_ingress_admission_uses_host_and_never_forwarded_host(wildcard_tenants):
    from fastapi.testclient import TestClient

    from app import main

    client = TestClient(main.app, base_url="https://studio-a.pickyourpic.com.br")
    allowed = client.get("/_tenant-ingress/check", headers={"X-Forwarded-Host": "unknown.pickyourpic.com.br"})
    assert allowed.status_code == 204
    assert allowed.content == b""
    rejected = client.get("/_tenant-ingress/check", headers={
        "Host": "unknown.pickyourpic.com.br",
        "X-Forwarded-Host": "studio-a.pickyourpic.com.br",
    })
    assert rejected.status_code == 403
    assert rejected.content == b""
