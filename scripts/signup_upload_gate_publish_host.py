"""Publish the pinned signup upload gate on the active Oracle API."""

import hashlib
import json
import os
import sys
import time
from pathlib import Path

from scripts.first_access_publish_host import verify_routes
from scripts.first_access_stage_host import inspect, inspect_one
from scripts.owner_wallet_release_docker import (
    WalletDockerHost,
    create_container,
    reload_existing_proxy,
)
from scripts.owner_wallet_release_journal import ReleaseJournal
from scripts.owner_wallet_release_stage import docker
from scripts.selective_api_stage_host import Approval
from scripts.selective_api_stage_models import API_NETWORK, model
from scripts.signup_address_web_publish import replace_service

API = "api-automatic-subdomain-c2c6fe53"
PROXY = "proxy-automatic-subdomain-c2c6fe53"
PEERS = ("web-automatic-subdomain-c2c6fe53", PROXY, "markina-gallery-worker-1")
WILDCARD = "https://estudio-teste-de-subdominio.pickyourpic.com.br"
STATE = Path("/var/lib/markina-gallery/deploy-state/signup-upload-gate")
SHA = "07c4aa85504e33d451259bb4aa46cac7a0da9d1e"
BASE = "sha256:fba7a54dba8bfb66fddd5679966687131756135d7607d2f55d1ace7138afea05"
IMAGE = "sha256:d7b4f32464c91f5153aa2b2c7b098e78a09cc79af75f250c2adf3e6e2756fae2"
MODULE = "307a1e5a28641c3e26ee4b00cb818568debb46c65fc0f12fa473bc62c97d59df"
MODULE_PATH = "/app/app/photographer_onboarding.py"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


class UploadApproval(Approval):
    workflow = ".github/workflows/signup-upload-gate-publish.yml"
    operation = "publish"
    product_sha = SHA
    product_ci = 52939222141

    def run_title(self):
        return f"Signup upload gate publish {self.selection['fingerprint']}"


def service_record(name):
    item, = inspect("container", "inspect", name)
    state = item["State"]
    require(item["Name"] == "/" + name and state["Running"]
            and state["Health"]["Status"] == "healthy", "upload_gate_runtime_changed")
    configuration = [item["Config"], item["HostConfig"], item["Mounts"], item["NetworkSettings"]["Networks"]]
    return {
        "id": item["Id"], "image": item["Image"], "started": state["StartedAt"],
        "configuration": hashlib.sha256(json.dumps(configuration, sort_keys=True).encode()).hexdigest(),
    }


def fingerprint_of(inventory):
    services = {
        name: [record[key] for key in ("id", "image", "started", "configuration")]
        for name, record in inventory["services"].items()
    }
    return digest({**inventory, "services": services})


def inventory():
    services = {name: service_record(name) for name in (API, *PEERS)}
    require(services[API]["image"] == BASE, "upload_gate_base_changed")
    original, candidate = json.loads(docker("image", "inspect", BASE, IMAGE))
    require(candidate["Id"] == IMAGE and original["Id"] == BASE
            and (candidate["Os"], candidate["Architecture"]) == ("linux", "arm64")
            and candidate["Config"] == original["Config"]
            and candidate["RootFS"]["Layers"][:-1] == original["RootFS"]["Layers"],
            "upload_gate_image_changed")
    return {"source_sha": SHA, "baseline_image": BASE, "candidate_image": IMAGE,
            "module_sha256": MODULE, "services": services}


def verify(identity, baseline, guard):
    deadline = time.monotonic() + 90
    while True:
        guard()
        item = inspect_one(identity)
        require(item["Name"] == "/" + API and item["State"]["Running"], "upload_gate_api_changed")
        if item["State"]["Health"]["Status"] == "healthy":
            break
        require(time.monotonic() < deadline, "upload_gate_api_unhealthy")
        time.sleep(2)
    peers = {name: service_record(name) for name in PEERS}
    require(all(record == baseline["services"][name] for name, record in peers.items()),
            "upload_gate_peers_changed")
    if item["Image"] == IMAGE:
        require(docker("exec", identity, "sha256sum", MODULE_PATH).decode().split()[0] == MODULE,
                "upload_gate_module_changed")
    proxy_id = peers[PROXY]["id"]
    ip = item["NetworkSettings"]["Networks"][API_NETWORK]["IPAddress"]
    resolved = docker("exec", proxy_id, "getent", "hosts", API).decode().splitlines()
    require({line.split()[0] for line in resolved if line.split()} == {ip}, "upload_gate_dns_changed")
    guard()
    reload_existing_proxy(proxy_id)
    verify_routes({API: identity, PROXY: proxy_id}, api_alias=API, proxy_alias=PROXY, wildcard=WILDCARD)


def main(support):
    try:
        os.umask(0o077)
        line = sys.stdin.buffer.readline(16385)
        require(line.endswith(b"\n") and len(line) <= 16384 and not sys.stdin.buffer.read(1), "invalid_request")
        approval = UploadApproval(json.loads(line), support)
        approval.validate()
        host = WalletDockerHost(approval, STATE)

        def guard():
            host._assert_locked()
            approval.check()

        with host.lock():
            guard()
            fingerprint = approval.selection["fingerprint"]
            baseline = inventory()
            require(fingerprint_of(baseline) == fingerprint, "upload_gate_fingerprint_changed")
            STATE.mkdir(mode=0o700, exist_ok=True)
            journal = ReleaseJournal(STATE, fingerprint)
            journal.begin(baseline)
            replace_service(
                fingerprint, role="api", name=API, image=IMAGE, inventory=inventory, digest=fingerprint_of,
                inspect=inspect_one, create=create_container, docker=docker, guard=guard,
                model=model, verify=lambda identity, observed: verify(identity, observed, guard),
                record=journal.record,
            )
        print('{"status":"published_verified"}')
        return 0
    except Exception:  # noqa: BLE001 - avoid leaking runtime details.
        print('{"status":"refused_or_recovery_required"}')
        return 1
