import pytest

from scripts import signup_address_web_publish as web


@pytest.mark.parametrize("fail_verification", [False, True])
def test_frontend_cutover_retains_or_restores_original(monkeypatch, fail_verification):
    original, candidate = "a" * 64, "b" * 64
    observed = {"services": {web.WEB: {"id": original}}}
    monkeypatch.setattr(web, "inventory", lambda: observed)
    monkeypatch.setattr(web, "model", lambda *a, **kw: {"HostConfig": {}, "Image": kw["image"]})
    items = {
        original: {"Id": original, "Name": "/" + web.WEB, "State": {"Running": True},
                   "HostConfig": {"RestartPolicy": {"Name": "no"}}},
    }

    def create(name, body):
        items[candidate] = {"Id": candidate, "Name": "/" + name, "Image": body["Image"],
                            "State": {"Running": False}}
        return candidate

    def docker(action, identity, *args):
        item = items[identity]
        if action == "rename":
            item["Name"] = "/" + args[0]
        else:
            if action == "start":
                assert not any(value["State"]["Running"] for value in items.values())
            item["State"]["Running"] = action == "start"

    def verify(identity, baseline):
        assert baseline == observed
        assert items[identity]["Name"] == "/" + web.WEB
        assert items[identity]["State"]["Running"]
        if fail_verification and identity == candidate:
            raise ValueError("probe failed")

    def publish():
        web.replace_frontend(web.digest(observed), inspect=items.__getitem__, create=create,
                             docker=docker, guard=lambda: None, verify=verify, record=lambda *_: None)

    if fail_verification:
        with pytest.raises(ValueError, match="probe failed"):
            publish()
    else:
        publish()
    assert items[original]["State"]["Running"] == fail_verification
    assert items[candidate]["State"]["Running"] != fail_verification
