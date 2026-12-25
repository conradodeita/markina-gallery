import json
from copy import deepcopy
from io import BytesIO

import pytest

from scripts.selective_api_webhook_cutover import (
    BINDINGS,
    CANDIDATE_URL,
    EVENTS,
    HEADER,
    ORIGINAL_URL,
    EvolutionWebhooks,
    WebhookCutoverError,
    migrate,
)


class ProviderFixture:
    def __init__(self):
        self.secrets = {alias: f"synthetic-{alias}" for alias in BINDINGS}
        self.settings = {
            alias: {
                "url": ORIGINAL_URL, "enabled": True, "webhookByEvents": False,
                "webhookBase64": False, "events": sorted(EVENTS),
                "headers": {HEADER: self.secrets[alias]},
            } for alias in BINDINGS
        }
        self.journal = []
        self.writes = []
        self.timeout_after_update = None

    def read(self, alias):
        return deepcopy(self.settings[alias])

    def write(self, alias, request):
        assert self.journal[-1][1] == alias
        settings = request["webhook"]
        assert settings["headers"] == {HEADER: self.secrets[alias]}
        assert set(settings["events"]) == EVENTS
        assert settings["enabled"] and not settings["byEvents"] and not settings["base64"]
        destination = settings["url"]
        self.writes.append((alias, destination))
        self.settings[alias]["url"] = destination
        if self.timeout_after_update == (alias, destination):
            raise TimeoutError("synthetic response lost")

    def cutover(self):
        return migrate(self.secrets, read=self.read, write=self.write,
                       guard=lambda: None, journal=lambda event, alias: self.journal.append((event, alias)))


def test_migration_changes_only_url_and_preserves_authentication():
    provider = ProviderFixture()
    before = deepcopy(provider.settings)
    with provider.cutover():
        assert all(data["url"] == CANDIDATE_URL for data in provider.settings.values())
    assert provider.writes == [(alias, CANDIDATE_URL) for alias in BINDINGS]
    assert provider.settings == {alias: {**data, "url": CANDIDATE_URL} for alias, data in before.items()}
    assert not any(secret in repr(provider.journal) for secret in provider.secrets.values())


def test_wrong_initial_secret_refuses_before_any_mutation():
    provider = ProviderFixture()
    provider.settings["PILOT_B"]["headers"][HEADER] = "external-change"
    with pytest.raises(WebhookCutoverError, match="webhook_preflight_refused"), provider.cutover():
        pytest.fail("cutover continued")
    assert provider.writes == []


def test_ambiguous_second_write_restores_both_in_reverse_order():
    provider = ProviderFixture()
    provider.timeout_after_update = ("PILOT_B", CANDIDATE_URL)
    with pytest.raises(WebhookCutoverError, match="webhook_migration_rolled_back"), provider.cutover():
        pytest.fail("cutover continued")
    assert provider.writes == [
        ("LEGACY_A", CANDIDATE_URL), ("PILOT_B", CANDIDATE_URL),
        ("PILOT_B", ORIGINAL_URL), ("LEGACY_A", ORIGINAL_URL),
    ]


def test_public_health_failure_rolls_back_webhooks():
    provider = ProviderFixture()
    with pytest.raises(WebhookCutoverError, match="webhook_migration_rolled_back"), provider.cutover():
        raise RuntimeError("Synthetic public verification failed")
    assert all(data["url"] == ORIGINAL_URL for data in provider.settings.values())


def test_rollback_does_not_overwrite_external_drift():
    provider = ProviderFixture()
    with pytest.raises(WebhookCutoverError, match="webhook_recovery_required"), provider.cutover():
        provider.settings["PILOT_B"]["url"] = "http://external.invalid/webhook"
        raise RuntimeError("Synthetic external change")
    assert provider.settings["PILOT_B"]["url"] == "http://external.invalid/webhook"
    assert provider.settings["LEGACY_A"]["url"] == ORIGINAL_URL


def test_transport_uses_only_the_fixed_evolution_routes():
    provider = ProviderFixture()
    environment = {}
    for alias in BINDINGS:
        prefix = f"WHATSAPP_BINDING_{alias}_"
        environment.update({
            prefix + "INSTANCE": f"instance/{alias}",
            prefix + "API_KEY": "fixture-key",
            prefix + "API_URL": "http://evolution-api:8080",
        })
    transport = EvolutionWebhooks(environment)
    requests = []

    class Opener:
        def open(self, request, timeout):
            assert request.get_header("Apikey") == "fixture-key"
            assert timeout == 8
            requests.append((request.get_method(), request.full_url))
            if request.data:
                provider.journal.append(("write", "LEGACY_A"))
                provider.write("LEGACY_A", json.loads(request.data))
            return BytesIO(json.dumps(provider.settings["LEGACY_A"]).encode())

    transport._opener = Opener()
    before = transport.read("LEGACY_A")
    request = {"webhook": {"url": CANDIDATE_URL, "headers": before["headers"],
                           "enabled": True, "byEvents": False, "base64": False,
                           "events": before["events"]}}
    transport.write("LEGACY_A", request)
    assert requests == [
        ("GET", "http://evolution-api:8080/webhook/find/instance%2FLEGACY_A"),
        ("POST", "http://evolution-api:8080/webhook/set/instance%2FLEGACY_A"),
    ]


def test_rollback_accepts_verified_readback_after_response_timeout():
    provider = ProviderFixture()
    provider.timeout_after_update = ("PILOT_B", ORIGINAL_URL)
    with pytest.raises(WebhookCutoverError, match="webhook_migration_rolled_back"), provider.cutover():
        raise RuntimeError("Synthetic publication check failed")
    assert all(data["url"] == ORIGINAL_URL for data in provider.settings.values())
    assert ("webhook_restore_response_uncertain", "PILOT_B") in provider.journal
