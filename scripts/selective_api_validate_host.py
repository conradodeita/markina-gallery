"""Validate the NPM credential and public ingress without writing routes."""

import json
import os
import sys

from scripts.selective_api_managed_proxy_host import HOST_PATH, ORIGINAL_ALIAS, NpmHostTransport, snapshot
from scripts.selective_api_oracle_stage import INVENTORY_SUPPORT_SHA, inspect
from scripts.selective_api_publish_approval import ReadOnlyApproval
from scripts.selective_api_publish_host import publication_request
from scripts.selective_api_stage_models import require
from scripts.selective_recovery_0138_inventory import inventory, status


def main(support, *, webhook_source):
    phase = "request"
    try:
        os.umask(0o077)
        line = sys.stdin.buffer.readline(16385)
        require(line.endswith(b"\n") and len(line) <= 16384 and not sys.stdin.buffer.read(1),
                "validation_request_invalid")
        request, hostname, credential = publication_request(json.loads(line), allow_suspended_probe=True)
        approval = ReadOnlyApproval(request, support, hostname)
        phase = "approval"
        approval.validate()
        phase = "inventory"
        require(inventory(INVENTORY_SUPPORT_SHA, inspect)["fingerprint"] == request["fingerprint"],
                "validation_inventory_changed")
        phase = "npm"
        host = snapshot(NpmHostTransport(credential).get(HOST_PATH))
        require(host["forward_host"] == ORIGINAL_ALIAS, "validation_npm_route_changed")
        phase = "wildcard"
        denied = status("https://saas-readiness-probe-20261108.pickyourpic.com.br/api/health")
        require(hostname != "saas-readiness-probe-20261108.pickyourpic.com.br", "validation_hostname_overlap")
        allowed = status(f"https://{hostname}/api/health")
        require(denied == 403 and allowed == 200, "validation_wildcard_unverified")
        print(json.dumps({"status": "validated_read_only", "npm_authenticated": True,
                          "wildcard_allowed": allowed, "wildcard_denied": denied}))
        return 0
    except Exception:  # noqa: BLE001 - credentials and operational details are private.
        print(json.dumps({"status": "refused", "error": "selective_api_readonly_validation_failed", "phase": phase}))
        return 1
