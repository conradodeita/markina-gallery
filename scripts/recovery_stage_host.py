"""Stage the first-access API, web and proxy without publishing routes."""

import json
import os
import sys
from pathlib import Path

from scripts.login_photo_release_execute import ensure_root
from scripts.owner_wallet_release_docker import WalletDockerHost, create_container
from scripts.owner_wallet_release_journal import ReleaseJournal
from scripts.owner_wallet_release_stage import docker
from scripts.recovery_release_models import (
    API_ALIAS,
    EDGE_FILES,
    IMAGES,
    PRODUCT_SHA,
    PROXY_ALIAS,
    WEB_ALIAS,
    WEB_SHA,
    edge_inputs,
    proxy_inputs,
    recovery_models,
    release_inventory,
)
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

STATE = Path("/var/lib/markina-gallery/deploy-state/password-recovery-release")


class RecoveryStageApproval(Approval):
    workflow = ".github/workflows/recovery-stage.yml"
    allowed_product_differences = frozenset({b"frontend/app/push-control.tsx", b"frontend/app/push-control.test.tsx"})
    operation = "stage"
    product_sha = PRODUCT_SHA
    product_ci = 52257582359

    def validate(self):
        super().validate()
        run = self.get("/actions/runs/52267966903")
        require(run.get("head_sha") == WEB_SHA and run.get("head_branch") == "main"
                and run.get("event") == "push" and run.get("conclusion") == "success",
                "recovery_web_ci_unverified")

    def run_title(self):
        return f"Password recovery stage {self.selection['fingerprint']}"


def inspect(*args):
    return json.loads(docker(*args))


def inspect_one(identity):
    item, = inspect("container", "inspect", identity)
    require(item["Id"] == identity, "recovery_container_identity_changed")
    return item


def verify_public_open():
    require(all(status(url) == 200 for url in HTTP), "recovery_public_contract_changed")


def stage(
    approval, *, inventory_reader=release_inventory, names=None, aliases=None,
    images=IMAGES, build_models=recovery_models, build_proxy=proxy_inputs, state=STATE,
):
    names = names or {role: role for role in ("api", "web", "proxy")}
    api_alias, web_alias, proxy_alias = aliases or (API_ALIAS, WEB_ALIAS, PROXY_ALIAS)
    fingerprint = approval.selection["fingerprint"]
    host = WalletDockerHost(approval, state)

    def guard():
        host._assert_locked()
        approval.check()

    with host.lock():
        guard()
        inventory = inventory_reader(inspect)
        require(inventory["fingerprint"] == fingerprint, "recovery_inventory_changed")
        verify_public_open()
        original = {role: inspect_one(inventory["services"][names[role]]["id"]) for role in ("api", "web", "proxy")}
        bodies = build_models(original["api"], original["web"], original["proxy"], fingerprint)
        config = build_proxy({
            name: docker("exec", original["proxy"]["Id"], "cat", path) for name, path in PROXY_MOUNTS.items()
        })
        for name in EDGE_FILES:
            edge_inputs(name, docker("exec", NPM_NAME, "cat", f"/data/nginx/{name}"))
        require(inventory_reader(inspect) == inventory, "recovery_inventory_changed")
        guard()
        ensure_root(state)
        journal = ReleaseJournal(state, fingerprint)
        journal.begin(inventory)
        directory = state / (fingerprint + "-proxy")
        journal.record("recovery_proxy_bundle_intent", directory.name)
        directory.mkdir(mode=0o700)
        for name, data in config.items():
            with (directory / name).open("xb") as stream:
                stream.write(data)
        host_config = bodies["proxy"]["HostConfig"]
        host_config.pop("Mounts", None)
        host_config["Binds"] = [f"{directory / name}:{path}:ro" for name, path in PROXY_MOUNTS.items()]
        models = (
            (api_alias, images["api"], {API_NETWORK}, bodies["api"]),
            (web_alias, images["web"], {API_NETWORK}, bodies["web"]),
            (proxy_alias, PROXY_IMAGE, {API_NETWORK, EDGE_NETWORK}, bodies["proxy"]),
        )
        candidates = create_staged_models(
            models, fingerprint, docker=docker, create=create_container, inspect=inspect_one,
            guard=guard, journal=journal.record,
        )
        guard()
        docker("exec", candidates[proxy_alias], "nginx", "-t")
        for path in ("/photographer-signup", "/api/auth/photographer-signup/config"):
            found = docker(
                "exec", candidates[api_alias], "curl", "--silent", "--show-error", "--noproxy", "*",
                "--max-time", "8", "--output", "/dev/null", "--write-out", "%{http_code}",
                "--header", "Host: pickyourpic.com.br", f"http://{proxy_alias}:80" + path, timeout=12,
            )
            require(found == b"200", "recovery_private_contract_changed")
        for hostname in ("pickyourpic.com.br", "teste-de-cadastro-pick-your-pic.pickyourpic.com.br"):
            guard()
            found = docker(
                "exec", candidates[api_alias], "curl", "--silent", "--show-error", "--noproxy", "*",
                "--max-time", "8", "--output", "/dev/null", "--write-out", "%{http_code}",
                "--header", f"Host: {hostname}", "--header", f"Origin: https://{hostname}",
                "--header", "Content-Type: application/json", "--data", "{}",
                f"http://{proxy_alias}:80/api/auth/photographer-signup/recovery/email-link", timeout=12,
            )
            require(found == b"422", "recovery_private_email_route_unverified")
        verify_public_open()
        require(inventory_reader(inspect) == inventory, "recovery_runtime_changed")
        guard()
        journal.record("recovery_staged_without_traffic", candidates)
        return {"status": "recovery_staged_without_traffic", "fingerprint": fingerprint,
                "candidates": candidates}


def main(support):
    phase = "authorization"
    try:
        os.umask(0o077)
        line = sys.stdin.buffer.readline(16385)
        require(line.endswith(b"\n") and len(line) <= 16384 and not sys.stdin.buffer.read(1),
                "recovery_stage_request_invalid")
        approval = RecoveryStageApproval(json.loads(line), support)
        approval.validate()
        phase = "private_preparation"
        print(json.dumps(stage(approval), sort_keys=True))
        return 0
    except Exception:  # noqa: BLE001 - redact runtime details.
        print(json.dumps({"status": "refused", "error": "recovery_stage_failed", "phase": phase}))
        return 1
