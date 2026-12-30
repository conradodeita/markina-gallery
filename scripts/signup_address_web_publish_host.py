"""Protected Oracle entry point for the signup frontend publication."""

import json
import os
import sys
import time
from pathlib import Path

from scripts.first_access_stage_host import inspect_one
from scripts.owner_wallet_release_docker import WalletDockerHost, create_container
from scripts.owner_wallet_release_journal import ReleaseJournal
from scripts.owner_wallet_release_stage import docker
from scripts.selective_api_stage_host import Approval
from scripts.selective_recovery_0138_inventory import status
from scripts.signup_address_web_inventory import (
    PEERS,
    PROXY,
    SHA,
    WEB,
    digest,
    inventory,
    require,
)
from scripts.signup_address_web_publish import replace_frontend

STATE = Path("/var/lib/markina-gallery/deploy-state/signup-address-web")


class WebApproval(Approval):
    workflow = ".github/workflows/signup-address-web-publish.yml"
    operation = "publish"
    product_sha = SHA
    product_ci = 52703646863

    def run_title(self):
        return f"Signup address web publish {self.selection['fingerprint']}"


def verify_web(identity, baseline, guard):
    deadline = time.monotonic() + 75
    while True:
        guard()
        item = inspect_one(identity)
        require(item["Name"] == "/" + WEB and item["State"]["Running"], "web_runtime_changed")
        if item["State"].get("Health", {}).get("Status") == "healthy":
            current = inventory()
            require(all(current["services"][name] == baseline["services"][name] for name in PEERS)
                    and current["proxy_configuration"] == baseline["proxy_configuration"], "web_peers_changed")
            proxy_id = current["services"][PROXY]["id"]
            ip = next(iter(item["NetworkSettings"]["Networks"].values()))["IPAddress"]
            resolved = docker("exec", proxy_id, "getent", "hosts", WEB).decode().splitlines()
            if ({line.split()[0] for line in resolved if line.split()} == {ip}
                    and status("https://pickyourpic.com.br/photographer-signup") == 200):
                require(status("https://markina.pickyourpic.com.br/admin") == 200
                        and status("https://estudio-teste-de-subdominio.pickyourpic.com.br/api/health") == 200
                        and status("https://saas-readiness-probe-20261108.pickyourpic.com.br/api/health") == 403,
                        "web_public_contract_changed")
                return
        require(time.monotonic() < deadline, "web_route_verification_timeout")
        time.sleep(2)


def main(support):
    try:
        os.umask(0o077)
        line = sys.stdin.buffer.readline(16385)
        require(line.endswith(b"\n") and len(line) <= 16384 and not sys.stdin.buffer.read(1), "invalid_request")
        approval = WebApproval(json.loads(line), support)
        approval.validate()
        host = WalletDockerHost(approval, STATE)

        def guard():
            host._assert_locked()
            approval.check()

        with host.lock():
            guard()
            fingerprint = approval.selection["fingerprint"]
            baseline = inventory()
            require(digest(baseline) == fingerprint, "web_inventory_changed")
            STATE.mkdir(mode=0o700, exist_ok=True)
            journal = ReleaseJournal(STATE, fingerprint)
            journal.begin(baseline)
            replace_frontend(
                fingerprint, inspect=inspect_one, create=create_container, docker=docker, guard=guard,
                verify=lambda identity, observed: verify_web(identity, observed, guard), record=journal.record,
            )
        print('{"status":"published_verified"}')
        return 0
    except Exception:  # noqa: BLE001 - avoid leaking runtime details.
        print('{"status":"refused_or_recovery_required"}')
        return 1
