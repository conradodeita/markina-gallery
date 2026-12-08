"""Approve and apply the additive expansion, replace the pair, or recover the pair."""

from __future__ import annotations

import stat
import time

from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_host_observation import lifecycle_configuration
from scripts.login_photo_release_contract import ROLES
from scripts.login_photo_release_inventory import (
    API_WEB_PROFILE,
    INITIAL_SCHEMA,
    NAMES,
    TARGET_SCHEMA,
    observe,
    require,
    schema_revision,
)
from scripts.login_photo_release_oneoff import (
    MARKER,
    backup_source,
    database_input,
    run_oneoff,
)
from scripts.owner_wallet_release_docker import (
    RELEASE_LABEL,
    WalletDockerEffects,
    prepare_replacement,
    reload_existing_proxy,
)
from scripts.owner_wallet_release_journal import ReleaseJournal, recovery_actions
from scripts.owner_wallet_release_stage import image
from scripts.web_only_release_contract import HEX, digest
from scripts.web_only_release_host import containers, http_health, peers


def publication_plan(manifest, *, schema=INITIAL_SCHEMA):
    plan, selected = observe(manifest, manifest["revision"], manifest["build_run_id"], schema=schema)
    items = containers()
    require(same_peers(plan, items), "peers_changed")
    if schema == INITIAL_SCHEMA:
        plan["backup"] = backup_source(items)
        database_input(selected["api"], selected["db"])
    return plan, selected


def same_peers(plan, items, candidates=()):
    excluded = {plan["replace"][role]["original"]["container_id"] for role in ROLES}
    return digest(peers(items, excluded | set(candidates))) == plan["peers_digest"]


def ensure_root(root):
    require(not any(path.is_symlink() for path in (root, *root.parents)), "state_path_invalid")
    root.mkdir(mode=0o700, exist_ok=True)
    info = root.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o700, "state_invalid")


def retained_name(role, fingerprint):
    return f"pyp-login-photo-retained-{role}-" + fingerprint[:12]


def verify_http():
    for attempt in range(4):
        try:
            http_health()
            return
        except (ValueError, OSError):
            if attempt == 3:
                raise
            time.sleep(5)


def check_current_services(effects, plan, prepared, candidates):
    for role in ROLES:
        require(effects.healthy(role, candidates[role], prepared[role]), "candidate_unhealthy_" + role)
    require(same_peers(plan, containers(), candidates.values()), "peers_changed")
    verify_http()
    require(same_peers(plan, containers(), candidates.values()), "peers_changed")


def publish(manifest, fingerprint, authorization, host, root, *, schema=INITIAL_SCHEMA):
    with host.lock():
        authorization.check()
        plan, selected = publication_plan(manifest, schema=schema)
        require(digest(plan) == fingerprint, "approval_inventory_changed")
        candidate = {"target_sha": manifest["revision"],
                     "tags": {role: manifest["images"][role]["tag"] for role in ROLES},
                     "images": {role: manifest["images"][role]["image_id"] for role in ROLES},
                     "model_digests": {role: plan["replace"][role]["model_digest"] for role in ROLES}}
        prepared = {}
        for role in ROLES:
            replacement = prepare_replacement(role, plan["replace"][role], selected[role], candidate, fingerprint)
            require(replacement["name"] == NAMES[role], "replacement_name_invalid")
            replacement["retained"] = retained_name(role, fingerprint)
            labels = replacement["body"]["Labels"]
            labels.pop(RELEASE_LABEL)
            original_labels = selected[role]["Config"]["Labels"]
            if RELEASE_LABEL in original_labels:
                labels[RELEASE_LABEL] = original_labels[RELEASE_LABEL]
            labels[MARKER] = fingerprint
            prepared[role] = replacement
        ensure_root(root)
        journal = ReleaseJournal(root, fingerprint)
        require(not any(ReleaseJournal(root, path.stem).read()[-1]["event"] not in
                        {"published_verified", "recovered_verified"} for path in root.glob("*.jsonl")),
                "earlier_attempt_pending")
        journal.begin(plan)
        effects = WalletDockerEffects(host._assert_locked, journal, release_label=MARKER)
        for role in ROLES:
            effects._no_container(prepared[role]["retained"])
        backup = None
        if schema == INITIAL_SCHEMA:
            private = database_input(selected["api"], selected["db"])
            backup = run_oneoff("backup", plan["backup"]["image"], private, selected["db"], journal, effects, host)
            authorization.check()
            after_backup, selected = publication_plan(manifest, schema=schema)
            require(after_backup == plan, "inventory_changed_after_backup")
            require(not image(candidate["images"]["api"])["Config"].get("Volumes"), "migration_image_volumes_invalid")
            run_oneoff("migration", candidate["images"]["api"], private, selected["db"], journal, effects, host)
            require(same_peers(plan, containers()), "peers_changed_after_migration")
        candidates = {}
        for role in ROLES:
            authorization.check()
            candidates[role] = effects.replace(role, plan["replace"][role], prepared[role])
            require(effects.healthy(role, candidates[role], prepared[role]), "candidate_unhealthy_" + role)
            require(same_peers(plan, containers(), candidates.values()), "peers_changed")
        journal.record("proxy_reload_attempted", plan["proxy"])
        reload_existing_proxy(plan["proxy"])
        journal.record("proxy_reloaded", plan["proxy"])
        check_current_services(effects, plan, prepared, candidates)
        require(schema_revision(selected["db"]) == TARGET_SCHEMA, "final_schema_changed")
        for role in ROLES:
            original = effects.inspect(plan["replace"][role]["original"]["container_id"])
            require(original["Name"] == "/" + retained_name(role, fingerprint)
                    and original["State"]["Running"] is False, "original_not_retained_" + role)
        receipt = {"status": "published_verified", "release": fingerprint, "schema": TARGET_SCHEMA,
                   "revision": manifest["revision"], "backup": backup, "candidates": candidates,
                   "peers_count": plan["peers_count"]}
        journal.record("published_verified", receipt)
        return receipt


def journal_id(rows, event):
    found = [row["detail"] for row in rows if row["event"] == event]
    require(len(found) <= 1 and all(HEX.fullmatch(value) for value in found), "journal_identity_invalid")
    return found[0] if found else None


def recovery_inventory(manifest, fingerprint, root, *, schema=INITIAL_SCHEMA):
    journal = ReleaseJournal(root, fingerprint)
    rows = journal.read()
    plan = rows[0]["detail"]
    require(digest(plan) == fingerprint and plan["manifest_digest"] == digest(manifest)
            and rows[-1]["event"] != "recovered_verified", "recovery_manifest_invalid")
    require((plan["profile"] == API_WEB_PROFILE) == (schema == TARGET_SCHEMA), "recovery_profile_invalid")
    items = containers()
    for kind in ("backup", "migration"):
        cid = journal_id(rows, kind + "_identified")
        started = any(row["event"] == kind + "_create_attempted" for row in rows)
        require(not started or (cid and cid not in items
                and any(row["event"] == kind + "_cleanup_attempted" for row in rows)), "oneoff_outcome_unknown")
    candidates, observed, actions = {}, {}, {}
    for role in ROLES:
        source = plan["replace"][role]
        cid = source["original"]["container_id"]
        old = items[cid]
        require(old["Image"] == source["original"]["image_id"]
                and lifecycle_configuration(old) == source["original_lifecycle"], "original_drift_" + role)
        states = {cid: {"name": old["Name"].lstrip("/"), "running": old["State"]["Running"]}}
        candidate = journal_id(rows, role + "_candidate_identified")
        require(candidate or not any(row["event"] == role + "_create_attempted" for row in rows),
                "candidate_outcome_unknown_" + role)
        if candidate:
            new = items[candidate]
            require(new["Image"] == source["candidate_image"]
                    and new["Config"]["Labels"].get(MARKER) == fingerprint
                    and new["Config"]["Labels"].get("com.docker.compose.service") == role, "candidate_drift_" + role)
            candidates[role] = candidate
            states[candidate] = {"name": new["Name"].lstrip("/"), "running": new["State"]["Running"]}
        retained = retained_name(role, fingerprint)
        abandoned = f"pyp-wallet-abandoned-{role}-{fingerprint[:12]}"
        names = {NAMES[role], retained, abandoned}
        require(not any(item["Name"].lstrip("/") in names and identity not in states
                        for identity, item in items.items()), "unknown_name_occupant_" + role)
        actions[role] = recovery_actions(role, cid, candidate, states, NAMES[role], retained, abandoned)
        observed.update(states)
    require(same_peers(plan, items, candidates.values()), "recovery_peers_changed")
    observed_schema = schema_revision(items[plan["database"]])
    require(schema != TARGET_SCHEMA or observed_schema == schema, "recovery_schema_changed")
    proof = {"release": fingerprint, "schema": observed_schema, "actions": actions, "observed": observed,
             "bindings": bridge.adoption_runtime_binding({identity: items[identity] for identity in observed}),
             "journal_digest": digest(rows), "peers_digest": plan["peers_digest"]}
    return proof, journal, plan, candidates


def recover(manifest, fingerprint, approved, authorization, host, root, *, schema=INITIAL_SCHEMA):
    with host.lock():
        authorization.check()
        proof, journal, plan, candidates = recovery_inventory(manifest, fingerprint, root, schema=schema)
        require(digest(proof) == approved, "recovery_approval_changed")
        effects = WalletDockerEffects(host._assert_locked, journal, release_label=MARKER)
        journal.record("recovery_approved", approved)
        for role in ROLES:
            authorization.check()
            effects.restore(role, plan["replace"][role], NAMES[role],
                            retained_name(role, fingerprint), candidates.get(role))
            cid = plan["replace"][role]["original"]["container_id"]
            deadline = time.monotonic() + 90
            while effects.inspect(cid)["State"].get("Health", {}).get("Status") != "healthy":
                require(time.monotonic() < deadline, "restored_unhealthy_" + role)
                time.sleep(1)
        if any(proof["actions"][role] for role in ROLES):
            journal.record("recovery_proxy_reload_attempted", plan["proxy"])
            reload_existing_proxy(plan["proxy"])
        verify_http()
        items = containers()
        require(same_peers(plan, items, candidates.values())
                and schema_revision(items[plan["database"]]) == proof["schema"], "recovery_final_drift")
        receipt = {"status": "recovered_verified", "release": fingerprint, "schema": proof["schema"],
                   "restored": {role: plan["replace"][role]["original"]["container_id"] for role in ROLES}}
        journal.record("recovered_verified", receipt)
        return receipt
