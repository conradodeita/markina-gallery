import pytest

from scripts import automatic_subdomain_publish as publisher
from scripts.automatic_subdomain_inventory import CANDIDATES, digest
from scripts.signup_operational_inventory import WORKER_NAME


@pytest.mark.parametrize("wrong_image", [False, True])
def test_candidate_binding(monkeypatch, wrong_image):
    inventory = {"services": {WORKER_NAME: {"id": "a" * 64, "image": "previous"}}}
    items = {
        role: {"Id": role, "Image": CANDIDATES[role], "State": {
            "Running": True, "Health": {"Status": "healthy"},
        }, "HostConfig": {}}
        for role in ("api", "web")
    }
    if wrong_image:
        items["web"]["Image"] = "unexpected"
    monkeypatch.setattr(publisher, "snapshot", lambda: inventory)
    executed = []

    def switch(worker, body, **actions):
        assert worker.original_image == "previous"
        assert worker.candidate_image == body["Image"] == CANDIDATES["backup-worker"]
        executed.append("switch")

    monkeypatch.setattr(publisher, "switch_worker_and_routes", switch)
    kwargs = {
        "worker_body": {"Image": CANDIDATES["backup-worker"]},
        "staged": {role: {"id": role} for role in items},
        "inspect": items.__getitem__, "docker": None, "create": None, "drain": None,
        "guard": lambda: None, "record": None, "verify_worker": None, "change_routes": None,
    }
    with pytest.raises(ValueError, match="inventory_changed"):
        publisher.publish_candidate("0" * 64, **kwargs)
    if wrong_image:
        with pytest.raises(ValueError, match="staged_service_changed"):
            publisher.publish_candidate(digest(inventory), **kwargs)
    else:
        publisher.publish_candidate(digest(inventory), **kwargs)
    assert executed == ([] if wrong_image else ["switch"])
