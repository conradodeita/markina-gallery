"""Build inert candidate models from the reviewed Oracle API and proxy."""

import copy
import json
import re
from pathlib import Path

from scripts.selective_api_proxy_bundle import (
    FILES,
    MAX_FILE_BYTES,
    PROXY_ALIAS,
    digest,
)
from scripts.selective_api_webhook_cutover import CANDIDATE_URL, ORIGINAL_URL
from scripts.selective_recovery_0138_inventory import CANDIDATES, canonical_hash

API_ALIAS = "api-31b8396d"
IMAGE_BEFORE = "sha256:ad92bbbdbee538f8e49ac22cbe6f5db652023e0f0cfff5f6a9ac4ff94e2adc8e"
PROXY_IMAGE = "sha256:96868d9fa38f469a86d2f25787e43ee9ad330339d30be260aa9f5a338bb03751"
BUNDLE = "e9f9ac902ac7c8ff2af761b0c5996fa936f272f3cc94440cfcfd7a911e5ef5d1"
API_NETWORK = "markina-gallery_internal"
EDGE_NETWORK = "npm-network"
MARKER = "io.pickyourpic.selective-api-release"
URL_KEYS = frozenset({
    "WHATSAPP_WEBHOOK_URL", "WHATSAPP_BINDING_LEGACY_A_WEBHOOK_URL",
    "WHATSAPP_BINDING_PILOT_B_WEBHOOK_URL",
})
PROXY_MOUNTS = {
    "nginx.conf": "/etc/nginx/nginx.conf",
    "mime.types": "/etc/nginx/mime.types",
    "default.conf": "/etc/nginx/conf.d/default.conf",
}


class StageError(RuntimeError):
    pass


def require(value, reason):
    if not value:
        raise StageError(reason)


def candidate_environment(values):
    observed = set()
    updated = []
    for setting in values:
        key, sep, value = setting.partition("=")
        if key in URL_KEYS:
            require(sep and key not in observed and value == ORIGINAL_URL, "api_webhook_url_changed")
            observed.add(key)
            updated.append(key + "=" + CANDIDATE_URL)
        else:
            updated.append(setting)
    require(observed == URL_KEYS, "api_webhook_urls_missing")
    return updated


def bundle_mounts(directory: Path):
    require(directory.resolve() == directory and directory.name == BUNDLE, "proxy_bundle_identity_changed")

    def read(name):
        path = directory / name
        require(path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_FILE_BYTES,
                "proxy_bundle_file_invalid")
        return path.read_bytes()

    manifest = json.loads(read("manifest.json"))
    require(canonical_hash(manifest) == BUNDLE and manifest["source"] == FILES
            and manifest["network_alias"] == PROXY_ALIAS
            and set(manifest["output"]) == set(PROXY_MOUNTS), "proxy_bundle_manifest_changed")
    require(all(digest(read(name)) == manifest["output"][name] for name in PROXY_MOUNTS),
            "proxy_bundle_content_changed")
    return [f"{directory / name}:{target}:ro" for name, target in PROXY_MOUNTS.items()]


def model(original, *, image, alias, networks, fingerprint):
    require(re.fullmatch(r"[0-9a-f]{64}", fingerprint), "stage_fingerprint_invalid")
    state = original["State"]
    require(state["Running"] and state["Health"]["Status"] == "healthy", "stage_original_unhealthy")
    config = copy.deepcopy(original["Config"])
    host = copy.deepcopy(original["HostConfig"])
    require(host["Privileged"] is False and host["NetworkMode"] in networks, "stage_host_scope_invalid")
    require(not host.get("PublishAllPorts"), "stage_host_ports_invalid")
    actual = original["NetworkSettings"]["Networks"]
    require(set(actual) == networks, "stage_network_scope_invalid")
    endpoints = {}
    for network, settings in actual.items():
        require(re.fullmatch(r"[0-9a-f]{64}", settings["NetworkID"])
                and not any(settings.get(key) for key in ("IPAMConfig", "Links", "DriverOpts")),
                "stage_network_configuration_invalid")
        endpoints[network] = {"NetworkID": settings["NetworkID"], "Aliases": [alias]}
    labels = {key: value for key, value in config["Labels"].items()
              if not key.startswith("com.docker.compose.")}
    labels[MARKER] = fingerprint
    config.update({"Image": image, "Hostname": alias, "Labels": labels})
    host["PortBindings"] = {}
    host["PublishAllPorts"] = False
    host["RestartPolicy"] = {"Name": "no", "MaximumRetryCount": 0}
    config["HostConfig"] = host
    config["NetworkingConfig"] = {"EndpointsConfig": endpoints}
    return config


def api_model(original, fingerprint):
    require(original["Name"] == "/markina-gallery-api-1" and original["Image"] == IMAGE_BEFORE,
            "stage_api_baseline_changed")
    require(not original["HostConfig"].get("PortBindings"), "stage_api_ports_changed")
    require(any(item["Destination"] == "/run/secrets/pyp-turnstile" and not item["RW"]
                for item in original["Mounts"]), "stage_turnstile_mount_missing")
    config = model(original, image=CANDIDATES["api"], alias=API_ALIAS,
                   networks={API_NETWORK}, fingerprint=fingerprint)
    config["Env"] = candidate_environment(config["Env"])
    return config


def proxy_model(original, fingerprint, directory):
    require(original["Name"] == "/markina-gallery-nginx-1" and original["Image"] == PROXY_IMAGE,
            "stage_proxy_baseline_changed")
    config = model(original, image=PROXY_IMAGE, alias=PROXY_ALIAS,
                   networks={API_NETWORK, EDGE_NETWORK}, fingerprint=fingerprint)
    host = config["HostConfig"]
    host.pop("Mounts", None)
    host["Binds"] = bundle_mounts(directory)
    return config

def verify_staged(item, *, alias, image, fingerprint, networks):
    state = item["State"]
    settings = item["NetworkSettings"]["Networks"]
    require(item["Name"] == "/" + alias and item["Image"] == image
            and item["Config"]["Labels"].get(MARKER) == fingerprint
            and set(settings) == networks and not item["HostConfig"].get("PortBindings")
            and not item["HostConfig"].get("PublishAllPorts")
            and all(alias in endpoint["Aliases"]
                    and not {"api", "nginx", "markina-homolog-nginx"}.intersection(endpoint["Aliases"])
                    for endpoint in settings.values())
            and not state.get("OOMKilled") and item["RestartCount"] == 0,
            "staged_identity_changed")
