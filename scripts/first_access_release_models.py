"""Project the first-access release from the published signup runtime."""

from scripts.selective_api_proxy_bundle import FILES, digest
from scripts.selective_api_stage_models import API_NETWORK, EDGE_NETWORK, model, require
from scripts.selective_recovery_0138_inventory import canonical_hash
from scripts.signup_operational_inventory import SERVICES as SIGNUP_SERVICES
from scripts.signup_operational_proxy import SIGNUP_PROXY_ALIAS, SIGNUP_UPSTREAM

PRODUCT_SHA = "9f2fa4083835df87e84378866c56685c20ee50da"
REVISION = PRODUCT_SHA[:8]
API_ALIAS = "api-first-access-" + REVISION
WEB_ALIAS = "web-first-access-" + REVISION
PROXY_ALIAS = "markina-first-access-" + REVISION
ACTIVE_WEB = "markina-gallery-web-1"
ACTIVE_WEB_IMAGE = "sha256:5110a678727651b3a0718aabcf274affa66a7a12951a50b9a3feda6ab645566b"
ACTIVE_PROXY_CONFIG = "0fc025beedfac5a3c384948ef369fb202a021879271c1a9a38d692eb6c7b84ab"
IMAGES = {
    "api": "sha256:f39af4956b75d4c005707e2db52bdfa475a3a312c5ffe04f4d14b5ddf993c634",
    "web": "sha256:d8523b33844a8865c91d634ae13cbb8c0c54de4bf6445e3d486556fa6f53c98a",
}
SERVICES = {
    "api": SIGNUP_SERVICES["api"][0] + "-signup",
    "web": ACTIVE_WEB,
    "proxy": SIGNUP_PROXY_ALIAS,
    "worker": SIGNUP_SERVICES["worker"][0],
}
ACTIVE_IMAGES = {
    "api": SIGNUP_SERVICES["api"][1],
    "web": ACTIVE_WEB_IMAGE,
    "proxy": SIGNUP_SERVICES["proxy"][1],
    "worker": SIGNUP_SERVICES["worker"][1],
}
PROXY_FILES = {
    "nginx.conf": FILES["nginx.conf"], "mime.types": FILES["mime.types"],
    "default.conf": ACTIVE_PROXY_CONFIG,
}


def proxy_inputs(source):
    require(set(source) == set(PROXY_FILES)
            and all(digest(source[name]) == expected for name, expected in PROXY_FILES.items()),
            "first_access_proxy_source_changed")
    current = source["default.conf"]
    old_web = b"set $markina_web http://web:3000;"
    require(current.count(SIGNUP_UPSTREAM) == 2 and current.count(old_web) == 2,
            "first_access_proxy_upstreams_changed")
    new_api = f"proxy_pass http://{API_ALIAS}:8000;".encode()
    new_web = f"set $markina_web http://{WEB_ALIAS}:3000;".encode()
    return {**source, "default.conf": current.replace(SIGNUP_UPSTREAM, new_api).replace(old_web, new_web)}


def release_inventory(inspect):
    """Return a receipt without disclosing configuration or credentials."""
    items = inspect("container", "inspect", *SERVICES.values())
    require(len(items) == len(SERVICES), "first_access_inventory_scope_changed")
    runtime = {}
    for (role, name), item in zip(SERVICES.items(), items, strict=True):
        state = item["State"]
        require(item["Name"] == "/" + name and item["Image"] == ACTIVE_IMAGES[role]
                and state["Running"] and state.get("Health", {}).get("Status") == "healthy"
                and not item["HostConfig"].get("PortBindings"), "first_access_runtime_changed")
        runtime[role] = {
            "name": name, "id": item["Id"], "image": item["Image"], "started_at": state["StartedAt"],
            "configuration": canonical_hash({
                "config": item["Config"], "host": item["HostConfig"],
                "networks": item["NetworkSettings"]["Networks"], "mounts": item["Mounts"],
            }),
        }
    for role, expected in IMAGES.items():
        image, = inspect("image", "inspect", f"pyp-private-stage-{role}:{PRODUCT_SHA}")
        labels = image["Config"]["Labels"]
        require(image["Id"] == expected and (image["Os"], image["Architecture"]) == ("linux", "arm64")
                and labels["org.opencontainers.image.revision"] == PRODUCT_SHA
                and labels["com.markina-gallery.build-target"] == role, "first_access_image_changed")
    receipt = {"source_sha": PRODUCT_SHA, "services": runtime, "candidate_images": IMAGES}
    return {**receipt, "fingerprint": canonical_hash(receipt)}


def first_access_models(api, web, proxy, fingerprint):
    """Keep active environment and networking while assigning private aliases."""
    for role, original in (("api", api), ("web", web), ("proxy", proxy)):
        require(original["Name"] == "/" + SERVICES[role] and original["Image"] == ACTIVE_IMAGES[role]
                and not original["HostConfig"].get("PortBindings"), "first_access_runtime_changed")
    require(any(mount["Destination"] == "/run/secrets/pyp-turnstile" and not mount["RW"]
                for mount in api["Mounts"]), "first_access_turnstile_mount_missing")
    return {
        "api": model(api, image=IMAGES["api"], alias=API_ALIAS, networks={API_NETWORK}, fingerprint=fingerprint),
        "web": model(web, image=IMAGES["web"], alias=WEB_ALIAS, networks={API_NETWORK}, fingerprint=fingerprint),
        "proxy": model(proxy, image=ACTIVE_IMAGES["proxy"], alias=PROXY_ALIAS,
                       networks={API_NETWORK, EDGE_NETWORK}, fingerprint=fingerprint),
    }


EDGE_FILES = {
    "custom/http_top.conf": (
        "4c70fe21c2704b1d16d168815e8549e475fc97ddd91f88dfae7148e49a2889f3",
        "proxy_pass http://", 2,
    ),
    "custom/server_dead.conf": (
        "0a9d3d31c96ecc2920920c5a467a721660a219ea834a2859bd55c34fe868796e",
        "set $pyp_signup_upstream ", 1,
    ),
}


def edge_inputs(name, source):
    require(name in EDGE_FILES, "first_access_edge_scope_changed")
    checksum, prefix, count = EDGE_FILES[name]
    old = f"{prefix}{SIGNUP_PROXY_ALIAS}:80".encode()
    new = f"{prefix}{PROXY_ALIAS}:80".encode()
    require(digest(source) == checksum and source.count(old) == count, "first_access_edge_source_changed")
    return source.replace(old, new)
