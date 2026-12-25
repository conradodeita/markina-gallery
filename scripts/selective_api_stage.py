"""Create API and proxy candidates under the caller's protected release lock."""

import re
import time

from scripts.selective_api_proxy_bundle import PROXY_ALIAS
from scripts.selective_api_stage_models import (
    API_ALIAS,
    API_NETWORK,
    EDGE_NETWORK,
    MARKER,
    PROXY_IMAGE,
    api_model,
    proxy_model,
    require,
    verify_staged,
)
from scripts.selective_recovery_0138_inventory import CANDIDATES


def stage_candidates(api, proxy, directory, fingerprint, *, docker, create, inspect, guard, journal):
    """Only create and start the two isolated aliases; on error retain the journal and assets."""
    models = (
        (API_ALIAS, CANDIDATES["api"], {API_NETWORK}, api_model(api, fingerprint)),
        (PROXY_ALIAS, PROXY_IMAGE, {API_NETWORK, EDGE_NETWORK}, proxy_model(proxy, fingerprint, directory)),
    )
    candidates = {}
    for alias, image, networks, body in models:
        guard()
        found = docker("container", "ls", "-aq", "--no-trunc", "--filter", f"name=^/{alias}$")
        require(not found.strip(), "stage_alias_occupied")
        journal("stage_create_intent", alias)
        identity = create(alias, body)
        require(re.fullmatch(r"[0-9a-f]{64}", identity), "stage_create_identity_invalid")
        journal("stage_created", {"name": alias, "id": identity})
        item = inspect(identity)
        require(item["Id"] == identity and item["State"]["Status"] == "created", "stage_create_unverified")
        require(item["Name"] == "/" + alias and item["Image"] == image
                and item["Config"]["Labels"].get(MARKER) == fingerprint
                and not item["HostConfig"].get("PortBindings")
                and not item["HostConfig"].get("PublishAllPorts"),
                "stage_create_unverified")
        guard()
        journal("stage_start_intent", identity)
        docker("start", identity)
        deadline = time.monotonic() + 90
        while True:
            guard()
            item = inspect(identity)
            require(item["Id"] == identity and item["State"]["Running"], "stage_candidate_not_running")
            verify_staged(item, alias=alias, image=image, fingerprint=fingerprint, networks=networks)
            require(item["Config"]["Env"] == body["Env"]
                    and item["HostConfig"].get("Binds") == body["HostConfig"].get("Binds")
                    and item["HostConfig"]["RestartPolicy"] == body["HostConfig"]["RestartPolicy"]
                    and all(item["NetworkSettings"]["Networks"][network]["NetworkID"] == endpoint["NetworkID"]
                            for network, endpoint in body["NetworkingConfig"]["EndpointsConfig"].items()),
                    "stage_configuration_changed")
            if item["State"]["Health"]["Status"] == "healthy":
                break
            require(time.monotonic() < deadline, "stage_health_timeout")
            time.sleep(1)
        journal("stage_healthy", {"name": alias, "id": identity})
        candidates[alias] = identity
    return candidates
