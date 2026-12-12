"""State transitions for the 0137 release. The host adapter owns all effects."""

import re

from scripts.credit_catalog_0137_contract import PRODUCT, ROLES, digest
from scripts.credit_catalog_0137_migration import FINAL, START


class PublicationRefused(RuntimeError):
    pass


def require(condition, code):
    if not condition:
        raise PublicationRefused("credit_catalog_0137_" + code)


def valid_backup(receipt):
    return (
        isinstance(receipt, dict)
        and set(receipt) == {"snapshot_id", "archive_sha256", "archive_size_bytes", "validated_at"}
        and all(isinstance(receipt[key], str) and re.fullmatch(r"[a-f0-9]{64}", receipt[key])
                for key in ("snapshot_id", "archive_sha256"))
        and type(receipt["archive_size_bytes"]) is int
        and receipt["archive_size_bytes"] > 0
        and isinstance(receipt["validated_at"], str)
        and bool(receipt["validated_at"].strip())
    )


def publish(runtime, manifest, fingerprint, journal):
    plan, selected, _activity = runtime.collect(manifest)
    runtime.check()
    require(digest(plan) == fingerprint, "inventory_changed")
    require(plan.get("schema") == START and runtime.schema() == START, "initial_schema_invalid")
    require(plan.get("manifest") == digest(manifest) and manifest.get("product") == PRODUCT,
            "manifest_changed")
    require(set(manifest.get("images", ())) == set(ROLES), "candidate_scope_invalid")
    runtime.assert_no_pending_journal()
    runtime.revalidate(plan, ())
    journal.begin(plan)

    candidates = {role: runtime.prepare_candidate(role, plan, selected[role], manifest, journal) for role in ROLES}
    require(len(set(candidates.values())) == len(ROLES), "candidate_identity_reused")
    runtime.revalidate(plan, tuple(candidates.values()))

    receipt = runtime.backup(selected, plan, journal)
    require(valid_backup(receipt), "backup_unverified")
    # The identity-bound backup runner records its verified receipt in this journal.
    runtime.check()
    runtime.revalidate(plan, tuple(candidates.values()))
    runtime.migrate(selected, manifest, journal)
    require(runtime.schema() == FINAL, "expansion_unverified")
    runtime.assert_expanded()
    journal.record("expansion_verified", {"schema": FINAL})

    expanded = {**plan, "schema": FINAL}
    runtime.revalidate(expanded, tuple(candidates.values()))
    for role in ROLES:
        runtime.check()
        runtime.activate(role, expanded, candidates[role], journal)
        runtime.assert_peers(plan, tuple(candidates.values()))
    runtime.finish(expanded)
    runtime.assert_peers(plan, tuple(candidates.values()))
    result = {"status": "published_verified", "product": PRODUCT, "schema": FINAL, "candidates": candidates}
    journal.record("published_verified", result)
    return result


def recover(runtime, fingerprint, journal):
    runtime.check()
    proof, plan, candidates = runtime.recovery_inventory(journal)
    require(digest(proof) == fingerprint and plan.get("product") == PRODUCT, "recovery_inventory_changed")
    require(proof.get("schema") in (START, FINAL) and runtime.schema() == proof["schema"],
            "recovery_schema_invalid")
    require(set(candidates) <= set(ROLES), "candidate_scope_invalid")
    require(runtime.original_images_match(plan), "recovery_images_incompatible")
    journal.record("recovery_approved", fingerprint)
    for role in ROLES:
        runtime.check()
        runtime.restore(role, plan, candidates.get(role), journal)
        runtime.assert_peers(plan, tuple(candidates.values()))
    runtime.finish(plan, expected_schema=proof["schema"])
    runtime.assert_peers(plan, tuple(candidates.values()))
    result = {"status": "recovered_verified", "product": PRODUCT, "schema": proof["schema"]}
    journal.record("recovered_verified", result)
    return result
