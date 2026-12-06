"""Exercise the Docker driver command, identity and journal contracts."""

import json
import re
from copy import deepcopy
from types import SimpleNamespace

import pytest

pytest.importorskip("fcntl")

from scripts import owner_wallet_release_docker as driver
from scripts import owner_wallet_release_stage as staging
from scripts.owner_wallet_release_preflight import PreflightError

ORIGINAL = "a" * 64
CANDIDATE = "b" * 64
OLD_IMAGE = "sha256:" + "c" * 64
NEW_IMAGE = "sha256:" + "d" * 64
FINGERPRINT = "e" * 64


def fixture_driver(monkeypatch):
    actions = []
    state = {
        ORIGINAL: {"Id": ORIGINAL, "Image": OLD_IMAGE, "Name": "/api", "Config": {},
                   "State": {"Running": True}, "NetworkSettings": {}, "HostConfig": {}, "Mounts": []},
    }
    journal = SimpleNamespace(fingerprint=FINGERPRINT, record=lambda event, detail: actions.append((event, detail)))

    def run(*args, **_):
        op, *values = args
        if op == "inspect":
            return json.dumps([state[values[0]]]).encode()
        if op == "ps":
            pattern = values[-1].removeprefix("name=")
            return b"owned-name" if any(re.fullmatch(pattern, obj["Name"]) for obj in state.values()) else b""
        actions.append(("docker", args))
        if op == "stop":
            state[values[-1]]["State"]["Running"] = False
        elif op == "start":
            state[values[0]]["State"]["Running"] = True
        elif op == "rename":
            state[values[0]]["Name"] = "/" + values[1]
        return b""

    def create(name, body):
        actions.append(("docker", ("create", name)))
        state[CANDIDATE] = {"Id": CANDIDATE, "Image": body["Image"], "Name": f"/{name}",
                            "Config": {"Labels": deepcopy(body["Labels"])}, "RestartCount": 0,
                            "State": {"Running": False, "Health": {"Status": "healthy"}}}
        return CANDIDATE

    monkeypatch.setattr(driver, "lifecycle_configuration", lambda _: "f" * 64)
    monkeypatch.setattr(driver.bridge, "_prove_service_model_fields", lambda *_: None)
    stage = {
        "name": "api", "retained": "retained-api", "image": {"Id": NEW_IMAGE},
        "body": {"Image": NEW_IMAGE, "Labels": {
            "com.docker.compose.service": "api", driver.RELEASE_LABEL: FINGERPRINT,
        }},
        "document": {"services": {"api": {}}},
    }
    source = {"original": driver.bridge.adoption_runtime_binding({"api": state[ORIGINAL]})["api"],
              "original_lifecycle": "f" * 64, "candidate_image": NEW_IMAGE}
    return driver.WalletDockerEffects(lambda: None, journal, run=run, create=create), actions, state, stage, source


def test_docker_switch_records_identity_before_effect_and_restores_same_id(monkeypatch):
    docker, actions, state, stage, source = fixture_driver(monkeypatch)
    assert docker.replace("api", source, stage) == CANDIDATE
    assert docker.healthy("api", CANDIDATE, stage)
    assert actions[:5] == [
        ("api_identities", {"original": ORIGINAL, "name": "api", "retained": "retained-api", "image": NEW_IMAGE}),
        ("api_stop_attempted", ORIGINAL), ("docker", ("stop", "--timeout", "60", ORIGINAL)),
        ("api_retain_attempted", ORIGINAL), ("docker", ("rename", ORIGINAL, "retained-api")),
    ]
    assert actions.index(("api_candidate_identified", CANDIDATE)) < actions.index(("api_start_attempted", CANDIDATE))
    docker.restore("api", source, "api", "retained-api", CANDIDATE)
    assert state[ORIGINAL]["State"]["Running"] is True and state[ORIGINAL]["Name"] == "/api"
    assert state[CANDIDATE]["State"]["Running"] is False and state[CANDIDATE]["Name"].startswith("/pyp-wallet-abandoned")
    assert not any(kind == "docker" and command[0] == "rm" for kind, command in actions)


def test_docker_refuses_unknown_occupant_before_stopping_original(monkeypatch):
    docker, actions, state, stage, source = fixture_driver(monkeypatch)
    state["other"] = {"Name": "/retained-api"}
    with pytest.raises(PreflightError, match="wallet_docker_name_occupied"):
        docker.replace("api", source, stage)
    assert actions == []
    assert state[ORIGINAL]["State"]["Running"]


def test_proxy_reload_targets_existing_id_only():
    actions = []
    driver.reload_existing_proxy(ORIGINAL, run=lambda *args: actions.append(args))
    assert actions == [("exec", ORIGINAL, "nginx", "-t"), ("exec", ORIGINAL, "nginx", "-s", "reload")]


def test_api_model_uses_staged_release_revision(monkeypatch):
    revision = "1" * 40
    tag = f"pyp-wallet-stage-api:{revision}"
    labels = dict(zip(driver.MANAGED_LABELS, (revision, "api"), strict=True))
    original = {"Image": OLD_IMAGE, "Name": "/api", "HostConfig": {},
                "Config": {"Labels": {"com.docker.compose.project": "markina-gallery"},
                           "Env": [f"APP_VERSION={staging.ACTIVE}"]}}
    candidate = {"Id": NEW_IMAGE, "Config": {"Labels": labels}}
    monkeypatch.setattr(driver.bridge, "_adoption_document_fields",
                        lambda *_, **__: {"services": {"api": {"networks": {}}}})
    monkeypatch.setattr(driver.bridge, "_prove_service_model_fields", lambda *_: None)
    monkeypatch.setattr(staging, "docker", lambda *_, data: data)
    monkeypatch.setattr(driver, "image", {OLD_IMAGE: {"Id": OLD_IMAGE}, tag: candidate}.__getitem__)

    model_digest = staging.prove_model(driver.bridge, "api", original, {}, candidate, revision)
    stage = {"tags": {"api": tag}, "images": {"api": NEW_IMAGE}, "target_sha": revision,
             "model_digests": {"api": model_digest}}
    replacement = driver.prepare_replacement("api", {"candidate_image": NEW_IMAGE}, original, stage, FINGERPRINT)

    assert replacement["body"]["Env"] == [f"APP_VERSION={revision}"]
    assert replacement["document"]["services"]["api"]["environment"]["APP_VERSION"] == revision
