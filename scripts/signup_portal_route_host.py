"""Apply and verify the protected root-domain signup route repair."""

import json
import os
import sys
from uuid import uuid4

from scripts.owner_wallet_release_docker import WalletDockerHost, reload_existing_proxy
from scripts.owner_wallet_release_journal import ReleaseJournal
from scripts.owner_wallet_release_stage import docker
from scripts.selective_api_oracle_edge import NPM_DATA, NPM_IMAGE, NPM_NAME
from scripts.selective_api_proxy_config import replace_config
from scripts.selective_api_stage_host import Approval
from scripts.selective_api_stage_models import require
from scripts.selective_recovery_0138_inventory import CANDIDATES, HTTP, status
from scripts.signup_operational_oracle import STATE, SIGNUP_CONFIG, inspect, inspect_one
from scripts.signup_operational_inventory import SIGNUP_API_ALIAS
from scripts.signup_operational_proxy import PORTAL_SOURCE_HASH, signup_portal_inputs

FILE = "custom/server_dead.conf"


class PortalApproval(Approval):
    workflow = ".github/workflows/signup-portal-route-repair.yml"
    operation = "repair"

    def run_title(self):
        return f"Signup portal route repair {self.selection['fingerprint']}"


def repair(approval):
    host = WalletDockerHost(approval, STATE)

    def guard():
        host._assert_locked()
        approval.check()

    with host.lock():
        guard()
        require(approval.selection["fingerprint"] == PORTAL_SOURCE_HASH, "portal_fingerprint_invalid")
        require(all(status(url) == expected for url, expected in HTTP.items()), "portal_public_contract_invalid")
        npm, candidate = inspect("container", "inspect", NPM_NAME, SIGNUP_API_ALIAS)
        require(candidate["Name"] == "/" + SIGNUP_API_ALIAS and candidate["Image"] == CANDIDATES["api"]
                and candidate["State"]["Health"]["Status"] == "healthy", "portal_candidate_unavailable")
        npm_id = npm["Id"]
        api_id = candidate["Id"]

        def edge_guard():
            guard()
            item = inspect_one(npm_id)
            require(item["Name"] == "/" + NPM_NAME and item["Image"] == NPM_IMAGE and item["State"]["Running"]
                    and any(m["Type"] == "bind" and m["RW"] and m["Destination"] == "/data"
                            and m["Source"] == str(NPM_DATA) for m in item["Mounts"]), "portal_edge_changed")

        edge_guard()
        original = docker("exec", npm_id, "cat", f"/data/nginx/{FILE}")
        replacement = signup_portal_inputs(original)
        journal = ReleaseJournal(STATE, PORTAL_SOURCE_HASH)
        journal.begin({"mode": "signup_portal_repair", "npm": npm_id, "api": api_id})
        path = NPM_DATA / "nginx" / FILE
        journal.record("portal_switch_intent", FILE)
        try:
            edge_guard()
            replace_config(path, expected=original, replacement=replacement)
            reload_existing_proxy(npm_id)
            marker = uuid4().hex
            require(status(SIGNUP_CONFIG + "?route_check=" + marker) == 404, "portal_signup_closed_unverified")
            access = docker("logs", "--since", "2m", "--tail", "2500", api_id)
            require(f'GET /auth/photographer-signup/config?route_check={marker} HTTP/'.encode() in access,
                    "portal_candidate_route_unverified")
            require(all(status(url) == expected for url, expected in HTTP.items()), "portal_public_contract_changed")
            journal.record("portal_candidate_route_verified_closed", api_id)
        except (Exception, KeyboardInterrupt):
            edge_guard()
            observed = docker("exec", npm_id, "cat", f"/data/nginx/{FILE}")
            if observed == replacement:
                journal.record("portal_restore_intent", FILE)
                replace_config(path, expected=replacement, replacement=original)
                reload_existing_proxy(npm_id)
            else:
                require(observed == original, "portal_recovery_required")
            journal.record("portal_route_restored", FILE)
            raise


def main(support):
    try:
        os.umask(0o077)
        line = sys.stdin.buffer.readline(16385)
        require(line.endswith(b"\n") and len(line) <= 16384 and not sys.stdin.buffer.read(1), "portal_request_invalid")
        approval = PortalApproval(json.loads(line), support)
        approval.validate()
        repair(approval)
        print('{"status":"portal_candidate_route_verified_closed"}')
        return 0
    except Exception:  # noqa: BLE001 - redact host diagnostics and credentials.
        print('{"status":"refused","error":"signup_portal_route_repair_failed"}')
        return 1
