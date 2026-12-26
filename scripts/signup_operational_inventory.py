"""Project an exact, read-only signup configuration inventory from Docker metadata."""

import copy

from scripts.selective_api_proxy_bundle import PROXY_ALIAS
from scripts.selective_api_stage_models import API_ALIAS, API_NETWORK, EDGE_NETWORK, PROXY_IMAGE, require
from scripts.selective_recovery_0138_inventory import CANDIDATES, canonical_hash
from scripts.signup_operational_environment import signup_environment

WORKER_IMAGE = "sha256:5c66ae1482a8a4f22bbb03e61b828bf7c9787613830e65a098b90c90b5be1dea"
WORKER_NAME = "markina-gallery-worker-1"
SERVICES = {
    "api": (API_ALIAS, CANDIDATES["api"], {API_NETWORK}),
    "worker": (WORKER_NAME, WORKER_IMAGE, {API_NETWORK}),
    "proxy": (PROXY_ALIAS, PROXY_IMAGE, {API_NETWORK, EDGE_NETWORK}),
}


def project_signup_release(inspect):
    """Return a sanitized inventory and in-memory environment projections."""
    items = inspect("container", "inspect", *(entry[0] for entry in SERVICES.values()))
    require(len(items) == len(SERVICES), "signup_inventory_scope_changed")
    records = {}
    projected = {}
    for (role, (name, image, networks)), item in zip(SERVICES.items(), items, strict=True):
        state = item["State"]
        host = item["HostConfig"]
        actual_networks = item["NetworkSettings"]["Networks"]
        require(item["Name"] == "/" + name and item["Image"] == image
                and state["Running"] and state.get("Health", {}).get("Status") == "healthy"
                and not host.get("Privileged") and not host.get("PortBindings")
                and not host.get("PublishAllPorts") and set(actual_networks) == networks,
                "signup_inventory_runtime_changed")
        records[role] = {
            "name": name, "id": item["Id"], "image": image, "started_at": state["StartedAt"],
            "configuration_hash": canonical_hash({
                "config": item["Config"], "host": host, "networks": actual_networks,
                "mounts": item["Mounts"],
            }),
        }
        if role == "proxy":
            continue
        if role == "api":
            require(any(mount["Destination"] == "/run/secrets/pyp-turnstile" and not mount["RW"]
                        for mount in item["Mounts"]), "signup_turnstile_mount_missing")
        projected[role] = copy.deepcopy(item["Config"])
        current = projected[role]["Env"]
        require(current.count("APP_ENV=production") == 1, "signup_environment_not_production")
        projected[role]["Env"] = signup_environment(role, current)
        records[role]["proposed_configuration_hash"] = canonical_hash(projected[role])
    return {"services": records, "fingerprint": canonical_hash(records)}, projected
