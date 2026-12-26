"""Run the approved Evolution transport inside the candidate API network."""

import json
import re
from hmac import compare_digest

from scripts.selective_api_webhook_cutover import BINDINGS, CANDIDATE_URL, ORIGINAL_URL, WebhookCutoverError

ENTRY = b"""
import os
import sys

request = json.loads(sys.stdin.buffer.read(16385))
transport = EvolutionWebhooks(os.environ)
if request["operation"] == "read":
    result = transport.read(request["alias"])
else:
    transport.write(request["alias"], request["payload"])
    result = {}
print(json.dumps(result, separators=(",", ":")))
"""


class PrivateEvolutionTransport:
    """The caller supplies the reviewed module blob and a lock-bound identity guard."""

    def __init__(self, identity, *, source, guard, docker):
        if not re.fullmatch(r"[0-9a-f]{64}", identity) or not isinstance(source, bytes) or not source:
            raise WebhookCutoverError("webhook_private_executor_invalid")
        self._identity = identity
        self._program = (source + b"\n" + ENTRY).decode()
        self._guard = guard
        self._docker = docker

    def _execute(self, alias, operation, payload=None):
        if alias not in BINDINGS:
            raise WebhookCutoverError("webhook_scope_invalid")
        self._guard(self._identity)
        request = json.dumps({"alias": alias, "operation": operation, "payload": payload}).encode()
        if len(request) > 16384:
            raise WebhookCutoverError("webhook_private_request_invalid")
        try:
            raw = self._docker("exec", "-i", self._identity, "python", "-I", "-B", "-c", self._program,
                               data=request, timeout=15)
            result = json.loads(raw) if len(raw) <= 65536 else None
        except Exception:  # noqa: BLE001 - responses and diagnostics may contain credentials.
            raise WebhookCutoverError("webhook_private_transport_unavailable") from None
        if not isinstance(result, dict):
            raise WebhookCutoverError("webhook_private_response_invalid")
        return result

    def read(self, alias):
        return self._execute(alias, "read")

    def write(self, alias, payload):
        webhook = payload.get("webhook") if isinstance(payload, dict) else None
        if not isinstance(webhook, dict) or webhook.get("url") not in (ORIGINAL_URL, CANDIDATE_URL):
            raise WebhookCutoverError("webhook_scope_invalid")
        self._execute(alias, "write", payload)

def expected_webhook_secrets(original, candidate):
    """Read only the two bound webhook secrets and reject divergent configuration."""
    keys = {f"WHATSAPP_BINDING_{alias}_WEBHOOK_SECRET": alias for alias in BINDINGS}

    def extract(container):
        values = {}
        for entry in container["Config"]["Env"]:
            key, _, value = entry.partition("=")
            if key in keys:
                alias = keys[key]
                if alias in values or not value.strip():
                    raise WebhookCutoverError("webhook_secret_configuration_invalid")
                values[alias] = value.strip()
        if set(values) != set(BINDINGS) or len(set(values.values())) != len(BINDINGS):
            raise WebhookCutoverError("webhook_secret_configuration_invalid")
        return values

    baseline = extract(original)
    observed = extract(candidate)
    if not all(compare_digest(baseline[alias].encode(), observed[alias].encode()) for alias in BINDINGS):
        raise WebhookCutoverError("webhook_secret_configuration_changed")
    return baseline
