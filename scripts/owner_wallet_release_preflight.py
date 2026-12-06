"""Validate the 0134 wallet release evidence without changing host state."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from scripts.production_app_compose_bridge import digest

SCHEMA = "20261204_0134"
TARGET_ROLES = ("api", "web")
ROLES = frozenset((*TARGET_ROLES, "db", "redis", "proxy", "worker", "preview-adjustment-worker",
                   "face-search-worker", "face-index-worker", "face-maintenance-worker"))
HEX64 = re.compile(r"[0-9a-f]{64}")
SHA = re.compile(r"[0-9a-f]{40}")
IMAGE = re.compile(r"sha256:[0-9a-f]{64}")


class PreflightError(ValueError):
    """A sanitized release contract failure."""


def _require(valid, code):
    if not valid:
        raise PreflightError(code)


def _binding_valid(binding):
    return (
        isinstance(binding, dict) and set(binding) == {"container_id", "image_id", "configuration"}
        and HEX64.fullmatch(str(binding["container_id"])) is not None
        and IMAGE.fullmatch(str(binding["image_id"])) is not None
        and HEX64.fullmatch(str(binding["configuration"])) is not None
    )


def prepare_release(expected, bundle, restore, origin, observed):
    """Bind unchanged runtime and independently verified receipts to one plan."""
    _require(
        expected["schema"] == observed["schema"] == SCHEMA
        and expected["active_sha"] == observed["active_sha"] == origin["sha"]
        and SHA.fullmatch(expected["active_sha"]) and SHA.fullmatch(expected["target_sha"])
        and expected["active_sha"] != expected["target_sha"]
        and origin["phase"] == "published_verified"
        and str(origin["run_id"]) == expected["original_publication_run"],
        "wallet_release_origin_mismatch",
    )
    _require(
        observed["wallet_mode"] == "unmetered"
        and observed["http"] == {"local": 200, "public": 200}
        and set(observed["healthy_roles"]) == ROLES,
        "wallet_release_runtime_unhealthy",
    )
    bindings = observed["bindings"]
    _require(
        set(bindings) == ROLES and bindings == origin["bindings"]
        and all(_binding_valid(item) for item in bindings.values())
        and len({item["container_id"] for item in bindings.values()}) == len(ROLES),
        "wallet_release_bindings_mismatch",
    )
    lifecycle = observed["lifecycle"]
    _require(set(lifecycle) == set(TARGET_ROLES) and all(HEX64.fullmatch(value) for value in lifecycle.values()),
             "wallet_release_lifecycle_mismatch")
    manifest = bundle["image_manifest"]
    _require(
        bundle["status"] == "bundle_verified" and bundle["image_config_digests_verified"] is True
        and bundle["run"] == expected["build_run"] and bundle["artifact"] == expected["artifact_id"]
        and HEX64.fullmatch(expected["bundle_sha256"]) and bundle["bundle_sha256"] == expected["bundle_sha256"]
        and manifest["target_sha"] == expected["target_sha"] and manifest["platform"] == "linux/arm64"
        and manifest["api_base_image_id"] == expected["api_base_image_id"] == bindings["api"]["image_id"]
        and all(IMAGE.fullmatch(expected[f"{role}_image_id"])
                and manifest[f"{role}_image_id"] == expected[f"{role}_image_id"]
                and manifest[f"{role}_image_id"] != bindings[role]["image_id"] for role in TARGET_ROLES)
        and manifest["api_image_id"] != manifest["web_image_id"],
        "wallet_release_bundle_mismatch",
    )
    proof, cleanup = restore["restore"], restore["cleanup"]
    _require(
        restore["status"] == "verified" and proof["status"] == "validated" and proof["schema_head"] == SCHEMA
        and proof["run_id"] == expected["verified_restore_run"]
        and HEX64.fullmatch(expected["verified_restore_snapshot"])
        and proof["snapshot_id"] == expected["verified_restore_snapshot"]
        and HEX64.fullmatch(expected["verified_restore_sha256"])
        and proof["archive_sha256"] == expected["verified_restore_sha256"]
        and type(proof["archive_size_bytes"]) is int and proof["archive_size_bytes"] > 0
        and cleanup["status"] == "cleanup_verified"
        and all(cleanup[key] == proof[key] for key in ("run_id", "sha", "attempt", "target_identity"))
        and restore["independent"]["temporary_container_absent"] is True
        and restore["independent"]["temporary_workspace_absent"] is True,
        "wallet_release_restore_mismatch",
    )
    plan = {
        "profile": "owner-wallet-api-web-0134-v1",
        "schema": SCHEMA,
        "active_sha": expected["active_sha"],
        "target_sha": expected["target_sha"],
        "source_publication_run": expected["original_publication_run"],
        "bundle": {key: bundle[key] for key in ("run", "artifact", "bundle_sha256")},
        "backup": {key: proof[key] for key in ("run_id", "snapshot_id", "archive_sha256", "archive_size_bytes")},
        "replace": {role: {"original": dict(bindings[role]), "original_lifecycle": lifecycle[role],
                           "candidate_image": manifest[f"{role}_image_id"]}
                    for role in TARGET_ROLES},
        "preserve": {role: dict(bindings[role]) for role in sorted(ROLES - set(TARGET_ROLES))},
    }
    return {"plan": plan, "fingerprint": digest(plan)}


def verify_release_result(preflight, approval, observed):
    """Verify a completed replacement before accepting its receipt."""
    plan = preflight["plan"]
    _require(preflight["fingerprint"] == approval == digest(plan), "wallet_release_fingerprint_mismatch")
    replace, preserve = plan["replace"], plan["preserve"]
    _require(set(replace) == set(TARGET_ROLES) and set(preserve) == ROLES - set(TARGET_ROLES),
             "wallet_release_scope_mismatch")
    _require(
        observed["schema"] == SCHEMA and observed["active_sha"] == plan["target_sha"]
        and observed["wallet_mode"] == "unmetered" and observed["http"] == {"local": 200, "public": 200}
        and set(observed["healthy_roles"]) == ROLES,
        "wallet_release_result_unhealthy",
    )
    bindings = observed["bindings"]
    _require(set(bindings) == ROLES and all(_binding_valid(item) for item in bindings.values())
             and len({item["container_id"] for item in bindings.values()}) == len(ROLES)
             and all(bindings[role] == binding for role, binding in preserve.items()),
             "wallet_release_preserved_service_changed")
    originals = observed["retained_originals"]
    all_original_ids = {binding["container_id"] for binding in preserve.values()} | {
        source["original"]["container_id"] for source in replace.values()
    }
    _require(
        set(originals) == set(TARGET_ROLES) and all(
            originals[role] == {"container_id": source["original"]["container_id"],
                                "image_id": source["original"]["image_id"],
                                "lifecycle": source["original_lifecycle"], "running": False}
            and bindings[role]["image_id"] == source["candidate_image"]
            and bindings[role]["container_id"] not in all_original_ids for role, source in replace.items()
        ),
        "wallet_release_replacement_mismatch",
    )
    return {"status": "published_verified", "fingerprint": approval, "schema": SCHEMA,
            "target_sha": plan["target_sha"], "healthy_services": len(ROLES)}


def verify_originals_restored(preflight, approval, observed):
    """Validate an independently authorized rollback's final observation."""
    plan = preflight["plan"]
    _require(preflight["fingerprint"] == approval == digest(plan), "wallet_release_fingerprint_mismatch")
    replace, preserve = plan["replace"], plan["preserve"]
    _require(set(replace) == set(TARGET_ROLES) and set(preserve) == ROLES - set(TARGET_ROLES),
             "wallet_release_scope_mismatch")
    bindings, lifecycle = observed["bindings"], observed["lifecycle"]
    originals_restored = (
        set(bindings) == ROLES and set(lifecycle) == set(TARGET_ROLES)
        and all(bindings[role] == original for role, original in preserve.items())
        and all(_binding_valid(bindings[role]) and lifecycle[role] == source["original_lifecycle"]
                and all(bindings[role][key] == source["original"][key] for key in ("container_id", "image_id"))
                for role, source in replace.items())
    )
    _require(
        observed["schema"] == SCHEMA and observed["active_sha"] == plan["active_sha"]
        and observed["wallet_mode"] == "unmetered" and observed["http"] == {"local": 200, "public": 200}
        and set(observed["healthy_roles"]) == ROLES and originals_restored,
        "wallet_release_rollback_mismatch",
    )
    return {"status": "originals_restored", "fingerprint": approval, "schema": SCHEMA,
            "active_sha": plan["active_sha"], "healthy_services": len(ROLES)}


def seal_staged_release(preflight, receipt):
    """Bind verified Oracle models to the approval fingerprint for the window."""
    plan, stage = preflight["plan"], receipt["staging"]
    independent = receipt["independent"]
    _require(
        preflight["fingerprint"] == digest(plan)
        and plan["schema"] == stage["schema"] == SCHEMA
        and receipt["status"] == "staging_cleanup_verified"
        and stage["status"] == "staged_models_verified"
        and stage["evidence_fingerprint"] == preflight["fingerprint"]
        and stage["target_sha"] == plan["target_sha"]
        and stage["services_preserved"] == independent["active_service_count"] == len(ROLES)
        and stage["http"] == {"local": 200, "public": 200}
        and independent["stage_temporary_path_absent"] is True
        and independent["candidate_images_present"] is True,
        "wallet_release_staging_mismatch",
    )
    _require(
        set(stage["images"]) == set(stage["model_digests"]) == set(stage["tags"]) == set(TARGET_ROLES)
        and set(plan["replace"]) == set(TARGET_ROLES)
        and all(stage["images"][role] == plan["replace"][role]["candidate_image"]
                and stage["tags"][role] == f'pyp-wallet-stage-{role}:{plan["target_sha"]}'
                and HEX64.fullmatch(stage["model_digests"][role]) for role in TARGET_ROLES)
        and all(HEX64.fullmatch(stage[key]) for key in ("archive_sha256", "code_sha256")),
        "wallet_release_staged_models_mismatch",
    )
    selection = {
        "preflight_fingerprint": preflight["fingerprint"],
        "stage_receipt_digest": digest(stage),
        "target_sha": plan["target_sha"],
        "schema": SCHEMA,
        "services": list(TARGET_ROLES),
    }
    return {"selection": selection, "fingerprint": digest(selection)}


def execute_staged_release(preflight, receipt, approval, host):
    """Run the two-service sequence through an authenticated, journaled host adapter."""
    selection = seal_staged_release(preflight, receipt)
    fingerprint = selection["fingerprint"]
    plan = preflight["plan"]
    _require(approval == fingerprint, "wallet_release_window_fingerprint_mismatch")
    with host.lock():
        _require(host.authorized("publish-owner-wallet", plan["target_sha"], fingerprint) is True,
                 "wallet_release_window_not_authorized")
        _require(host.revalidate(preflight, receipt) == fingerprint, "wallet_release_window_drift")
        host.begin(fingerprint, selection["selection"])
        for role in TARGET_ROLES:
            host.assert_preserved(plan["preserve"], SCHEMA)
            host.record(f"{role}_replacement_attempted")
            candidate = host.replace(role, plan["replace"][role], receipt["staging"]["model_digests"][role])
            _require(host.healthy(role, candidate) is True, "wallet_release_candidate_unhealthy")
            host.record(f"{role}_healthy", candidate)
        host.assert_preserved(plan["preserve"], SCHEMA)
        host.publish_routes(plan["preserve"]["proxy"]["container_id"])
        result = verify_release_result(preflight, preflight["fingerprint"], host.observe())
        host.record("published_verified", result)
        return result | {"window_fingerprint": fingerprint}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("operation", choices=("prepare", "verify-result", "verify-rollback"))
    parser.add_argument("--evidence", required=True, type=Path)
    args = parser.parse_args()
    try:
        with args.evidence.open(encoding="utf-8-sig") as stream:
            evidence = json.load(stream)
        if args.operation == "prepare":
            result = prepare_release(**evidence)
        else:
            verify = verify_release_result if args.operation == "verify-result" else verify_originals_restored
            result = verify(**evidence)
    except PreflightError as error:
        parser.exit(1, str(error) + "\n")
    except (OSError, ValueError, TypeError, KeyError):
        parser.exit(1, "wallet_release_evidence_invalid\n")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
