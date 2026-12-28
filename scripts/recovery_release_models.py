"""Project the first-access release from the published signup runtime."""

from scripts.first_access_release_models import ACTIVE_IMAGES as PREVIOUS_IMAGES
from scripts.first_access_release_models import API_ALIAS as PREVIOUS_API
from scripts.first_access_release_models import IMAGES as PREVIOUS_CANDIDATES
from scripts.first_access_release_models import PROXY_ALIAS as PREVIOUS_PROXY
from scripts.first_access_release_models import WEB_ALIAS as PREVIOUS_WEB
from scripts.selective_api_proxy_bundle import FILES, digest
from scripts.selective_api_stage_models import API_NETWORK, EDGE_NETWORK, model, require
from scripts.selective_recovery_0138_inventory import canonical_hash

PRODUCT_SHA = "57ce3d3e19d607509c31a4b9e55c44ca15290b34"
WEB_SHA = "ad5b4aea8abd3567a82e84ba226d3d88ad8d2b85"
REVISION = WEB_SHA[:8]
API_ALIAS = "api-recovery-" + REVISION
WEB_ALIAS = "web-recovery-" + REVISION
PROXY_ALIAS = "markina-recovery-" + REVISION
SIGNUP_UPSTREAM = f"proxy_pass http://{PREVIOUS_API}:8000;".encode()

ACTIVE_PROXY_CONFIG = "04d0054ed171f9ebc71a3f43fc538deb4f2b0731b93b89b42e8f5f65121ea813"
IMAGES = {
    "api": "sha256:f3604ba3075e79b9f76eb9731489fafb7ad9092a6afcff274f51e53e653adfca",
    "web": "sha256:97e4ea7eec0ca036c647eb32e45e0314cd190fd312162a02cbb143fc03a7de2b",
}
SERVICES = {
    "api": PREVIOUS_API,
    "web": PREVIOUS_WEB,
    "proxy": PREVIOUS_PROXY,
    "worker": "markina-gallery-worker-1",
}
ACTIVE_IMAGES = {
    "api": PREVIOUS_CANDIDATES["api"],
    "web": PREVIOUS_CANDIDATES["web"],
    "proxy": PREVIOUS_IMAGES["proxy"],
    "worker": PREVIOUS_IMAGES["worker"],
}
PROXY_FILES = {
    "nginx.conf": FILES["nginx.conf"], "mime.types": FILES["mime.types"],
    "default.conf": ACTIVE_PROXY_CONFIG,
}


def proxy_inputs(source):
    require(set(source) == set(PROXY_FILES)
            and all(digest(source[name]) == expected for name, expected in PROXY_FILES.items()),
            "recovery_proxy_source_changed")
    current = source["default.conf"]
    old_web = f"set $markina_web http://{PREVIOUS_WEB}:3000;".encode()
    require(current.count(SIGNUP_UPSTREAM) == 2 and current.count(old_web) == 2,
            "recovery_proxy_upstreams_changed")
    new_api = f"proxy_pass http://{API_ALIAS}:8000;".encode()
    new_web = f"set $markina_web http://{WEB_ALIAS}:3000;".encode()
    return {**source, "default.conf": current.replace(SIGNUP_UPSTREAM, new_api).replace(old_web, new_web)}


def release_inventory(inspect):
    """Return a receipt without disclosing configuration or credentials."""
    items = inspect("container", "inspect", *SERVICES.values())
    require(len(items) == len(SERVICES), "recovery_inventory_scope_changed")
    runtime = {}
    for (role, name), item in zip(SERVICES.items(), items, strict=True):
        state = item["State"]
        require(item["Name"] == "/" + name and item["Image"] == ACTIVE_IMAGES[role]
                and state["Running"] and state.get("Health", {}).get("Status") == "healthy"
                and not item["HostConfig"].get("PortBindings"), "recovery_runtime_changed")
        runtime[role] = {
            "name": name, "id": item["Id"], "image": item["Image"], "started_at": state["StartedAt"],
            "configuration": canonical_hash({
                "config": item["Config"], "host": item["HostConfig"],
                "networks": item["NetworkSettings"]["Networks"], "mounts": item["Mounts"],
            }),
        }
    for role, expected in IMAGES.items():
        revision = WEB_SHA if role == "web" else PRODUCT_SHA
        image, = inspect("image", "inspect", f"pyp-private-stage-{role}:{revision}")
        labels = image["Config"]["Labels"]
        require(image["Id"] == expected and (image["Os"], image["Architecture"]) == ("linux", "arm64")
                and labels["org.opencontainers.image.revision"] == revision
                and labels["com.markina-gallery.build-target"] == role, "recovery_image_changed")
    receipt = {"source_sha": PRODUCT_SHA, "web_sha": WEB_SHA, "services": runtime, "candidate_images": IMAGES}
    return {**receipt, "fingerprint": canonical_hash(receipt)}


def recovery_models(api, web, proxy, fingerprint):
    """Keep active environment and networking while assigning private aliases."""
    for role, original in (("api", api), ("web", web), ("proxy", proxy)):
        require(original["Name"] == "/" + SERVICES[role] and original["Image"] == ACTIVE_IMAGES[role]
                and not original["HostConfig"].get("PortBindings"), "recovery_runtime_changed")
    require(any(mount["Destination"] == "/run/secrets/pyp-turnstile" and not mount["RW"]
                for mount in api["Mounts"]), "recovery_turnstile_mount_missing")
    return {
        "api": model(api, image=IMAGES["api"], alias=API_ALIAS, networks={API_NETWORK}, fingerprint=fingerprint),
        "web": model(web, image=IMAGES["web"], alias=WEB_ALIAS, networks={API_NETWORK}, fingerprint=fingerprint),
        "proxy": model(proxy, image=ACTIVE_IMAGES["proxy"], alias=PROXY_ALIAS,
                       networks={API_NETWORK, EDGE_NETWORK}, fingerprint=fingerprint),
    }


EDGE_FILES = {
    "custom/http_top.conf": (
        "151af6c90eb473052c1a480f1bd446328953728531eed565178cde4395d38622",
        "proxy_pass http://", 2,
    ),
    "custom/server_dead.conf": (
        "379940986011847e0e769cbcb8017e998fc5ad31debcd30aa86c15e58bdcad8e",
        "set $pyp_signup_upstream ", 1,
    ),
}


def edge_inputs(name, source):
    require(name in EDGE_FILES, "recovery_edge_scope_changed")
    checksum, prefix, count = EDGE_FILES[name]
    old = f"{prefix}{PREVIOUS_PROXY}:80".encode()
    new = f"{prefix}{PROXY_ALIAS}:80".encode()
    require(digest(source) == checksum and source.count(old) == count, "recovery_edge_source_changed")
    return source.replace(old, new)
