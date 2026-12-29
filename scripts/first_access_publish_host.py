"""Promote the previously staged first-access release on the Oracle edge."""

import json
import os
import re
import sys
import time
from uuid import uuid4

from scripts.credit_catalog_0137_approval import matches_run
from scripts.first_access_release_models import (
    API_ALIAS,
    EDGE_FILES,
    IMAGES,
    PROXY_ALIAS,
    SERVICES,
    WEB_ALIAS,
    edge_inputs,
    proxy_inputs,
    release_inventory,
)
from scripts.first_access_stage_host import (
    STATE,
    FirstAccessStageApproval,
    inspect,
    inspect_one,
    verify_public_open,
)
from scripts.owner_wallet_release_docker import WalletDockerHost, reload_existing_proxy
from scripts.owner_wallet_release_journal import ReleaseJournal
from scripts.owner_wallet_release_stage import docker
from scripts.selective_api_managed_proxy_host import (
    ManagedHostError,
    ManagedMarkinaHost,
    NpmHostTransport,
)
from scripts.selective_api_oracle_edge import NPM_DATA, NPM_IMAGE, NPM_NAME
from scripts.selective_api_proxy_config import replace_config
from scripts.selective_api_stage_models import (
    API_NETWORK,
    EDGE_NETWORK,
    PROXY_IMAGE,
    PROXY_MOUNTS,
    require,
    verify_staged,
)
from scripts.selective_recovery_0138_inventory import canonical_hash, status

STAGE_RUN = 52156786800
STAGE_SHA = "fe4e3e54bedef05dd2e86c8973254ed54cee337a"
STAGE_FINGERPRINT = "3f3da8b39607904d5bed2d2759cc0545770db8c820eefb3470e03e894485e108"
NEGATIVE = "https://saas-readiness-probe-20261108.pickyourpic.com.br/api/health"
PORTAL = "https://pickyourpic.com.br"
MARKINA = "https://markina.pickyourpic.com.br"


class PublishApproval(FirstAccessStageApproval):
    workflow = ".github/workflows/first-access-publish.yml"
    operation = "publish"

    def run_title(self):
        return f"First access publish {self.selection['fingerprint']}"

    def validate(self):
        super().validate()
        require(self.selection["fingerprint"] == STAGE_FINGERPRINT, "first_access_stage_fingerprint_changed")
        run = self.get(f"/actions/runs/{STAGE_RUN}")
        require(matches_run(run, STAGE_SHA, FirstAccessStageApproval.workflow, "completed",
                            f"First access stage {STAGE_FINGERPRINT}")
                and run.get("conclusion") == "success", "first_access_stage_run_unverified")


def staged_candidates(
    inventory, fingerprint, *, state=STATE, aliases=(API_ALIAS, WEB_ALIAS, PROXY_ALIAS),
    images=IMAGES, proxy_role="proxy", build_proxy=proxy_inputs, event="first_access_staged_without_traffic",
):
    api_alias, web_alias, proxy_alias = aliases
    rows = ReleaseJournal(state, fingerprint).read()
    candidates = rows[-1]["detail"]
    require(rows[0]["detail"] == inventory
            and rows[-1]["event"] == event
            and isinstance(candidates, dict) and set(candidates) == {api_alias, web_alias, proxy_alias}
            and all(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)
                    for value in candidates.values())
            and len(set(candidates.values())) == 3, "first_access_stage_receipt_changed")
    for alias, image, networks in (
        (api_alias, images["api"], {API_NETWORK}),
        (web_alias, images["web"], {API_NETWORK}),
        (proxy_alias, PROXY_IMAGE, {API_NETWORK, EDGE_NETWORK}),
    ):
        item = inspect_one(candidates[alias])
        verify_staged(item, alias=alias, image=image, fingerprint=fingerprint, networks=networks)
        require(item["State"]["Running"] and item["State"]["Health"]["Status"] == "healthy",
                "first_access_candidate_unhealthy")
    original = inventory["services"][proxy_role]["id"]
    expected = build_proxy({
        name: docker("exec", original, "cat", path) for name, path in PROXY_MOUNTS.items()
    })
    require(all(docker("exec", candidates[proxy_alias], "cat", path) == expected[name]
                for name, path in PROXY_MOUNTS.items()), "first_access_candidate_proxy_changed")
    return candidates


def verify_routes(candidates, *, api_alias=API_ALIAS, proxy_alias=PROXY_ALIAS, wildcard=None):
    verify_public_open()
    require(status(NEGATIVE) == 403, "first_access_wildcard_negative_changed")
    probes = (
        (PORTAL, "/api/auth/photographer-signup/config", "/auth/photographer-signup/config", api_alias),
        (MARKINA, "/api/health", "/health", api_alias),
        (PORTAL, "/photographer-signup", "/photographer-signup", proxy_alias),
    )
    if wildcard:
        probes += ((wildcard, "/api/health", "/health", api_alias),)
    for host, path, logged_path, alias in probes:
        deadline = time.monotonic() + 20
        while True:
            marker = uuid4().hex
            query = f"?route_check={marker}"
            require(status(host + path + query) == 200, "first_access_positive_http_failed")
            logs = docker("logs", "--since", "45s", "--tail", "2500", candidates[alias])
            if ("GET " + logged_path + query + " HTTP/").encode() in logs:
                break
            require(time.monotonic() < deadline, "first_access_positive_route_unverified")
            time.sleep(1)


class RouteRecoveryRequired(RuntimeError):
    pass


def switch_worker_and_routes(worker, body, *, verify_worker, change_routes):
    """Start the compatible consumer before routing requests to the new API."""
    try:
        worker.replace(body)
        verify_worker()
        change_routes()
    except RouteRecoveryRequired:
        # A route may still point at the new API and produce new notice types.
        raise
    except (Exception, KeyboardInterrupt):
        worker.restore()
        raise


def switch_routes(managed, files, *, read, write, check, verify, verify_restored, record):
    """Prepare both custom files before the persisted host update reloads the edge."""
    attempted = []
    managed.prepare()
    try:
        for name, (original, candidate) in files.items():
            record("first_access_edge_switch_intent", name)
            attempted.append(name)
            write(name, original, candidate)
        check()
        managed.switch()
        require(all(read(name) == pair[1] for name, pair in files.items()), "first_access_edge_readback_changed")
        verify()
        record("first_access_published_verified")
    except (Exception, KeyboardInterrupt):
        recovery_failed = False
        for name in reversed(attempted):
            original, candidate = files[name]
            try:
                observed = read(name)
                if observed == candidate:
                    write(name, candidate, original)
                require(read(name) == original, "first_access_edge_restore_conflict")
            except Exception:  # noqa: BLE001 - still restore the other destinations.
                recovery_failed = True
        try:
            managed.restore()
        except Exception:  # noqa: BLE001 - still reload recovered custom files.
            recovery_failed = True
        try:
            check(reload=True)
            verify_restored()
        except Exception:  # noqa: BLE001 - report recovery separately.
            recovery_failed = True
        record("first_access_recovery_required" if recovery_failed else "first_access_routes_restored")
        if recovery_failed:
            raise RouteRecoveryRequired("first_access_recovery_required") from None
        raise


def publish(approval, npm_token):
    fingerprint = approval.selection["fingerprint"]
    host = WalletDockerHost(approval, STATE)
    with host.lock():
        approval.check()
        inventory = release_inventory(inspect)
        require(inventory["fingerprint"] == fingerprint, "first_access_inventory_changed")
        candidates = staged_candidates(inventory, fingerprint)

        def verify_baseline():
            verify_public_open()
            require(status(NEGATIVE) == 403, "first_access_wildcard_negative_changed")

        verify_baseline()
        npm, = inspect("container", "inspect", NPM_NAME)
        identity = npm["Id"]

        def guard():
            host._assert_locked()
            item = inspect_one(identity)
            mounts = [mount for mount in item["Mounts"] if mount["Destination"] == "/data"]
            require(item["Name"] == "/" + NPM_NAME and item["Image"] == NPM_IMAGE and item["State"]["Running"]
                    and len(mounts) == 1 and mounts[0]["Type"] == "bind" and mounts[0]["RW"] is True
                    and mounts[0]["Source"] == str(NPM_DATA), "first_access_edge_identity_changed")

        def read(name):
            guard()
            return docker("exec", identity, "cat", f"/data/nginx/{name}")

        def write(name, expected, replacement):
            guard()
            replace_config(NPM_DATA / "nginx" / name, expected=expected, replacement=replacement)

        def check(*, reload=False):
            guard()
            if reload:
                reload_existing_proxy(identity)
            else:
                docker("exec", identity, "nginx", "-t")

        def verify():
            verify_routes(candidates)
            require(release_inventory(inspect) == inventory
                    and staged_candidates(inventory, fingerprint) == candidates, "first_access_runtime_changed")

        files = {}
        for name in EDGE_FILES:
            source = read(name)
            files[name] = (source, edge_inputs(name, source))
        attempt = canonical_hash({"stage": fingerprint, "run_id": approval.selection["run_id"]})
        journal = ReleaseJournal(STATE, attempt)
        journal.begin({"inventory": inventory, "candidates": candidates, "edge": identity})
        targets = (SERVICES["proxy"], PROXY_ALIAS)
        transport = NpmHostTransport(npm_token, targets=targets)
        managed = ManagedMarkinaHost(transport.get, transport.put, guard, journal.record, targets=targets)
        approval.check()
        switch_routes(managed, files, read=read, write=write, check=check, verify=verify,
                      verify_restored=verify_baseline, record=journal.record)


def main(support):
    phase = "authorization"
    try:
        os.umask(0o077)
        line = sys.stdin.buffer.readline(16385)
        require(line.endswith(b"\n") and len(line) <= 16384 and not sys.stdin.buffer.read(1),
                "first_access_publish_request_invalid")
        request = json.loads(line)
        npm_token = request.pop("npm_token")
        approval = PublishApproval(request, support)
        approval.validate()
        phase = "publication"
        publish(approval, npm_token)
        print('{"status":"first_access_published_verified"}')
        return 0
    except Exception as error:  # noqa: BLE001 - only allowlisted statuses leave the host.
        details = {"first_access_recovery_required", "npm_request_unavailable"}
        reason = str(error) if isinstance(error, (RuntimeError, ManagedHostError)) and str(error) in details else phase
        print(json.dumps({"status": "failed", "phase": reason}))
        return 1
