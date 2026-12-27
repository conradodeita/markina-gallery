"""Stage the first-access API, web and proxy without publishing routes."""

import json
import os
import sys
from pathlib import Path

from scripts.first_access_release_models import (
    API_ALIAS,
    EDGE_FILES,
    IMAGES,
    PRODUCT_SHA,
    PROXY_ALIAS,
    WEB_ALIAS,
    edge_inputs,
    first_access_models,
    proxy_inputs,
    release_inventory,
)
from scripts.login_photo_release_execute import ensure_root
from scripts.owner_wallet_release_docker import WalletDockerHost, create_container
from scripts.owner_wallet_release_journal import ReleaseJournal
from scripts.owner_wallet_release_stage import docker
from scripts.selective_api_oracle_edge import NPM_NAME
from scripts.selective_api_stage import create_staged_models
from scripts.selective_api_stage_host import Approval
from scripts.selective_api_stage_models import (
    API_NETWORK,
    EDGE_NETWORK,
    PROXY_IMAGE,
    PROXY_MOUNTS,
    require,
)
from scripts.selective_recovery_0138_inventory import HTTP, status

STATE = Path("/var/lib/markina-gallery/deploy-state/first-access-release")


class FirstAccessStageApproval(Approval):
    workflow = ".github/workflows/first-access-stage.yml"
    operation = "stage"
    product_sha = PRODUCT_SHA
    product_ci = 52127397023

    def run_title(self):
        return f"First access stage {self.selection['fingerprint']}"


def inspect(*args):
    return json.loads(docker(*args))


def inspect_one(identity):
    item, = inspect("container", "inspect", identity)
    require(item["Id"] == identity, "first_access_container_identity_changed")
    return item


def verify_public_open():
    require(all(status(url) == 200 for url in HTTP), "first_access_public_contract_changed")


def stage(approval):
    fingerprint = approval.selection["fingerprint"]
    host = WalletDockerHost(approval, STATE)

    def guard():
        host._assert_locked()
        approval.check()

    with host.lock():
        guard()
        inventory = release_inventory(inspect)
        require(inventory["fingerprint"] == fingerprint, "first_access_inventory_changed")
        verify_public_open()
        original = {role: inspect_one(inventory["services"][role]["id"]) for role in ("api", "web", "proxy")}
        bodies = first_access_models(original["api"], original["web"], original["proxy"], fingerprint)
        config = proxy_inputs({
            name: docker("exec", original["proxy"]["Id"], "cat", path) for name, path in PROXY_MOUNTS.items()
        })
        for name in EDGE_FILES:
            edge_inputs(name, docker("exec", NPM_NAME, "cat", f"/data/nginx/{name}"))
        require(release_inventory(inspect) == inventory, "first_access_inventory_changed")
        guard()
        ensure_root(STATE)
        journal = ReleaseJournal(STATE, fingerprint)
        journal.begin(inventory)
        directory = STATE / (fingerprint + "-proxy")
        journal.record("first_access_proxy_bundle_intent", directory.name)
        directory.mkdir(mode=0o700)
        for name, data in config.items():
            with (directory / name).open("xb") as stream:
                stream.write(data)
        host_config = bodies["proxy"]["HostConfig"]
        host_config.pop("Mounts", None)
        host_config["Binds"] = [f"{directory / name}:{path}:ro" for name, path in PROXY_MOUNTS.items()]
        models = (
            (API_ALIAS, IMAGES["api"], {API_NETWORK}, bodies["api"]),
            (WEB_ALIAS, IMAGES["web"], {API_NETWORK}, bodies["web"]),
            (PROXY_ALIAS, PROXY_IMAGE, {API_NETWORK, EDGE_NETWORK}, bodies["proxy"]),
        )
        candidates = create_staged_models(
            models, fingerprint, docker=docker, create=create_container, inspect=inspect_one,
            guard=guard, journal=journal.record,
        )
        guard()
        docker("exec", candidates[PROXY_ALIAS], "nginx", "-t")
        for path in ("/photographer-signup", "/api/auth/photographer-signup/config"):
            found = docker(
                "exec", candidates[API_ALIAS], "curl", "--silent", "--show-error", "--noproxy", "*",
                "--max-time", "8", "--output", "/dev/null", "--write-out", "%{http_code}",
                "--header", "Host: pickyourpic.com.br", f"http://{PROXY_ALIAS}:80" + path, timeout=12,
            )
            require(found == b"200", "first_access_private_contract_changed")
        verify_public_open()
        require(release_inventory(inspect) == inventory, "first_access_runtime_changed")
        guard()
        journal.record("first_access_staged_without_traffic", candidates)
        return {"status": "first_access_staged_without_traffic", "fingerprint": fingerprint,
                "candidates": candidates}


def main(support):
    try:
        os.umask(0o077)
        line = sys.stdin.buffer.readline(16385)
        require(line.endswith(b"\n") and len(line) <= 16384 and not sys.stdin.buffer.read(1),
                "first_access_stage_request_invalid")
        approval = FirstAccessStageApproval(json.loads(line), support)
        approval.validate()
        print(json.dumps(stage(approval), sort_keys=True))
        return 0
    except Exception:  # noqa: BLE001 - redact runtime details.
        print('{"status":"refused","error":"first_access_stage_failed"}')
        return 1
