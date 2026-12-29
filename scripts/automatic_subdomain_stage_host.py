"""Prepare automatic-subdomain candidates using the protected staging sequence."""

from pathlib import Path

from scripts.automatic_subdomain_inventory import CANDIDATES, digest, snapshot
from scripts.automatic_subdomain_stage_models import (
    API_ALIAS,
    PROXY_ALIAS,
    WEB_ALIAS,
    candidate_models,
    candidate_proxy_inputs,
)
from scripts.recovery_release_models import PREVIOUS_API, PREVIOUS_PROXY, PREVIOUS_WEB
from scripts.recovery_stage_host import stage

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
