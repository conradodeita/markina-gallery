"""Prepare automatic-subdomain candidates using the protected staging sequence."""

import json
import os
import sys
from pathlib import Path

from scripts.automatic_subdomain_inventory import (
    CANDIDATES,
    REVISION,
    digest,
    require,
    snapshot,
)
from scripts.automatic_subdomain_stage_models import (
    API_ALIAS,
    PROXY_ALIAS,
    WEB_ALIAS,
    candidate_models,
    candidate_proxy_inputs,
)
from scripts.recovery_release_models import PREVIOUS_API, PREVIOUS_PROXY, PREVIOUS_WEB
from scripts.recovery_stage_host import stage
from scripts.selective_api_stage_host import Approval

STATE = Path("/var/lib/markina-gallery/deploy-state/automatic-subdomain-release")


def inventory_reader(_inspect):
    inventory = snapshot()
    return {**inventory, "fingerprint": digest(inventory)}


def stage_candidate(approval):
    return stage(
        approval, inventory_reader=inventory_reader,
        names={"api": PREVIOUS_API, "web": PREVIOUS_WEB, "proxy": PREVIOUS_PROXY},
        aliases=(API_ALIAS, WEB_ALIAS, PROXY_ALIAS), images=CANDIDATES,
        build_models=candidate_models, build_proxy=candidate_proxy_inputs, state=STATE,
    )

class AutomaticStageApproval(Approval):
    workflow = ".github/workflows/automatic-subdomain-stage.yml"
    operation = "stage"
    product_sha = REVISION
    product_ci = 52493974662

    def run_title(self):
        return f"Automatic subdomain stage {self.selection['fingerprint']}"


def main(support):
    try:
        os.umask(0o077)
        line = sys.stdin.buffer.readline(16385)
        require(line.endswith(b"\n") and len(line) <= 16384 and not sys.stdin.buffer.read(1),
                "automatic_stage_request_invalid")
        approval = AutomaticStageApproval(json.loads(line), support)
        approval.validate()
        print(json.dumps(stage_candidate(approval), sort_keys=True))
        return 0
    except Exception:  # noqa: BLE001 - redact runtime details.
        print('{"status":"refused","error":"automatic_stage_failed"}')
        return 1
