"""Bind candidate staging to the production release lock and inventory."""

import json
from pathlib import Path

from scripts.login_photo_release_execute import ensure_root
from scripts.owner_wallet_release_docker import WalletDockerHost, create_container
from scripts.owner_wallet_release_journal import ReleaseJournal
from scripts.owner_wallet_release_stage import docker
from scripts.selective_api_proxy_bundle import EDGE, prepare_proxy_bundle, render_edge
from scripts.selective_api_stage import stage_candidates, verify_stage_receipt
from scripts.selective_api_stage_models import BUNDLE, PROXY_MOUNTS, require
from scripts.selective_recovery_0138_inventory import SOURCE_SHA, capture, inventory

STATE = Path("/var/lib/markina-gallery/deploy-state/selective-api-0138")
INVENTORY_SUPPORT_SHA = "9d8ebdd0021ce143c6e63f4efc804994e8211c6b"
EDGE_CONTAINER = "nginx-proxy-manager"


def inspect(*args):
    return json.loads(docker(*args))


def prepare_candidates(approval, fingerprint):
    """Stage two private aliases after the caller verifies the protected approval."""
    host = WalletDockerHost(approval, STATE)

    def guard():
        host._assert_locked()
        approval.check()

    def inspect_one(identity):
        item, = inspect("container", "inspect", identity)
        require(item["Id"] == identity, "stage_container_identity_changed")
        return item

    with host.lock():
        guard()
        observed = inventory(INVENTORY_SUPPORT_SHA, inspect)
        require(observed["fingerprint"] == fingerprint, "stage_inventory_changed")
        before = capture(inspect)
        api = inspect_one(before[0]["container"])
        proxy = inspect_one(before[3]["container"])
        for name in EDGE:
            guard()
            render_edge(name, docker("exec", EDGE_CONTAINER, "cat", f"/data/nginx/{name}"))
        source = {}
        for name, path in PROXY_MOUNTS.items():
            guard()
            source[name] = docker("exec", proxy["Id"], "cat", path)
        require(capture(inspect) == before, "stage_inventory_changed")
        guard()
        ensure_root(STATE)
        journal = ReleaseJournal(STATE, fingerprint)
        journal.begin({"mode": "stage", "source_sha": SOURCE_SHA, "bundle": BUNDLE,
                       "originals": [api["Id"], proxy["Id"]]})
        journal.record("proxy_bundle_intent", BUNDLE)
        bundle = prepare_proxy_bundle(STATE, source)
        require(bundle.name == BUNDLE, "stage_bundle_identity_changed")
        journal.record("proxy_bundle_ready", BUNDLE)
        candidates = stage_candidates(api, proxy, bundle, fingerprint, docker=docker,
                                      create=create_container, inspect=inspect_one,
                                      guard=guard, journal=journal.record)
        guard()
        require(inventory(INVENTORY_SUPPORT_SHA, inspect)["fingerprint"] == fingerprint,
                "stage_active_services_changed")
        journal.record("staged_without_traffic", candidates)
        candidates = verify_stage_receipt(journal, (api["Id"], proxy["Id"]), fingerprint=fingerprint,
                                          inspect=inspect_one)
        return {"status": "staged_without_traffic", "fingerprint": fingerprint,
                "bundle": BUNDLE, "candidates": candidates}
