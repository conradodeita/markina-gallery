"""State transitions for the protected signup publication."""

from scripts.credit_catalog_0137_execute import valid_backup
from scripts.tenant_signup_0138_contract import (
    FINAL,
    PRODUCT,
    ROLES,
    START,
    digest,
    require,
    validate_release_inventory,
)


def publish(runtime, manifest, approval, journal, *, previous_release=None):
    if previous_release is None:
        plan, selected, _activity = runtime.collect(manifest)
        expected_schema = START
    else:
        plan, selected, _activity = runtime.collect_resume(manifest, previous_release)
        expected_schema = FINAL
    validate_release_inventory(plan, manifest, approval, expected_schema=expected_schema)
    runtime.require_exact_image_evidence(manifest)
    runtime.assert_no_pending_journal()
    journal.begin(plan)
    prepared = {
        role: runtime.prepare_candidate(role, plan, selected[role], manifest, journal)
        for role in ROLES
    }
    candidates = tuple(prepared.values())
    require(len(set(candidates)) == len(ROLES), "candidate_identity_reused")
    runtime.revalidate(plan, candidates)
    require(valid_backup(runtime.backup(selected, plan, journal)), "backup_unverified")
    runtime.revalidate(plan, candidates)

    runtime.drain_writers(plan, journal)
    runtime.assert_drained(plan)
    if expected_schema == START:
        runtime.migrate(selected, manifest, journal)
    runtime.assert_signup_closed()
    journal.record("expansion_verified", {"schema": FINAL})

    for role in ROLES:
        runtime.activate(role, plan, prepared[role], journal)
        runtime.assert_peers(plan, candidates)
        if role == "api":
            runtime.verify_live(plan, FINAL)
            journal.record("new_api_previous_web_verified", prepared[role])
    runtime.resume_workers(plan, journal)
    runtime.verify_live(plan, FINAL)
    runtime.assert_peers(plan, candidates)
    result = {"status": "published_verified", "product": PRODUCT, "schema": FINAL, "candidates": prepared}
    journal.record("published_verified", result)
    return result


def recover(runtime, approval, journal):
    proof, plan, candidates = runtime.recovery_inventory(journal)
    require(digest(proof) == approval and proof["schema"] in {START, FINAL}
            and runtime.schema() == proof["schema"] and runtime.original_images_match(plan),
            "recovery_inventory_changed")
    if proof["schema"] == FINAL:
        runtime.require_exact_image_evidence(runtime.manifest)
        runtime.assert_signup_closed()
    journal.record("recovery_approved", approval)
    for role in ROLES:
        runtime.restore(role, plan, candidates.get(role), journal)
    runtime.resume_workers(plan, journal)
    runtime.verify_live(plan, proof["schema"])
    runtime.assert_peers(plan, candidates.values())
    result = {"status": "recovered_verified", "product": PRODUCT, "schema": proof["schema"]}
    journal.record("recovered_verified", result)
    return result
