"""Página de transição exibida no Pick-your-Pic após a validação do OTP."""

import logging
import secrets
from html import escape
from os import getenv
from uuid import UUID

from starlette.responses import HTMLResponse


class HideEmbeddedAccessPath(logging.Filter):
    """Oculta o identificador de incorporação no formato de acesso do Uvicorn."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) == 5:
            address, method, path, version, status_code = args
            if isinstance(path, str) and path.startswith(("/embed/gallery/", "/api/embed/gallery/")):
                record.args = (address, method, "/embed/gallery/[oculto]", version, status_code)
        return True


def handoff_page(embed_id: str, direct_url: str, *, state: str,
                 session_id: UUID | None = None, challenge_id: UUID | None = None) -> HTMLResponse:
    path = f"/embed/gallery/{escape(embed_id, quote=True)}"
    nonce = secrets.token_urlsafe(24)
    link = f'<a href="{escape(direct_url, quote=True)}">Abrir galeria</a>'
    form_action = f"/api{path}/complete"
    attempt = f'<input type="hidden" name="attempt" value="{challenge_id}">'
    body = {
        "enter": (
            '<h1>Abrindo sua galeria</h1>'
            f'<form id="continue" method="post" action="{form_action}">{attempt}'
            '<button type="submit">Continuar para a galeria</button></form>'
            f'<script nonce="{nonce}">document.getElementById("continue").requestSubmit()</script>'
        ),
        "switch": (
            '<h1>Trocar de conta?</h1><p>Já existe outra conta aberta neste navegador.</p>'
            f'<form method="post" action="{form_action}">{attempt}'
            f'<input type="hidden" name="confirmed_session" value="{session_id}">'
            '<button type="submit" name="action" value="continue">Trocar de conta</button> '
            '<button type="submit" name="action" value="cancel">Cancelar</button></form>'
        ),
        "expired": (
            '<h1>O tempo para continuar acabou</h1>'
            f'<p><a href="{path}">Solicitar novo código</a></p><p>{link}</p>'
        ),
        "admin": (
            '<h1>Seu painel está aberto neste navegador</h1>'
            '<p>Para entrar como cliente, abra a página do evento em outro perfil ou em uma janela privativa.</p>'
        ),
        "cancelled": (
            '<h1>Entrada cancelada</h1><p>A conta que estava aberta continua conectada.</p>'
        ),
    }[state]
    return HTMLResponse(
        '<!doctype html><html lang="pt-BR"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>Pick-your-Pic</title><main>{body}</main></html>',
        headers={
            "Cache-Control": "private, no-store",
            "Content-Security-Policy": (
                f"default-src 'none'; script-src 'nonce-{nonce}'; "
                "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
            ),
            "Referrer-Policy": "same-origin",
        },
    )


def handoff_cookie_path(embed_id: str) -> str:
    return f"/api/embed/gallery/{embed_id}/complete"


def handoff_cookie_secure() -> bool:
    return getenv("APP_ENV", "development") != "development"
