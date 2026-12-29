"""Read-only Oracle inventory for the automatic-subdomain candidate."""

import hashlib
import json
import re
import subprocess
import sys

REVISION = "c2c6fe53ea3336282aaf56e00bb826fa5190b004"
CANDIDATES = {
    "api": "sha256:fba7a54dba8bfb66fddd5679966687131756135d7607d2f55d1ace7138afea05",
    "web": "sha256:2bb50996141605fbd95614f855060cae8ee274d72c6426483bf7b1cd593d085b",
    "backup-worker": "sha256:43a82dec0129f70935aec9322cbb0077f707eca36215bec1c330c22b50a9f14f",
}
SERVICES = {
    "api-first-access-9f2fa408": "sha256:f39af4956b75d4c005707e2db52bdfa475a3a312c5ffe04f4d14b5ddf993c634",
    "web-first-access-9f2fa408": "sha256:d8523b33844a8865c91d634ae13cbb8c0c54de4bf6445e3d486556fa6f53c98a",
    "markina-gallery-worker-1": "sha256:5c66ae1482a8a4f22bbb03e61b828bf7c9787613830e65a098b90c90b5be1dea",
    "markina-first-access-9f2fa408": "sha256:96868d9fa38f469a86d2f25787e43ee9ad330339d30be260aa9f5a338bb03751",
}
EDGE = "nginx-proxy-manager"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def docker(*args):
    return subprocess.check_output(["docker", *args], stderr=subprocess.DEVNULL, timeout=20)


def require(condition, code):
    if not condition:
        raise ValueError(code)


def snapshot():
    items = json.loads(docker("container", "inspect", *SERVICES, EDGE))
    require(len(items) == len(SERVICES) + 1, "runtime_scope")
    runtime = {}
    for name, item in zip((*SERVICES, EDGE), items, strict=True):
        state = item["State"]
        require(item["Name"] == f"/{name}" and state["Running"], "runtime_identity")
        if name in SERVICES:
            require(item["Image"] == SERVICES[name], "runtime_image")
            require(state["Health"]["Status"] == "healthy", "runtime_health")
            require(not item["HostConfig"].get("PortBindings"), "runtime_ports")
        runtime[name] = {
            "id": item["Id"],
            "image": item["Image"],
            "started_at": state["StartedAt"],
            "configuration": digest([item["Config"], item["HostConfig"], item["Mounts"],
                                     item["NetworkSettings"]["Networks"]]),
        }
    images = {}
    for role, expected in CANDIDATES.items():
        item, = json.loads(docker("image", "inspect", f"pyp-private-stage-{role}:{REVISION}"))
        labels = item["Config"]["Labels"]
        require(item["Id"] == expected and (item["Os"], item["Architecture"]) == ("linux", "arm64"),
                "candidate_image")
        require(labels["org.opencontainers.image.revision"] == REVISION
                and labels["com.markina-gallery.build-target"] == role, "candidate_labels")
        images[role] = expected
    routes = {}
    for path in ("/data/nginx/custom/http_top.conf", "/data/nginx/custom/server_dead.conf",
                 "/data/nginx/proxy_host/3.conf"):
        routes[path] = hashlib.sha256(docker("exec", EDGE, "cat", path)).hexdigest()
    return {"source_sha": REVISION, "services": runtime, "candidate_images": images, "edge_files": routes}


def main(expected_fingerprint=None):
    try:
        require(expected_fingerprint is None or re.fullmatch(r"[a-f0-9]{64}", expected_fingerprint),
                "invalid_fingerprint")
        inventory = snapshot()
        require(inventory == snapshot(), "inventory_drift")
        fingerprint = digest(inventory)
        if expected_fingerprint is not None:
            require(fingerprint == expected_fingerprint, "fingerprint_changed")
    except (ValueError, KeyError, TypeError, subprocess.SubprocessError, OSError):
        print(json.dumps({"status": "refused"}))
        return 1
    status = "inventory_verified" if expected_fingerprint is None else "preparation_verified"
    print(json.dumps({"status": status, "fingerprint": fingerprint, **inventory},
                     sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]) if len(sys.argv) <= 2 else 1)
