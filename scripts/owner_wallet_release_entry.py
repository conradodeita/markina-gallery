"""Entry point for SHA-pinned wallet publication with private host evidence."""

from __future__ import annotations

import json
import os
import socket
import sys
from pathlib import Path

from scripts.owner_wallet_release_approval import WalletPublicationApproval
from scripts.owner_wallet_release_docker import WalletDockerHost
from scripts.owner_wallet_release_preflight import (
    HEX64,
    PreflightError,
    _require,
    execute_staged_release,
    seal_staged_release,
)
from scripts.owner_wallet_release_stage import private_json

ROOT = Path("/var/lib/markina-gallery/deploy-state/owner-wallet-release")


def execute(request):
    _require(os.geteuid() == os.getegid() == 0 and socket.gethostname().split(".")[0] == "clearbudget-vnic",
             "wallet_release_host_invalid")
    _require(set(request) == {"support_sha", "target_sha", "run_id", "window", "approval", "operation", "token"},
             "wallet_release_request_invalid")
    window, approval, operation = request["window"], request["approval"], request["operation"]
    _require(HEX64.fullmatch(window) and (operation == "recover" or window == approval),
             "wallet_release_request_fingerprint_invalid")
    review = WalletPublicationApproval(
        request["support_sha"], request["target_sha"], request["run_id"], approval, request["token"], operation,
    )
    review.validate()
    evidence = private_json(ROOT / "programs" / f"{window}.json")
    _require(set(evidence) == {"preflight", "stage"}, "wallet_release_program_invalid")
    preflight, receipt = evidence["preflight"], evidence["stage"]
    selection = seal_staged_release(preflight, receipt)
    _require(selection["fingerprint"] == window and selection["selection"]["target_sha"] == request["target_sha"],
             "wallet_release_program_changed")
    host = WalletDockerHost(review.authorize, ROOT / "journals")
    if operation == "preflight":
        with host.lock():
            _require(review.authorize("preflight-owner-wallet", request["target_sha"], window)
                     and host.revalidate(preflight, receipt) == window, "wallet_preflight_not_authorized")
            result = {"status": "preflight_verified", "window_fingerprint": window,
                      "target_sha": request["target_sha"], "schema": "20261204_0134"}
    elif operation == "publish":
        result = execute_staged_release(preflight, receipt, approval, host)
    elif operation == "recover":
        result = host.recover(preflight, receipt, approval)
    else:
        with host.lock():
            _require(review.authorize("recovery-inventory-owner-wallet", request["target_sha"], window),
                     "wallet_recovery_inventory_not_authorized")
            state = host.collect_recovery(preflight, receipt)
            result = {"status": "recovery_review_required", "recovery_fingerprint": state["fingerprint"],
                      "window_fingerprint": window, "target_sha": request["target_sha"], "schema": "20261204_0134"}
    return result


def main(*, expected_support_sha):
    try:
        os.umask(0o077)
        payload = sys.stdin.buffer.read(32769)
        _require(0 < len(payload) <= 32768, "wallet_release_request_invalid")
        request = json.loads(payload)
        _require(request["support_sha"] == expected_support_sha, "wallet_release_support_revision_changed")
        result = execute(request)
    except PreflightError as error:
        print(json.dumps({"status": "refused", "error": str(error)}))
        return 1
    except Exception:  # noqa: BLE001 - never relay private metadata or command output
        print(json.dumps({"status": "refused", "error": "wallet_release_host_execution_failed"}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0
