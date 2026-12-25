from copy import deepcopy

import pytest

from scripts.selective_recovery_0138_inventory import (
    CANDIDATES,
    HTTP,
    SERVICES,
    SOURCE_SHA,
    InventoryError,
    inventory,
)


def fixtures():
    services = [{
        "Name": "/" + name, "Id": name, "Image": "active-image", "Config": {"Env": ["KEY=fixture"]},
        "HostConfig": {"PortBindings": {}}, "State": {
            "Running": True, "Health": {"Status": "healthy"}, "StartedAt": "2026-12-25T00:00:00Z",
        },
        "Mounts": [{"Destination": "/run/secrets/pyp-turnstile", "RW": False}],
        "NetworkSettings": {"Networks": {"fixture": {"NetworkID": "fixture"}}},
    } for name in SERVICES]
    images = {kind: [{
        "Id": image, "Os": "linux", "Architecture": "arm64", "Config": {"Labels": {
            "org.opencontainers.image.revision": SOURCE_SHA, "com.markina-gallery.build-target": kind,
        }},
    }] for kind, image in CANDIDATES.items()}
    return services, images


def reader(services, images):
    def inspect(kind, operation, *targets):
        assert operation == "inspect"
        if kind == "container":
            assert targets == SERVICES
            return deepcopy(services)
        assert kind == "image"
        return deepcopy(images[targets[0].removeprefix("pyp-private-stage-").split(":")[0]])

    return inspect


def test_inventory_binds_configuration_without_exposing_it():
    services, images = fixtures()
    collect = reader(services, images)
    first = inventory("a" * 40, collect, HTTP.__getitem__)
    assert first == inventory("a" * 40, collect, HTTP.__getitem__)
    assert "KEY=fixture" not in str(first)
    services[0]["Config"]["Env"] = ["KEY=other-fixture"]
    assert first["fingerprint"] != inventory("a" * 40, collect, HTTP.__getitem__)["fingerprint"]


@pytest.mark.parametrize("condition", ["candidate_identity", "runtime_drift", "public_routes"])
def test_inventory_refuses_unsafe_state(condition):
    services, images = fixtures()
    collect = reader(services, images)

    def probe(url):
        if condition == "runtime_drift":
            services[0]["Id"] = "different"
        return 200 if condition == "public_routes" else HTTP[url]

    if condition == "candidate_identity":
        images["api"][0]["Architecture"] = "amd64"
    with pytest.raises(InventoryError, match=condition):
        inventory("a" * 40, collect, probe)
