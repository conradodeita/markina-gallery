"""Publication and recovery transitions for an already expanded database."""

from scripts.credit_catalog_0137_contract import FINAL, ROLES, digest
from scripts.credit_editor_0137_contract import PRODUCT, require


def publish(runtime, manifest, fingerprint, journal):
    plan, originals, _ = runtime.collect(manifest)
    runtime.check()
    require(digest(plan) == fingerprint, "inventory_changed")
    require(plan["product"] == PRODUCT and plan["manifest"] == digest(manifest), "manifest_changed")
    require(plan["schema"] == FINAL and runtime.schema() == FINAL, "schema_changed")
    runtime.assert_no_pending_journal()
    runtime.assert_expanded()
    runtime.revalidate(plan)
    journal.begin(plan)

    candidates = {role: runtime.prepare_candidate(role, plan, originals[role], manifest, journal) for role in ROLES}
    require(len(set(candidates.values())) == len(ROLES), "candidate_identity_reused")
    runtime.revalidate(plan, tuple(candidates.values()))
    runtime.activate("api", plan, candidates["api"], journal)
    runtime.assert_peers(plan, candidates.values())
    runtime.finish(plan)
    runtime.assert_active("api", candidates["api"], plan, journal.fingerprint)
    runtime.assert_peers(plan, candidates.values())
    runtime.assert_expanded()

    # Starting web can expose the new write contract before its healthcheck returns.
    journal.record("web_exposure_intent", candidates["web"])
    runtime.activate("web", plan, candidates["web"], journal)
    runtime.finish(plan)
    for role in ROLES:
        runtime.assert_active(role, candidates[role], plan, journal.fingerprint)
    runtime.assert_peers(plan, candidates.values())
    result = {"status": "published_verified", "product": PRODUCT, "schema": FINAL, "candidates": candidates}
    journal.record("published_verified", result)
    return result


def recover(runtime, fingerprint, journal):
    proof, plan, candidates = runtime.recovery_inventory(journal)
    runtime.check()
    require(digest(proof) == fingerprint, "recovery_inventory_changed")
    require(proof["schema"] == FINAL and runtime.schema() == FINAL, "recovery_schema_changed")
    require(runtime.original_images_match(plan), "recovery_original_images_changed")
    keep_api = proof["keep_compatible_api"]
    if keep_api:
        require("api" in candidates, "compatible_api_missing")
        runtime.assert_active("api", candidates["api"], plan, journal.fingerprint)
    journal.record("recovery_approved", fingerprint)
    for role in (("web",) if keep_api else ("web", "api")):
        runtime.restore(role, plan, candidates.get(role), journal)
        runtime.assert_peers(plan, candidates.values())
    runtime.finish(plan)
    if keep_api:
        runtime.assert_active("api", candidates["api"], plan, journal.fingerprint)
    runtime.assert_peers(plan, candidates.values())
    result = {"status": "recovered_verified", "product": PRODUCT, "schema": FINAL,
              "compatible_api_retained": keep_api}
    journal.record("recovered_verified", result)
    return result
