import pytest

from scripts import selective_api_stage_models as stage
from scripts.selective_api_webhook_cutover import CANDIDATE_URL, ORIGINAL_URL


def make_original(role):
    api = role == "api"
    networks = {stage.API_NETWORK}
    if not api:
        networks.add(stage.EDGE_NETWORK)
    return {
        "Name": f"/markina-gallery-{role}-1",
        "Image": stage.IMAGE_BEFORE if api else stage.PROXY_IMAGE,
        "State": {"Running": True, "Health": {"Status": "healthy"}},
        "Config": {
            "Env": [f"{key}={ORIGINAL_URL}" for key in sorted(stage.URL_KEYS)] + ["PRIVATE_FIXTURE=keep"],
            "Labels": {"com.docker.compose.service": role, "fixture": "keep"},
            "Healthcheck": {"Test": ["CMD", "health"]},
        },
        "HostConfig": {
            "Privileged": False, "NetworkMode": stage.API_NETWORK, "PublishAllPorts": False,
            "PortBindings": {} if api else {"80/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]},
            "Binds": ["fixture:fixture:ro"],
        },
        "Mounts": [{"Destination": "/run/secrets/pyp-turnstile", "RW": False}],
        "NetworkSettings": {"Networks": {name: {"NetworkID": "a" * 64, "Aliases": ["api"]}
                                         for name in networks}},
    }


def test_api_stage_preserves_config_outside_webhook_urls_and_aliases():
    original = make_original("api")
    candidate = stage.api_model(original, "b" * 64)
    assert candidate["Image"] == stage.CANDIDATES["api"]
    assert candidate["Env"] == [f"{key}={CANDIDATE_URL}" for key in sorted(stage.URL_KEYS)] + ["PRIVATE_FIXTURE=keep"]
    assert candidate["Healthcheck"] == original["Config"]["Healthcheck"]
    assert candidate["HostConfig"]["Binds"] == original["HostConfig"]["Binds"]
    assert candidate["HostConfig"]["PortBindings"] == {}
    assert candidate["NetworkingConfig"]["EndpointsConfig"][stage.API_NETWORK]["Aliases"] == [stage.API_ALIAS]
    assert "com.docker.compose.service" not in candidate["Labels"]
    assert original["Config"]["Env"][0].endswith(ORIGINAL_URL)


def test_proxy_stage_uses_new_mounts_and_has_no_host_port(monkeypatch, tmp_path):
    original = make_original("nginx")
    monkeypatch.setattr(stage, "bundle_mounts", lambda directory: [f"{directory}/fixture:/etc/nginx/nginx.conf:ro"])
    candidate = stage.proxy_model(original, "b" * 64, tmp_path)
    assert candidate["HostConfig"]["Binds"] == [f"{tmp_path}/fixture:/etc/nginx/nginx.conf:ro"]
    assert candidate["HostConfig"]["PortBindings"] == {}
    assert original["HostConfig"]["PortBindings"] != {}
    endpoints = candidate["NetworkingConfig"]["EndpointsConfig"]
    assert set(endpoints) == {stage.API_NETWORK, stage.EDGE_NETWORK}
    assert all(endpoint["Aliases"] == [stage.PROXY_ALIAS] for endpoint in endpoints.values())


@pytest.mark.parametrize("drift", ["url", "alias_network", "published_port"])
def test_api_stage_refuses_unexpected_source(drift):
    original = make_original("api")
    if drift == "url":
        original["Config"]["Env"][0] = "WHATSAPP_WEBHOOK_URL=http://different.invalid/webhook"
    elif drift == "alias_network":
        original["NetworkSettings"]["Networks"]["other-project"] = {"NetworkID": "a" * 64}
    else:
        original["HostConfig"]["PortBindings"] = {"8000/tcp": [{"HostPort": "8000"}]}
    with pytest.raises(stage.StageError):
        stage.api_model(original, "b" * 64)
