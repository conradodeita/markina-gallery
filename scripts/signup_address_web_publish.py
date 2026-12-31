"""Replace only the frontend while retaining the previous container for rollback."""

import re

from scripts.selective_api_stage_models import API_NETWORK, model
from scripts.signup_address_web_inventory import IMAGE, WEB, digest, inventory, require


def replace_frontend(fingerprint, *, inspect, create, docker, guard, verify, record):
    return replace_service(
        fingerprint, role="web", name=WEB, image=IMAGE, inventory=inventory, digest=digest,
        inspect=inspect, create=create, docker=docker, guard=guard, model=model, verify=verify, record=record,
    )


def replace_service(fingerprint, *, role, name, image, inventory, digest, inspect, create,
                    docker, guard, model, verify, record):
    guard()
    observed = inventory()
    require(digest(observed) == fingerprint, f"{role}_inventory_changed")
    original_id = observed["services"][name]["id"]
    original = inspect(original_id)
    require(original["Id"] == original_id and original["Name"] == "/" + name, f"{role}_identity_changed")
    body = model(original, image=image, alias=name, networks={API_NETWORK}, fingerprint=fingerprint)
    body["HostConfig"]["RestartPolicy"] = original["HostConfig"]["RestartPolicy"]
    pending = f"signup-{role}-pending-" + fingerprint[:12]
    retained = f"signup-{role}-retained-" + fingerprint[:12]
    guard()
    require(inventory() == observed, f"{role}_inventory_changed")
    record(f"{role}_create_intent", pending)
    candidate = create(pending, body)
    require(isinstance(candidate, str) and re.fullmatch(r"[a-f0-9]{64}", candidate)
            and candidate != original_id, f"{role}_candidate_identity_invalid")

    def effect(event, action, identity, *args):
        guard()
        record(event, identity)
        docker(action, identity, *args)

    try:
        item = inspect(candidate)
        require(item["Image"] == image and not item["State"]["Running"], f"{role}_candidate_changed")
        effect(f"{role}_stop_intent", "stop", original_id)
        effect(f"{role}_retain_intent", "rename", original_id, retained)
        effect(f"{role}_promote_intent", "rename", candidate, name)
        effect(f"{role}_start_intent", "start", candidate)
        verify(candidate, observed)
        record(f"{role}_published_verified", candidate)
    except (Exception, KeyboardInterrupt):
        item = inspect(candidate)
        if item["State"]["Running"]:
            effect(f"{role}_candidate_stop_intent", "stop", candidate)
        if item["Name"] == "/" + name:
            effect(f"{role}_candidate_retain_intent", "rename", candidate, pending)
        old = inspect(original_id)
        if old["Name"] == "/" + retained:
            effect(f"{role}_restore_name_intent", "rename", original_id, name)
        if not old["State"]["Running"]:
            effect(f"{role}_restore_start_intent", "start", original_id)
        verify(original_id, observed)
        record(f"{role}_restored_verified", original_id)
        raise
