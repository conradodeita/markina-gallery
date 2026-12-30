"""Replace only the frontend while retaining the previous container for rollback."""

import re

from scripts.selective_api_stage_models import API_NETWORK, model
from scripts.signup_address_web_inventory import IMAGE, WEB, digest, inventory, require


def replace_frontend(fingerprint, *, inspect, create, docker, guard, verify, record):
    guard()
    observed = inventory()
    require(digest(observed) == fingerprint, "web_inventory_changed")
    original_id = observed["services"][WEB]["id"]
    original = inspect(original_id)
    require(original["Id"] == original_id and original["Name"] == "/" + WEB, "web_identity_changed")
    body = model(original, image=IMAGE, alias=WEB, networks={API_NETWORK}, fingerprint=fingerprint)
    body["HostConfig"]["RestartPolicy"] = original["HostConfig"]["RestartPolicy"]
    pending = "signup-web-pending-" + fingerprint[:12]
    retained = "signup-web-retained-" + fingerprint[:12]
    guard()
    require(inventory() == observed, "web_inventory_changed")
    record("web_create_intent", pending)
    candidate = create(pending, body)
    require(isinstance(candidate, str) and re.fullmatch(r"[a-f0-9]{64}", candidate)
            and candidate != original_id, "web_candidate_identity_invalid")

    def effect(event, action, identity, *args):
        guard()
        record(event, identity)
        docker(action, identity, *args)

    try:
        item = inspect(candidate)
        require(item["Image"] == IMAGE and not item["State"]["Running"], "web_candidate_changed")
        effect("web_stop_intent", "stop", original_id)
        effect("web_retain_intent", "rename", original_id, retained)
        effect("web_promote_intent", "rename", candidate, WEB)
        effect("web_start_intent", "start", candidate)
        verify(candidate, observed)
        record("web_published_verified", candidate)
    except (Exception, KeyboardInterrupt):
        item = inspect(candidate)
        if item["State"]["Running"]:
            effect("web_candidate_stop_intent", "stop", candidate)
        if item["Name"] == "/" + WEB:
            effect("web_candidate_retain_intent", "rename", candidate, pending)
        old = inspect(original_id)
        if old["Name"] == "/" + retained:
            effect("web_restore_name_intent", "rename", original_id, WEB)
        if not old["State"]["Running"]:
            effect("web_restore_start_intent", "start", original_id)
        verify(original_id, observed)
        record("web_restored_verified", original_id)
        raise
