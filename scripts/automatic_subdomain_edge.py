"""Derive the candidate's custom NPM routes from the reviewed baseline."""

from scripts.automatic_subdomain_stage_models import PROXY_ALIAS
from scripts.recovery_release_models import PROXY_ALIAS as RECOVERY_PROXY_ALIAS
from scripts.recovery_release_models import edge_inputs


def candidate_edge_inputs(name, source):
    reviewed = edge_inputs(name, source)
    return reviewed.replace(
        f"{RECOVERY_PROXY_ALIAS}:80".encode(), f"{PROXY_ALIAS}:80".encode(),
    )
