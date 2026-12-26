import json

import pytest

from scripts.selective_api_private_evolution import PrivateEvolutionTransport
from scripts.selective_api_webhook_cutover import CANDIDATE_URL, WebhookCutoverError


def test_private_transport_only_passes_webhook_payload_over_stdin():
    identity = "a" * 64
    events = []
    secret = "synthetic-secret"

    def docker(*args, data, timeout):
        assert events == [identity]
        assert args[:7] == ("exec", "-i", identity, "python", "-I", "-B", "-c")
        assert secret not in args[7]
        assert json.loads(data)["payload"]["webhook"]["headers"]["X-Markina-Webhook-Secret"] == secret
        assert timeout == 15
        return b"{}"

    transport = PrivateEvolutionTransport(identity, source=b"# fixture", guard=events.append, docker=docker)
    with pytest.raises(WebhookCutoverError, match="webhook_scope_invalid"):
        transport.write("LEGACY_A", {"webhook": {"url": "https://example.invalid"}})
    assert not events
    transport.write("LEGACY_A", {"webhook": {"url": CANDIDATE_URL, "headers": {"X-Markina-Webhook-Secret": secret}}})
    assert events == [identity]


def test_webhook_secrets_must_match_each_bound_candidate_value():
    from scripts.selective_api_private_evolution import expected_webhook_secrets

    original = {"Config": {"Env": [
        "WHATSAPP_BINDING_LEGACY_A_WEBHOOK_SECRET=fixture-a",
        "WHATSAPP_BINDING_PILOT_B_WEBHOOK_SECRET=fixture-b",
        "WHATSAPP_WEBHOOK_SECRET=ignored",
    ]}}
    assert expected_webhook_secrets(original, original) == {"LEGACY_A": "fixture-a", "PILOT_B": "fixture-b"}
    swapped = {"Config": {"Env": [
        "WHATSAPP_BINDING_LEGACY_A_WEBHOOK_SECRET=fixture-b",
        "WHATSAPP_BINDING_PILOT_B_WEBHOOK_SECRET=fixture-a",
    ]}}
    with pytest.raises(WebhookCutoverError, match="webhook_secret_configuration_changed"):
        expected_webhook_secrets(original, swapped)
