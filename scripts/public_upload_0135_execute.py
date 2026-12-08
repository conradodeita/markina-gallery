"""Inventory and cutover for the reviewed three-service upload release on 0135."""

from __future__ import annotations

from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_host_observation import lifecycle_configuration
from scripts.login_photo_release_contract import ROLES as APP_ROLES
from scripts.login_photo_release_contract import validate_manifest
from scripts.login_photo_release_execute import ensure_root, verify_http
from scripts.login_photo_release_inventory import (
    TARGET_SCHEMA,
    schema_revision,
    select_runtime,
)
from scripts.owner_wallet_release_docker import (
    RELEASE_LABEL,
    WalletDockerEffects,
    prepare_replacement,
    reload_existing_proxy,
)
from scripts.owner_wallet_release_journal import ReleaseJournal
from scripts.owner_wallet_release_stage import docker, image, prove_model
from scripts.prepare_public_upload_index_overlay import IMAGE
from scripts.public_upload_index_docker import INDEX_ID, MARKER, IndexEffects
from scripts.public_upload_index_docker import prepare as prepare_index
from scripts.public_upload_index_stage import (
    ROLE,
    candidate_tag,
    require,
    verify_candidate,
)
from scripts.web_only_release_contract import digest, validate_role_image
from scripts.web_only_release_host import containers, peers

ACTIVE_APP_REV = "3b96ddb5d0d4bb877e2566295fb3ec136a5ab711"
REVISION_LABEL = "org.opencontainers.image.revision"
ORDER = (ROLE, *APP_ROLES)
PROFILE = "public-upload-0135-v1"


def check_drained(db: dict) -> None:
    query = (
        b"BEGIN TRANSACTION READ ONLY; SET LOCAL statement_timeout='5s'; "
        b"SELECT count(*) FROM public.facial_job WHERE kind IN ('index', 'index_gemma') AND status = 'processing'; "
        b"COMMIT;"
    )
    entry = 'exec psql -XqAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
    require(docker("exec", "-i", db["Id"], "sh", "-c", entry, data=query).strip() == b"0",
            "processing_leases_remaining")


def collect(manifest: dict) -> tuple[dict, dict, dict]:
    revision = manifest["revision"]
    validate_manifest(manifest, revision, manifest["build_run_id"])
    all_items = containers()
    selected = select_runtime(all_items)
    require(schema_revision(selected["db"]) == TARGET_SCHEMA, "schema_changed")
    verify_http()
    selected[ROLE] = all_items[INDEX_ID]

    old_index = image(IMAGE)
    candidate = image(candidate_tag(revision))
    verify_candidate(old_index, candidate, revision)
    require(selected[ROLE]["Image"] == IMAGE, "index_base_changed")
    index_source, index_body = prepare_index(selected[ROLE], old_index, candidate, revision)
    replace = {ROLE: index_source}
    for name in APP_ROLES:
        current = selected[name]
        original = image(current["Image"])
        require(original["Config"]["Labels"].get(REVISION_LABEL) == ACTIVE_APP_REV, "app_baseline_changed")
        descriptor = manifest["images"][name]
        updated = image(descriptor["tag"])
        validate_role_image(updated, {**descriptor, "product_sha": revision}, name)
        replace[name] = {
            "original": bridge.adoption_runtime_binding({name: current})[name],
            "original_lifecycle": lifecycle_configuration(current),
            "candidate_image": updated["Id"],
            "model_digest": prove_model(bridge, name, current, original, updated, revision),
        }
    excluded = {selected[name]["Id"] for name in ORDER}
    stable = peers(all_items, excluded)
    plan = {
        "profile": PROFILE, "revision": revision, "schema": TARGET_SCHEMA,
        "manifest": digest(manifest), "replace": replace,
        "proxy": selected["proxy"]["Id"], "database": selected["db"]["Id"],
        "peers_digest": digest(stable), "peers_count": len(stable),
    }
    return plan, selected, index_body


def same_peers(plan, candidates):
    ignored = {plan["replace"][name]["original"]["container_id"] for name in ORDER}
    return digest(peers(containers(), ignored | set(candidates.values()))) == plan["peers_digest"]


def publish(manifest, fingerprint, authorization, host, root):
    with host.lock():
        authorization.check()
        plan, selected, index_body = collect(manifest)
        require(fingerprint == digest(plan), "inventory_approval_changed")
        ensure_root(root)
        require(all(ReleaseJournal(root, path.stem).read()[-1]["event"] in {
            "published_verified", "recovered_verified",
        } for path in root.glob("*.jsonl")), "earlier_attempt_pending")
        stage = {
            "target_sha": manifest["revision"],
            "tags": {name: manifest["images"][name]["tag"] for name in APP_ROLES},
            "images": {name: manifest["images"][name]["image_id"] for name in APP_ROLES},
            "model_digests": {name: plan["replace"][name]["model_digest"] for name in APP_ROLES},
        }
        prepared = {}
        for name in APP_ROLES:
            prepared[name] = prepare_replacement(name, plan["replace"][name], selected[name], stage, fingerprint)
            prepared[name]["retained"] = f"pyp-public-upload-retained-{name}-{fingerprint[:12]}"
            labels = prepared[name]["body"]["Labels"]
            labels.pop(RELEASE_LABEL)
            previous_marker = selected[name]["Config"]["Labels"].get(RELEASE_LABEL)
            if previous_marker is not None:
                labels[RELEASE_LABEL] = previous_marker
            labels[MARKER] = fingerprint

        journal = ReleaseJournal(root, fingerprint)
        journal.begin(plan)
        app = WalletDockerEffects(host._assert_locked, journal, release_label=MARKER)
        index = IndexEffects(host._assert_locked, journal, release_label=MARKER)
        for item in prepared.values():
            app._no_container(item["retained"])
        candidates = {}
        try:
            authorization.check()
            candidates[ROLE] = index.replace_index(plan["replace"][ROLE], index_body,
                                                   lambda: check_drained(selected["db"]))
            require(index.healthy(ROLE, candidates[ROLE], index_body), "index_candidate_unhealthy")
            require(same_peers(plan, candidates), "peers_changed_after_index")
            for name in APP_ROLES:
                authorization.check()
                candidates[name] = app.replace(name, plan["replace"][name], prepared[name])
                require(app.healthy(name, candidates[name], prepared[name]), "app_candidate_unhealthy")
                require(same_peers(plan, candidates), "peers_changed_after_app")
            journal.record("proxy_reload_attempted", plan["proxy"])
            reload_existing_proxy(plan["proxy"])
            verify_http()
            require(index.healthy(ROLE, candidates[ROLE], index_body), "index_candidate_unhealthy_final")
            require(schema_revision(selected["db"]) == TARGET_SCHEMA and same_peers(plan, candidates),
                    "final_inventory_changed")
        except Exception:
            journal.record("recovery_inventory_required")
            raise
        receipt = {
            "status": "published_verified", "schema": TARGET_SCHEMA, "release": fingerprint,
            "revision": plan["revision"], "candidates": candidates, "peers_count": plan["peers_count"],
        }
        journal.record("published_verified", receipt)
        return receipt
