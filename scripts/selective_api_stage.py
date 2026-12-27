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
    return create_staged_models(models, fingerprint, docker=docker, create=create,
                                inspect=inspect, guard=guard, journal=journal)


def create_staged_models(models, fingerprint, *, docker, create, inspect, guard, journal):
    """Create candidates in dependency order without changing ingress."""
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


def verify_stage_receipt(journal, originals, *, fingerprint, inspect):
    """Validate a completed staging journal while the caller holds the release lock."""
    from scripts.selective_api_stage_models import BUNDLE
    from scripts.selective_recovery_0138_inventory import SOURCE_SHA

    rows = [(row["event"], row["detail"]) for row in journal.read()]
    require(journal.fingerprint == fingerprint, "stage_receipt_fingerprint_changed")
    require(rows[-1][0] == "staged_without_traffic", "stage_receipt_not_ready")
    candidates = rows[-1][1]
    require(isinstance(candidates, dict) and set(candidates) == {API_ALIAS, PROXY_ALIAS},
            "stage_receipt_candidates_invalid")
    identities = list(candidates.values())
    require(all(isinstance(identity, str) and re.fullmatch(r"[0-9a-f]{64}", identity)
                for identity in identities)
            and len(set(identities)) == 2 and not set(identities).intersection(originals),
            "stage_receipt_identity_invalid")
    expected = [
        ("prepared", {"mode": "stage", "source_sha": SOURCE_SHA, "bundle": BUNDLE,
                      "originals": list(originals)}),
        ("proxy_bundle_intent", BUNDLE),
        ("proxy_bundle_ready", BUNDLE),
    ]
    for alias in (API_ALIAS, PROXY_ALIAS):
        identity = candidates[alias]
        detail = {"name": alias, "id": identity}
        expected.extend([
            ("stage_create_intent", alias), ("stage_created", detail),
            ("stage_start_intent", identity), ("stage_healthy", detail),
        ])
    expected.append(("staged_without_traffic", candidates))
    require(rows == expected, "stage_receipt_sequence_changed")

    verify_stage_health(candidates, fingerprint=fingerprint, inspect=inspect)
    return candidates


def verify_stage_health(candidates, *, fingerprint, inspect):
    for alias, image, networks in (
        (API_ALIAS, CANDIDATES["api"], {API_NETWORK}),
        (PROXY_ALIAS, PROXY_IMAGE, {API_NETWORK, EDGE_NETWORK}),
    ):
        identity = candidates[alias]
        item = inspect(identity)
        require(item["Id"] == identity and item["State"]["Running"]
                and item["State"].get("Health", {}).get("Status") == "healthy",
                "stage_receipt_candidate_unhealthy")
        verify_staged(item, alias=alias, image=image, fingerprint=fingerprint, networks=networks)
