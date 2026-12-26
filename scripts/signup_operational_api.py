"""Prepare the private API before publishing the signup configuration."""

import re
import time

from scripts.selective_api_stage_models import API_NETWORK, require
from scripts.signup_operational_inventory import SERVICES, SIGNUP_API_ALIAS


def prepare_signup_api(body, *, guard, journal, inspect, create, docker, verify_private, timeout=90):
    """Create and prove the candidate; leave the currently routed API untouched."""
    _, image, _ = SERVICES["api"]
    endpoint = body["NetworkingConfig"]["EndpointsConfig"][API_NETWORK]
    require(body["Image"] == image and body["Hostname"] == SIGNUP_API_ALIAS
            and endpoint["Aliases"] == [SIGNUP_API_ALIAS], "signup_api_model_changed")
    guard()
    journal("signup_api_create_intent", SIGNUP_API_ALIAS)
    identity = create(SIGNUP_API_ALIAS, body)
    require(re.fullmatch(r"[0-9a-f]{64}", identity), "signup_api_create_unverified")
    journal("signup_api_candidate_identified", identity)

    def checked():
        guard()
        item = inspect(identity)
        networks = item["NetworkSettings"]["Networks"]
        require(item["Id"] == identity and item["Name"] == "/" + SIGNUP_API_ALIAS
                and item["Image"] == image and item["Config"]["Env"] == body["Env"]
                and not item["HostConfig"].get("PortBindings")
                and not item["HostConfig"].get("PublishAllPorts")
                and not item["HostConfig"].get("Privileged")
                and item["HostConfig"].get("Binds") == body["HostConfig"].get("Binds")
                and item["RestartCount"] == 0 and set(networks) == {API_NETWORK}
                and networks[API_NETWORK]["NetworkID"] == endpoint["NetworkID"]
                and networks[API_NETWORK]["Aliases"] == endpoint["Aliases"]
                and any(mount["Destination"] == "/run/secrets/pyp-turnstile" and not mount["RW"]
                        for mount in item["Mounts"]), "signup_api_candidate_changed")
        return item["State"]

    require(checked()["Status"] == "created", "signup_api_candidate_state_changed")
    journal("signup_api_start_intent", identity)
    docker("start", identity)
    deadline = time.monotonic() + timeout
    while True:
        state = checked()
        require(state["Running"] and not state.get("Restarting"), "signup_api_not_running")
        if state.get("Health", {}).get("Status") == "healthy":
            break
        require(time.monotonic() < deadline, "signup_api_health_timeout")
        time.sleep(1)
    verify_private(identity)
    journal("signup_api_candidate_verified_closed", identity)
    return identity
