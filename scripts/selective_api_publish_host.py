"""Read the bounded publication request and invoke the protected Oracle executor."""

import json
import os
import re
import sys

from scripts.selective_api_oracle_publish import WILDCARD_DENIAL, publish_on_oracle
from scripts.selective_api_publish_approval import PublishApproval
from scripts.selective_api_stage_models import require
from scripts.selective_recovery_0138_inventory import status

HOSTNAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.pickyourpic\.com\.br")


def publication_request(raw, *, allow_suspended_probe=False):
    require(isinstance(raw, dict) and set(raw) == {
        "sha", "fingerprint", "run_id", "token", "npm_token", "tenant_hostname",
    }, "publish_request_invalid")
    hostname, credential = raw["tenant_hostname"], raw["npm_token"]
    require(isinstance(hostname, str) and HOSTNAME.fullmatch(hostname)
            and hostname not in {"markina.pickyourpic.com.br", "www.pickyourpic.com.br"}
            and (allow_suspended_probe or f"https://{hostname}/api/health" != WILDCARD_DENIAL), "publish_hostname_invalid")
    require(isinstance(credential, str) and 1 <= len(credential) <= 4096
            and not any(char.isspace() for char in credential), "publish_npm_token_invalid")
    approval = {key: raw[key] for key in ("sha", "fingerprint", "run_id", "token")}
    return approval, hostname, credential


def main(support, *, webhook_source):
    try:
        os.umask(0o077)
        line = sys.stdin.buffer.readline(16385)
        require(line.endswith(b"\n") and len(line) <= 16384 and not sys.stdin.buffer.read(1),
                "publish_request_invalid")
        request, hostname, credential = publication_request(json.loads(line))
        approval = PublishApproval(request, support, hostname)
        approval.validate()

        def verify_ingress(_candidate):
            require(status(f"https://{hostname}/api/health") == 200, "publish_tenant_ingress_unverified")

        candidate = publish_on_oracle(approval, request["fingerprint"], npm_token=credential,
                                      webhook_source=webhook_source, verify_ingress=verify_ingress)
        print(json.dumps({"status": "published_verified", "candidate": candidate}))
        return 0
    except Exception:  # noqa: BLE001 - credentials and operational details are private.
        print('{"status":"refused","error":"selective_api_publication_failed"}')
        return 1
