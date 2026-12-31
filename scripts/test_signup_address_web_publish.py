import pytest

from scripts import signup_address_web_publish as web


@pytest.mark.parametrize("role", ["web", "api"])
@pytest.mark.parametrize("fail_verification", [False, True])
def test_cutover_retains_or_restores_original(monkeypatch, role, fail_verification):
    name = web.WEB if role == "web" else "api-signup-test"
    original, candidate = "a" * 64, "b" * 64
    observed = {"services": {name: {"id": original}}}
    monkeypatch.setattr(web, "inventory", lambda: observed)
    monkeypatch.setattr(web, "model", lambda *a, **kw: {"HostConfig": {}, "Image": kw["image"]})
    items = {
        original: {"Id": original, "Name": "/" + name, "State": {"Running": True},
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
        assert items[identity]["Name"] == "/" + name
        assert items[identity]["State"]["Running"]
        if fail_verification and identity == candidate:
            raise ValueError("probe failed")

    def publish():
        effects = {
            "inspect": items.__getitem__, "create": create, "docker": docker,
            "guard": lambda: None, "verify": verify, "record": lambda *_: None,
        }
        if role == "web":
            web.replace_frontend(web.digest(observed), **effects)
        else:
            web.replace_service(
                web.digest(observed), role=role, name=name, image="api-image",
                inventory=web.inventory, digest=web.digest, model=web.model, **effects,
            )

    if fail_verification:
        with pytest.raises(ValueError, match="probe failed"):
            publish()
    else:
        publish()
    assert items[original]["State"]["Running"] == fail_verification
    assert items[candidate]["State"]["Running"] != fail_verification
