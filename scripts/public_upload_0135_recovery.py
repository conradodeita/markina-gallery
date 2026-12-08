"""Recover the recorded application identities, protecting any admitted MPO work."""

from __future__ import annotations

import time
from copy import deepcopy

from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_host_observation import lifecycle_configuration
from scripts.login_photo_release_execute import journal_id, verify_http
from scripts.login_photo_release_inventory import NAMES, TARGET_SCHEMA, schema_revision
from scripts.owner_wallet_release_docker import (
    WalletDockerEffects,
    reload_existing_proxy,
)
from scripts.owner_wallet_release_journal import ReleaseJournal, recovery_actions
from scripts.public_upload_0135_execute import APP_ROLES, ORDER, same_peers
from scripts.public_upload_index_docker import INDEX_NAME, MARKER
from scripts.public_upload_index_stage import ROLE, require
from scripts.web_only_release_contract import digest
from scripts.web_only_release_host import containers


def names_for(role, fingerprint):
    suffix = fingerprint[:12]
    key = "index" if role == ROLE else role
    return (
        INDEX_NAME if role == ROLE else NAMES[role],
        f"pyp-public-upload-retained-{key}-{suffix}",
        f"pyp-public-upload-abandoned-{key}-{suffix}" if role == ROLE else f"pyp-wallet-abandoned-{role}-{suffix}",
    )


def recovery_inventory(manifest, fingerprint, root):
    journal = ReleaseJournal(root, fingerprint)
    rows = journal.read()
    plan = rows[0]["detail"]
    require(digest(plan) == fingerprint and plan["manifest"] == digest(manifest)
            and rows[-1]["event"] != "recovered_verified", "recovery_manifest_invalid")
    items = containers()
    candidates, observed, actions = {}, {}, {}
    # Once the API could receive MPO, leave the new indexer serving those jobs.
    exposed = any(row["event"] == "api_start_attempted" for row in rows)
    restart_resets = []
    for role in ORDER:
        source = plan["replace"][role]
        original = source["original"]["container_id"]
        latest = items[original]
        require(latest["Image"] == source["original"]["image_id"], "recovery_original_image_changed")
        compared = latest
        if role == ROLE and latest["HostConfig"]["RestartPolicy"]["Name"] == "no":
            require(any(row["event"] == "face-index-worker_disable_restart_attempted"
                        and row["detail"] == original for row in rows), "restart_change_unknown")
            compared = deepcopy(latest)
            compared["HostConfig"]["RestartPolicy"]["Name"] = "unless-stopped"
            restart_resets.append(original)
        require(lifecycle_configuration(compared) == source["original_lifecycle"], "original_config_changed")
        candidate = journal_id(rows, role + "_candidate_identified")
        if candidate is None and any(row["event"] == role + "_create_attempted" for row in rows):
            # Handle a lost Docker response only if the candidate's complete identity can be matched.
            active_name, _, _ = names_for(role, fingerprint)
            matched = [
                item["Id"] for item in items.values()
                if item["Name"] == "/" + active_name
                and item["Image"] == source["candidate_image"]
                and item["Config"]["Labels"].get(MARKER) == fingerprint
                and item["Config"]["Labels"].get("com.docker.compose.service") == role
            ]
            require(len(matched) == 1, "candidate_creation_outcome_unknown")
            candidate = matched[0]
        states = {original: {"name": latest["Name"].lstrip("/"), "running": latest["State"]["Running"]}}
        if candidate is not None:
            item = items[candidate]
            require(item["Image"] == source["candidate_image"]
                    and item["Config"]["Labels"].get(MARKER) == fingerprint
                    and item["Config"]["Labels"].get("com.docker.compose.service") == role,
                    "candidate_recovery_identity_changed")
            candidates[role] = candidate
            states[candidate] = {"name": item["Name"].lstrip("/"), "running": item["State"]["Running"]}
        active, retained, abandoned = names_for(role, fingerprint)
        require(not any(item["Name"].lstrip("/") in (active, retained, abandoned) and key not in states
                        for key, item in items.items()), "recovery_name_conflict")
        observed.update(states)
        if role == ROLE and exposed:
            item = items[candidate]
            require(states[original] == {"name": retained, "running": False}
                    and item["Name"] == "/" + active and item["State"]["Running"]
                    and item["State"].get("Health", {}).get("Status") == "healthy",
                    "compatible_index_required_for_recovery")
            actions[role] = []
        else:
            actions[role] = recovery_actions("api" if role == ROLE else role,
                                             original, candidate, states, active, retained, abandoned)

    require(same_peers(plan, candidates), "recovery_peers_changed")
    require(schema_revision(items[plan["database"]]) == TARGET_SCHEMA, "recovery_schema_changed")
    proof = {
        "release": fingerprint, "actions": actions, "observed": observed,
        "bindings": bridge.adoption_runtime_binding({key: items[key] for key in observed}),
        "journal_digest": digest(rows), "restart_resets": restart_resets,
        "retain_compatible_index": exposed,
    }
    return proof, (journal, plan, candidates)


def restore_index(effects, commands, fingerprint):
    journal = effects._journal
    _, _, abandoned = names_for(ROLE, fingerprint)
    for action, identity in commands:
        if action == "stop_candidate":
            item = effects.inspect(identity)
            restart = item["HostConfig"]["RestartPolicy"]["Name"]
            require(restart == "unless-stopped", "candidate_restart_changed")
            effects._intent(ROLE, "recovery_disable_restart", identity,
                            lambda identity=identity: effects._run("update", "--restart=no", identity))
            try:
                effects._intent(ROLE, "recovery_drain", identity,
                                lambda identity=identity: effects._run("kill", "--signal=SIGTERM", identity))
                deadline = time.monotonic() + 120
                while effects.inspect(identity)["State"]["Running"]:
                    require(time.monotonic() < deadline, "recovery_drain_timeout")
                    time.sleep(1)
                require(effects.inspect(identity)["State"]["ExitCode"] == 0, "recovery_exit_invalid")
            finally:
                effects._intent(ROLE, "recovery_restore_restart", identity,
                                lambda identity=identity: effects._run("update", "--restart=unless-stopped", identity))
        elif action == "retain_candidate":
            effects._no_container(abandoned)
            effects._intent(ROLE, action, identity, lambda identity=identity: effects._run("rename", identity, abandoned))
        elif action == "restore_original_name":
            effects._no_container(INDEX_NAME)
            effects._intent(ROLE, action, identity, lambda identity=identity: effects._run("rename", identity, INDEX_NAME))
        else:
            require(action == "start_original", "unknown_recovery_action")
            effects._intent(ROLE, action, identity, lambda identity=identity: effects._run("start", identity))
    journal.record("index_recovery_complete")


def recover(manifest, fingerprint, approved, authorization, host, root):
    with host.lock():
        authorization.check()
        proof, (journal, plan, candidates) = recovery_inventory(manifest, fingerprint, root)
        require(digest(proof) == approved, "recovery_approval_changed")
        effects = WalletDockerEffects(host._assert_locked, journal, release_label=MARKER)
        journal.record("recovery_approved", approved)
        for role in APP_ROLES:
            authorization.check()
            if proof["actions"][role]:
                active, retained, _ = names_for(role, fingerprint)
                effects.restore(role, plan["replace"][role], active, retained, candidates.get(role))
        if any(proof["actions"][role] for role in APP_ROLES):
            reload_existing_proxy(plan["proxy"])
        authorization.check()
        for identity in proof["restart_resets"]:
            effects._intent(ROLE, "recovery_reset_restart", identity,
                            lambda identity=identity: effects._run("update", "--restart=unless-stopped", identity))
        restore_index(effects, proof["actions"][ROLE], fingerprint)
        for role in ORDER:
            identity = (candidates[role] if role == ROLE and proof["retain_compatible_index"]
                        else plan["replace"][role]["original"]["container_id"])
            deadline = time.monotonic() + 90
            while effects.inspect(identity)["State"].get("Health", {}).get("Status") != "healthy":
                require(time.monotonic() < deadline, "recovered_service_unhealthy")
                time.sleep(1)
        verify_http()
        require(same_peers(plan, candidates)
                and schema_revision(containers()[plan["database"]]) == TARGET_SCHEMA, "recovery_final_drift")
        receipt = {
            "status": "recovered_verified", "schema": TARGET_SCHEMA, "release": fingerprint,
            "retain_compatible_index": proof["retain_compatible_index"],
        }
        journal.record("recovered_verified", receipt)
        return receipt
