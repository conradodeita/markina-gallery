"""Read-only Oracle inventory for the 0138 selective recovery candidate."""

import hashlib
import json
import re
import socket
import subprocess
import sys
import urllib.error
import urllib.request

SOURCE_SHA = "31b8396decc86cacef1947eb267b90f5d3828260"
CANDIDATES = {
    "api": "sha256:67fd42e2ee7f7af6adcb387984d3996ca6dde9ff952ecae1c32861fd6d24cab2",
    "backup-worker": "sha256:194eed8f9c26da0d001b5b3f6a5407f0e715dc4c03192ad2c469521f716ba55a",
}
SERVICES = (
    "markina-gallery-api-1", "markina-gallery-web-1", "markina-gallery-worker-1",
    "markina-gallery-nginx-1", "markina-gallery-db-1",
)
HTTP = {
    "https://pickyourpic.com.br/photographer-signup": 200,
    "https://pickyourpic.com.br/api/auth/photographer-signup/config": 404,
    "https://markina.pickyourpic.com.br/api/health": 200,
}


class InventoryError(RuntimeError):
    pass


def require(condition, code):
    if not condition:
        raise InventoryError(code)


def canonical_hash(data):
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def docker(*args):
    return json.loads(subprocess.check_output(
        ["/usr/bin/docker", "--host", "unix:///var/run/docker.sock", *args],
        stderr=subprocess.DEVNULL, timeout=25,
    ))


def capture(inspect):
    services = inspect("container", "inspect", *SERVICES)
    require([item["Name"] for item in services] == ["/" + name for name in SERVICES], "runtime_scope")
    bindings = []
    for item in services:
        state = item["State"]
        require(state["Running"] and state["Health"]["Status"] == "healthy", "runtime_unhealthy")
        bindings.append({
            "name": item["Name"], "container": item["Id"], "image": item["Image"],
            "started_at": state["StartedAt"], "configuration": canonical_hash(item["Config"]),
            "host_configuration": canonical_hash(item["HostConfig"]),
            "mounts": canonical_hash(item["Mounts"]),
            "networks": canonical_hash(item["NetworkSettings"]["Networks"]),
        })
    require(not services[0]["HostConfig"].get("PortBindings"), "api_port_scope")
    require(any(mount["Destination"] == "/run/secrets/pyp-turnstile" and not mount["RW"]
                for mount in services[0]["Mounts"]), "turnstile_mount")
    for kind, expected_image in CANDIDATES.items():
        image, = inspect("image", "inspect", f"pyp-private-stage-{kind}:{SOURCE_SHA}")
        labels = image["Config"]["Labels"]
        require(
            image["Id"] == expected_image and image["Os"] == "linux" and image["Architecture"] == "arm64"
            and labels["org.opencontainers.image.revision"] == SOURCE_SHA
            and labels["com.markina-gallery.build-target"] == kind,
            "candidate_identity",
        )
    return bindings


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def status(url):
    try:
        with urllib.request.build_opener(NoRedirect()).open(url, timeout=12) as response:
            return response.status
    except urllib.error.HTTPError as error:
        with error:
            return error.code


def inventory(support_sha, inspect=docker, probe=status):
    require(re.fullmatch(r"[0-9a-f]{40}", support_sha), "support_sha")
    before = capture(inspect)
    observed = {url: probe(url) for url in HTTP}
    require(observed == HTTP, "public_routes")
    require(before == capture(inspect), "runtime_drift")
    receipt = {
        "status": "inventory_verified", "source_sha": SOURCE_SHA, "support_sha": support_sha,
        "api_active_image": before[0]["image"], "candidate_images": CANDIDATES, "http": observed,
    }
    return {**receipt, "fingerprint": canonical_hash({"receipt": receipt, "bindings": before})}


def main():
    try:
        require(len(sys.argv) == 2, "support_sha")
        require(socket.gethostname().split(".")[0] == "clearbudget-vnic", "host_identity")
        print(json.dumps(inventory(sys.argv[1]), sort_keys=True))
    except InventoryError as error:
        print(json.dumps({"status": "refused", "error": str(error)}))
        return 1
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError):
        print('{"status":"refused","error":"inventory_unavailable"}')
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
