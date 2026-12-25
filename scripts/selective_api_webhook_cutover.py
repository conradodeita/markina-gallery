"""Reversible Evolution webhook handoff for the approved API candidate."""

import json
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, replace
from hmac import compare_digest

BINDINGS = ("LEGACY_A", "PILOT_B")
ORIGINAL_URL = "http://api:8000/internal/whatsapp/webhook"
CANDIDATE_URL = "http://api-31b8396d:8000/internal/whatsapp/webhook"
EVENTS = frozenset({"MESSAGES_UPDATE", "SEND_MESSAGE_UPDATE", "CONNECTION_UPDATE"})
HEADER = "X-Markina-Webhook-Secret"
EVOLUTION_ORIGIN = "http://evolution-api:8080"


class WebhookCutoverError(RuntimeError):
    """Sanitized operational outcome."""


@dataclass(frozen=True, repr=False)
class Webhook:
    url: str
    secret: str
    events: tuple[str, ...]

    def request(self) -> dict:
        return {
            "webhook": {
                "enabled": True,
                "url": self.url,
                "headers": {HEADER: self.secret},
                "byEvents": False,
                "base64": False,
                "events": list(self.events),
            },
        }


def parse(raw: dict) -> Webhook:
    if not isinstance(raw, dict):
        raise WebhookCutoverError("webhook_readback_invalid")
    headers = raw.get("headers")
    events = raw.get("events")
    url = raw.get("url")
    if (
        raw.get("enabled") is not True
        or raw.get("webhookByEvents") is not False
        or raw.get("webhookBase64") is not False
        or not isinstance(headers, dict)
        or len(headers) != 1
        or not isinstance(headers.get(HEADER), str)
        or not headers[HEADER]
        or not isinstance(events, list)
        or not all(isinstance(event, str) for event in events)
        or len(events) != len(EVENTS)
        or set(events) != EVENTS
        or url not in (ORIGINAL_URL, CANDIDATE_URL)
    ):
        raise WebhookCutoverError("webhook_readback_invalid")
    return Webhook(url, headers[HEADER], tuple(sorted(events)))


def restore(
    touched: list[str],
    originals: Mapping[str, Webhook],
    *,
    read: Callable[[str], dict],
    write: Callable[[str, dict], None],
    guard: Callable[[], None],
    journal: Callable[[str, str], None],
) -> None:
    failed = False
    for alias in reversed(touched):
        try:
            guard()
            original = originals[alias]
            observed = parse(read(alias))
            candidate = replace(original, url=CANDIDATE_URL)
            if observed == candidate:
                journal("webhook_restore_intent", alias)
                try:
                    write(alias, original.request())
                except Exception:  # noqa: BLE001 - the provider may have applied the restore.
                    journal("webhook_restore_response_uncertain", alias)
                observed = parse(read(alias))
            if observed != original:
                raise WebhookCutoverError("webhook_restore_conflict")
            journal("webhook_restored", alias)
        except Exception:  # noqa: BLE001 - preserve both APIs if any binding needs operator recovery.
            failed = True
    if failed:
        raise WebhookCutoverError("webhook_recovery_required")


@contextmanager
def migrate(
    expected_secrets: Mapping[str, str],
    *,
    read: Callable[[str], dict],
    write: Callable[[str, dict], None],
    guard: Callable[[], None],
    journal: Callable[[str, str], None],
) -> Iterator[None]:
    """Stage both destinations and revert if the caller cannot confirm publication."""
    originals: dict[str, Webhook] = {}
    touched: list[str] = []
    try:
        guard()
        if set(expected_secrets) != set(BINDINGS):
            raise WebhookCutoverError("webhook_scope_invalid")
        for alias in BINDINGS:
            observed = parse(read(alias))
            secret = expected_secrets[alias]
            if (
                observed.url != ORIGINAL_URL
                or not isinstance(secret, str)
                or not compare_digest(observed.secret.encode(), secret.encode())
            ):
                raise WebhookCutoverError("webhook_baseline_changed")
            originals[alias] = observed
        for alias in BINDINGS:
            guard()
            if parse(read(alias)) != originals[alias]:
                raise WebhookCutoverError("webhook_baseline_changed")
            candidate = replace(originals[alias], url=CANDIDATE_URL)
            journal("webhook_migration_intent", alias)
            touched.append(alias)
            write(alias, candidate.request())
            if parse(read(alias)) != candidate:
                raise WebhookCutoverError("webhook_migration_unverified")
            journal("webhook_migrated", alias)
        yield
        guard()
        for alias in BINDINGS:
            if parse(read(alias)) != replace(originals[alias], url=CANDIDATE_URL):
                raise WebhookCutoverError("webhook_final_verification_failed")
    except (Exception, KeyboardInterrupt):  # noqa: BLE001 - sanitize errors and recover the handoff.
        if not touched:
            raise WebhookCutoverError("webhook_preflight_refused") from None
        try:
            restore(touched, originals, read=read, write=write, guard=guard, journal=journal)
        except WebhookCutoverError:
            raise WebhookCutoverError("webhook_recovery_required") from None
        raise WebhookCutoverError("webhook_migration_rolled_back") from None

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class EvolutionWebhooks:
    """Fixed-origin HTTP adapter, constructed inside the authorized API network."""

    def __init__(self, environment: Mapping[str, str]):
        self._bindings = {}
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        for alias in BINDINGS:
            prefix = f"WHATSAPP_BINDING_{alias}_"
            instance = environment.get(prefix + "INSTANCE", "").strip()
            key = environment.get(prefix + "API_KEY", "").strip()
            origin = environment.get(prefix + "API_URL", "").rstrip("/")
            if not instance or not key or origin != EVOLUTION_ORIGIN:
                raise WebhookCutoverError("webhook_transport_scope_invalid")
            self._bindings[alias] = (urllib.parse.quote(instance, safe=""), key)
        if len({value[0] for value in self._bindings.values()}) != len(BINDINGS):
            raise WebhookCutoverError("webhook_transport_scope_invalid")

    def _request(self, alias: str, operation: str, payload: dict | None = None) -> dict:
        instance, key = self._bindings[alias]
        body = json.dumps(payload).encode() if payload is not None else None
        method = "POST" if payload is not None else "GET"
        request = urllib.request.Request(
            f"{EVOLUTION_ORIGIN}/webhook/{operation}/{instance}",
            data=body,
            method=method,
            headers={"apikey": key, "Content-Type": "application/json"},
        )
        try:
            with self._opener.open(request, timeout=8) as response:
                raw = response.read(65537)
            if len(raw) > 65536:
                raise WebhookCutoverError("webhook_transport_response_invalid")
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise WebhookCutoverError("webhook_transport_response_invalid")
            return result
        except (OSError, ValueError):
            raise WebhookCutoverError("webhook_transport_unavailable") from None

    def read(self, alias: str) -> dict:
        return self._request(alias, "find")

    def write(self, alias: str, payload: dict) -> None:
        self._request(alias, "set", payload)
