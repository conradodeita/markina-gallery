"""Small release state machine. Effects are provided by the protected host adapter."""

from __future__ import annotations

import time

from scripts.tenant_facial_photo_0136_contract import (
    FINAL,
    PRODUCT,
    ROLES,
    START,
    digest,
    require,
)


def expand(runtime, plan, selected, manifest, journal, *, candidates=()):
    """Never turn an uncertain prior DDL result into a second migration attempt."""
    revision = runtime.schema()
    if revision == FINAL:
        runtime.assert_expanded()
        require(runtime.proven_expansion(), "expansion_provenance_missing")
        journal.record("expansion_already_verified", {"schema": FINAL})
        return
    require(revision == plan["schema"] == START, "initial_schema_changed")
    runtime.assert_originals(plan)
    backup = runtime.backup(selected, plan, journal)
    require(isinstance(backup, dict) and set(backup) == {
        "snapshot_id", "archive_sha256", "archive_size_bytes", "validated_at"}, "backup_unverified")
    runtime.revalidate(plan, candidates)
    runtime.migrate(selected, manifest, journal)
    require(runtime.schema() == FINAL, "expansion_unverified")
    runtime.assert_expanded()
    runtime.assert_originals(plan)
    journal.record("expansion_verified", {"schema": FINAL})


def publish(runtime, manifest, fingerprint, journal):
    runtime.check()
    plan, selected, _activity = runtime.collect(manifest)
    require(digest(plan) == fingerprint, "publication_inventory_changed")
    runtime.assert_no_pending_journal()
    journal.begin(plan)
    candidates = {}
    # Prepare and inspect both containers before touching an active service or DB.
    for role in ROLES:
        candidates[role] = runtime.prepare_candidate(role, plan, selected[role], manifest, journal)
    runtime.revalidate(plan, candidates.values())
    expand(runtime, plan, selected, manifest, journal, candidates=candidates.values())
    runtime.revalidate(plan | {"schema": FINAL}, candidates.values())
    started = time.monotonic()
    for role in ROLES:
        runtime.check()
        runtime.activate(role, plan, candidates[role], journal)
        runtime.assert_peers(plan, candidates.values())
    runtime.finish(plan)
    runtime.assert_peers(plan, candidates.values())
    receipt = {"status": "published_verified", "product": PRODUCT, "schema": FINAL,
               "release": fingerprint, "candidates": candidates,
               "cutover_seconds": round(time.monotonic() - started, 3),
               "peers_count": plan["peers_count"]}
    journal.record("published_verified", receipt)
    return receipt


def recover(runtime, journal, fingerprint):
    proof, plan, candidates = runtime.recovery_inventory(journal)
    require(digest(proof) == fingerprint, "recovery_inventory_changed")
    require(proof["restricted_tenants"] == 0, "restricted_preferences_prevent_legacy_recovery")
    journal.record("recovery_approved", fingerprint)
    if proof["schema"] == FINAL and proof["migration_success"]:
        journal.record("migration_verified", {"schema": FINAL})
    # Stop only the new API first; then recheck preferences with no new admin writer.
    if "api" in candidates:
        runtime.stop_candidate("api", candidates["api"], plan, journal)
    if runtime.restricted_tenants() != 0:
        if "api" in candidates and proof["observed"]["api_candidate"]["running"]:
            runtime.resume_candidate("api", candidates["api"], plan, journal)
        require(False, "preferences_changed_during_recovery")
    for role in ROLES:
        runtime.restore(role, plan, candidates.get(role), journal)
        runtime.assert_peers(plan, candidates.values())
    runtime.finish(plan, expected_schema=proof["schema"])
    receipt = {"status": "recovered_verified", "release": journal.fingerprint,
               "schema": proof["schema"], "restored": {role: plan["roles"][role]["id"] for role in ROLES}}
    journal.record("recovered_verified", receipt)
    return receipt
