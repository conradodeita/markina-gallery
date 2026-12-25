from copy import deepcopy

import pytest

from scripts import selective_api_proxy_bundle as bundle
from scripts.selective_api_managed_proxy_host import (
    HOST_PATH,
    ORIGINAL_ALIAS,
    ManagedHostError,
    ManagedMarkinaHost,
    NpmHostTransport,
    PersistedEdgeHandoff,
)
from scripts.selective_api_proxy_bundle import PROXY_ALIAS


class Fixture:
    def __init__(self):
        self.current = {"id": 3, "domain_names": ["markina.pickyourpic.com.br"],
                        "enabled": 1, "forward_host": ORIGINAL_ALIAS, "forward_scheme": "http",
                        "forward_port": 80, "certificate_id": 9, "ssl_forced": True,
                        "advanced_config": "fixture configuration", "modified_on": "before"}
        self.writes = []
        self.journal = []
        self.timeout = False

    def read(self, path):
        assert path == HOST_PATH
        return deepcopy(self.current)

    def write(self, path, payload):
        assert path == HOST_PATH
        assert set(payload) == {"forward_host"}
        self.writes.append(deepcopy(payload))
        self.current.update(payload)
        self.current["modified_on"] = "after"
        if self.timeout:
            raise TimeoutError("synthetic response loss")

    def handoff(self):
        return ManagedMarkinaHost(self.read, self.write, lambda: None,
                                  lambda event, detail: self.journal.append((event, detail)))


def test_updates_only_markina_forward_host_and_can_restore():
    fixture = Fixture()
    before = deepcopy(fixture.current)
    handoff = fixture.handoff()
    handoff.prepare()
    handoff.switch()
    assert fixture.current == {**before, "forward_host": PROXY_ALIAS, "modified_on": "after"}
    handoff.restore()
    assert fixture.current == {**before, "modified_on": "after"}
    assert fixture.writes == [{"forward_host": PROXY_ALIAS}, {"forward_host": ORIGINAL_ALIAS}]


def test_recovers_after_ambiguous_response_using_readback():
    fixture = Fixture()
    fixture.timeout = True
    handoff = fixture.handoff()
    handoff.prepare()
    with pytest.raises(TimeoutError):
        handoff.switch()
    handoff.restore()
    assert fixture.current["forward_host"] == ORIGINAL_ALIAS


def test_external_changes_prevent_rollback_mutation():
    fixture = Fixture()
    handoff = fixture.handoff()
    handoff.prepare()
    handoff.switch()
    fixture.current["certificate_id"] = 12
    with pytest.raises(ManagedHostError, match="npm_host_restore_conflict"):
        handoff.restore()
    assert fixture.writes == [{"forward_host": PROXY_ALIAS}]


def test_rejects_host_shared_with_another_domain():
    fixture = Fixture()
    fixture.current["domain_names"].append("another.invalid")
    with pytest.raises(ManagedHostError, match="npm_host_identity_changed"):
        fixture.handoff().prepare()
    assert not fixture.writes


def test_transport_does_not_touch_unrelated_hosts_or_edit_certificates():
    transport = NpmHostTransport("fixture")
    with pytest.raises(ManagedHostError, match="npm_request_scope_invalid"):
        transport.get("/api/nginx/proxy-hosts/4")
    with pytest.raises(ManagedHostError, match="npm_request_scope_invalid"):
        transport.put(HOST_PATH, {"forward_host": PROXY_ALIAS, "certificate_id": 999})


def test_edge_only_writes_the_custom_file_and_persists_markina_via_api(monkeypatch):
    fixture = Fixture()
    name = PersistedEdgeHandoff.WILDCARD
    _, old, new, count = bundle.EDGE[name]
    source = b"\n".join([old] * count)
    monkeypatch.setitem(bundle.EDGE, name, (bundle.digest(source), old, new, count))
    current = {name: source}
    checks = []
    reloads = []

    def replace(path, expected, desired):
        assert path == name and current[path] == expected
        current[path] = desired

    edge = PersistedEdgeHandoff(
        fixture.handoff(), current.__getitem__, replace,
        lambda: checks.append(current[name]), lambda: reloads.append(current[name]),
        lambda: None, lambda *_args: None,
    )
    edge.prepare()
    edge.switch()
    assert current[name] == source.replace(old, new)
    assert fixture.current["forward_host"] == PROXY_ALIAS
    fixture.timeout = True
    edge.restore()
    assert fixture.current["forward_host"] == ORIGINAL_ALIAS
    assert current[name] == source
    assert reloads == [source]
    assert checks == [source.replace(old, new), source]
