import pytest

from scripts import automatic_subdomain_publish as publisher
from scripts.automatic_subdomain_inventory import CANDIDATES, digest
from scripts.signup_operational_inventory import WORKER_NAME


@pytest.mark.parametrize("failure", [None, "image", "edge"])
def test_candidate_binding(monkeypatch, failure):
    inventory = {"services": {WORKER_NAME: {"id": "a" * 64, "image": "previous"}}}
    items = {
        role: {"Id": role, "Image": CANDIDATES[role], "State": {
            "Running": True, "Health": {"Status": "healthy"},
        }, "HostConfig": {}}
        for role in ("api", "web")
    }
    if failure == "image":
        items["web"]["Image"] = "unexpected"
    monkeypatch.setattr(publisher, "snapshot", lambda: inventory)
    executed = []

    def edge(name, source):
        if failure == "edge":
            raise ValueError("edge_changed")
        return source + b"-candidate"

    def routes(managed, files, **callbacks):
        assert set(files) == set(publisher.EDGE_FILES)
        assert all(new == old + b"-candidate" for old, new in files.values())
        executed.append("routes")

    monkeypatch.setattr(publisher, "candidate_edge_inputs", edge)
    monkeypatch.setattr(publisher, "switch_routes", routes)

    def switch(worker, body, **actions):
        assert worker.original_image == "previous"
        assert worker.candidate_image == body["Image"] == CANDIDATES["backup-worker"]
        executed.append("switch")
        actions["change_routes"]()

    monkeypatch.setattr(publisher, "switch_worker_and_routes", switch)
    kwargs = {
        "worker_body": {"Image": CANDIDATES["backup-worker"]},
        "staged": {role: {"id": role} for role in items},
        "inspect": items.__getitem__, "docker": None, "create": None, "drain": None,
        "guard": lambda: None, "record": None, "verify_worker": None,
        "managed": None, "read": lambda name: name.encode(), "write": None,
        "check": None, "verify": None, "verify_restored": None,
    }
    with pytest.raises(ValueError, match="inventory_changed"):
        publisher.publish_candidate("0" * 64, **kwargs)
    if failure == "image":
        with pytest.raises(ValueError, match="staged_service_changed"):
            publisher.publish_candidate(digest(inventory), **kwargs)
    elif failure == "edge":
        with pytest.raises(ValueError, match="edge_changed"):
            publisher.publish_candidate(digest(inventory), **kwargs)
    else:
        publisher.publish_candidate(digest(inventory), **kwargs)
    assert executed == ([] if failure else ["switch", "routes"])
