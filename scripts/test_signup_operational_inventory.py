from copy import deepcopy

import pytest

from scripts.signup_operational_inventory import SERVICES, project_signup_release
from scripts.selective_api_stage_models import StageError


def fixture_items():
    return [
        {
            "Name": "/" + name, "Id": f"{index:064x}", "Image": image,
            "State": {"Running": True, "Health": {"Status": "healthy"}, "StartedAt": "fixture"},
            "HostConfig": {"PortBindings": {}},
            "NetworkSettings": {"Networks": dict.fromkeys(networks, {})},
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
