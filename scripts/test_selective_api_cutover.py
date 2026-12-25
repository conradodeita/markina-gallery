from contextlib import contextmanager

import pytest

from scripts.selective_api_cutover import PublicationError, publish
from scripts.test_selective_api_webhook_cutover import ProviderFixture


class Runtime:
    def __init__(self, fail=None):
        self.events = []
        self.route = "original"
        self.provider = ProviderFixture()
        self.fail = fail

    def check_approval(self):
        self.events.append("guard")

    def stage(self):
        self.events.append("stage")
        return "candidate"

    def verify_candidate(self, candidate):
        assert candidate == "candidate"
        self.events.append("candidate_healthy")
        if self.fail == "candidate":
            raise RuntimeError

    @contextmanager
    def migrate_webhooks(self):
        with self.provider.cutover():
            self.events.append("webhooks_migrated")
            yield

    def switch_public(self, candidate):
        self.route = candidate
        self.events.append("traffic_switched")
        if self.fail == "switch":
            raise RuntimeError

    def verify_public(self, candidate):
        assert self.route == candidate
        self.events.append("traffic_verified")
        if self.fail == "health":
            raise RuntimeError

    def restore_public(self):
        self.route = "original"
        self.events.append("traffic_restored")

    def verify_original(self):
        assert self.route == "original"
        self.events.append("original_healthy")

    def record(self, event, detail):
        assert detail == "candidate"
        self.events.append(event)
        if self.fail == "journal" and event == "api_public_verification_complete":
            raise RuntimeError


def test_verifies_candidate_before_migrating_webhooks_and_public_traffic():
    runtime = Runtime()
    assert publish(runtime) == "candidate"
    assert runtime.events.index("candidate_healthy") < runtime.events.index("webhooks_migrated")
    assert runtime.events.index("webhooks_migrated") < runtime.events.index("traffic_switched")
    assert runtime.events[-1] == "api_public_verification_complete"


def test_unhealthy_candidate_cannot_change_traffic_or_webhooks():
    runtime = Runtime(fail="candidate")
    with pytest.raises(PublicationError, match="api_publication_refused"):
        publish(runtime)
    assert runtime.route == "original"
    assert not runtime.provider.writes


@pytest.mark.parametrize("failure", ["switch", "health", "journal"])
def test_publication_exception_restores_old_proxy_and_webhook_destinations(failure):
    runtime = Runtime(fail=failure)
    with pytest.raises(PublicationError, match="api_publication_rolled_back"):
        publish(runtime)
    assert runtime.route == "original"
    assert all(value["url"] == "http://api:8000/internal/whatsapp/webhook"
               for value in runtime.provider.settings.values())
    assert runtime.events[-2:] == ["traffic_restored", "original_healthy"]
