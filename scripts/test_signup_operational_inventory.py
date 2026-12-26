from copy import deepcopy

import pytest

from scripts.signup_operational_inventory import SERVICES, project_signup_release
from scripts.selective_api_stage_models import StageError


def fixture_items():
    return [
        {
            "Name": "/" + name, "Id": f"{index:064x}", "Image": image,
            "State": {"Running": True, "Health": {"Status": "healthy"}, "StartedAt": "fixture"},
            "HostConfig": {"PortBindings": {}, "NetworkMode": "markina-gallery_internal"},
            "NetworkSettings": {"Networks": {network: {"NetworkID": "a" * 64, "Aliases": [name]} for network in networks}},
            "Mounts": [{"Destination": "/run/secrets/pyp-turnstile", "RW": False}] if role == "api" else [],
            "Config": {"Env": ["APP_ENV=production", "SMTP_PASSWORD=synthetic-fixture"]},
        }
        for index, (role, (name, image, networks)) in enumerate(SERVICES.items(), start=1)
    ]


def test_projection_binds_all_services_and_keeps_secrets_out_of_receipt():
    items = fixture_items()
    before = deepcopy(items)
    receipt, projected = project_signup_release(lambda *_args: items)
    assert set(receipt["services"]) == {"api", "worker", "proxy"}
    assert "synthetic-fixture" not in str(receipt)
    assert items == before
    assert "SMTP_PASSWORD=synthetic-fixture" in projected["api"]["Env"]
    assert "PHOTOGRAPHER_SIGNUP_PRODUCTION_ENABLED=true" in projected["api"]["Env"]
    assert "PHOTOGRAPHER_SIGNUP_PRODUCTION_ENABLED=true" not in projected["worker"]["Env"]
    items[2]["State"]["StartedAt"] = "changed"
    assert project_signup_release(lambda *_args: items)[0]["fingerprint"] != receipt["fingerprint"]


def test_projection_refuses_container_outside_scope():
    items = fixture_items()
    items[1]["Image"] = "different"
    with pytest.raises(StageError, match="signup_inventory_runtime_changed"):
        project_signup_release(lambda *_args: items)


def test_projection_preserves_worker_alias_and_isolates_candidate_api():
    items = fixture_items()
    _, projected = project_signup_release(lambda *_args: items)
    for role, alias in (("api", "api-15f4024c-signup"), ("worker", "markina-gallery-worker-1")):
        endpoint = projected[role]["NetworkingConfig"]["EndpointsConfig"]["markina-gallery_internal"]
        assert endpoint == {"NetworkID": "a" * 64, "Aliases": [alias]}
        assert not projected[role]["HostConfig"]["PortBindings"]
    items[0]["NetworkSettings"]["Networks"]["markina-gallery_internal"]["IPAMConfig"] = {"IPv4Address": "10.0.0.3"}
    with pytest.raises(StageError, match="signup_model_network_changed"):
        project_signup_release(lambda *_args: items)
