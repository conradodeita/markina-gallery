"""Read-only inventory for the signup-address frontend release."""

import hashlib
import json
import subprocess

from scripts.automatic_subdomain_inventory import digest, require

SHA = "2270210fa3e018767330abb40a0c1e8ab3076769"
IMAGE = "sha256:1249f5bd28c716388a123327ee7019034c559796a2408512d649cd58c08dd5f9"
WEB = "web-automatic-subdomain-c2c6fe53"
PROXY = "proxy-automatic-subdomain-c2c6fe53"
PEERS = ("api-automatic-subdomain-c2c6fe53", "markina-gallery-worker-1", PROXY, "nginx-proxy-manager")


def docker(*args):
    return subprocess.check_output(["docker", *args], stderr=subprocess.DEVNULL, timeout=20)


def inventory():
    records = {}
    for name in (WEB, *PEERS):
        item, = json.loads(docker("container", "inspect", name))
        state = item["State"]
        require(item["Name"] == "/" + name and state["Running"], "runtime_changed")
        if name != "nginx-proxy-manager":
            require(state["Health"]["Status"] == "healthy", "runtime_unhealthy")
        records[name] = {
            "id": item["Id"], "image": item["Image"], "started_at": state["StartedAt"],
            "configuration": digest([item["Config"], item["HostConfig"], item["Mounts"],
                                     item["NetworkSettings"]["Networks"]]),
        }
    config = docker("exec", PROXY, "cat", "/etc/nginx/conf.d/default.conf")
    require(config.count(f"set $markina_web http://{WEB}:3000;".encode()) == 2, "proxy_upstream_changed")
    image, = json.loads(docker("image", "inspect", f"pyp-private-stage-web:{SHA}"))
    labels = image["Config"]["Labels"]
    require(image["Id"] == IMAGE and (image["Os"], image["Architecture"]) == ("linux", "arm64")
            and labels["org.opencontainers.image.revision"] == SHA
            and labels["com.markina-gallery.build-target"] == "web", "candidate_image_changed")
    return {"source_sha": SHA, "candidate_image": IMAGE, "services": records,
            "proxy_configuration": hashlib.sha256(config).hexdigest()}


if __name__ == "__main__":
    try:
        observed = inventory()
        require(observed == inventory(), "inventory_drift")
    except (ValueError, KeyError, OSError, subprocess.SubprocessError):
        raise SystemExit("Frontend inventory refused.") from None
    print(json.dumps({**observed, "fingerprint": digest(observed)}, sort_keys=True))
