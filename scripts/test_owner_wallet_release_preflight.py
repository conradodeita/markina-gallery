"""Synthetic cases for the wallet release evidence gate."""

from contextlib import contextmanager
from copy import deepcopy

import pytest

from scripts.owner_wallet_release_preflight import (
    PreflightError,
    execute_staged_release,
    prepare_release,
    seal_staged_release,
    verify_originals_restored,
    verify_release_result,
)

ROLES = ("api", "web", "db", "redis", "proxy", "worker", "preview-adjustment-worker",
         "face-search-worker", "face-index-worker", "face-maintenance-worker")


@pytest.fixture
def evidence():
    bindings = {
        role: {"container_id": f"{index:064x}", "image_id": f"sha256:{index:064x}",
               "configuration": f"{index + 10:064x}"}
        for index, role in enumerate(ROLES, 1)
    }
    schema = "20261204_0134"
    expected = {
        "schema": schema, "active_sha": "1" * 40, "target_sha": "2" * 40,
        "original_publication_run": "100", "build_run": "101", "artifact_id": "102",
        "bundle_sha256": "3" * 64, "api_base_image_id": bindings["api"]["image_id"],
        "api_image_id": "sha256:" + "a" * 64, "web_image_id": "sha256:" + "b" * 64,
        "verified_restore_run": "103", "verified_restore_snapshot": "4" * 64,
        "verified_restore_sha256": "5" * 64,
    }
    bundle = {
        "status": "bundle_verified", "image_config_digests_verified": True,
        "run": "101", "artifact": "102", "bundle_sha256": "3" * 64,
        "image_manifest": {
            "platform": "linux/arm64", "target_sha": expected["target_sha"],
            **{key: expected[key] for key in ("api_base_image_id", "api_image_id", "web_image_id")},
        },
    }
    target = {"run_id": "103", "sha": "3" * 40, "attempt": "1", "target_identity": "synthetic-restore"}
    restore = {
        "status": "verified",
        "restore": {**target, "status": "validated", "schema_head": schema, "snapshot_id": "4" * 64,
                    "archive_sha256": "5" * 64, "archive_size_bytes": 4096},
        "cleanup": {**target, "status": "cleanup_verified"},
        "independent": {"temporary_container_absent": True, "temporary_workspace_absent": True},
    }
    origin = {"sha": expected["active_sha"], "phase": "published_verified", "run_id": 100,
              "bindings": deepcopy(bindings)}
    observed = {"schema": schema, "active_sha": expected["active_sha"], "wallet_mode": "unmetered",
                "http": {"local": 200, "public": 200}, "healthy_roles": ROLES, "bindings": bindings,
                "lifecycle": {"api": "e" * 64, "web": "f" * 64}}
    return expected, bundle, restore, origin, observed


def completed_observation(evidence):
    expected, _, _, _, before = evidence
    after = deepcopy(before)
    after["active_sha"] = expected["target_sha"]
    after["retained_originals"] = {}
    for role, identifier in (("api", "c"), ("web", "d")):
        current = after["bindings"][role]
        after["retained_originals"][role] = {
            "container_id": current["container_id"], "image_id": current["image_id"],
            "lifecycle": after["lifecycle"][role], "running": False,
        }
        current.update(container_id=identifier * 64, image_id=expected[f"{role}_image_id"])
    return after


def test_prepare_and_verify_only_api_web(evidence):
    prepared = prepare_release(*evidence)
    assert list(prepared["plan"]["replace"]) == ["api", "web"]
    assert set(prepared["plan"]["preserve"]) == set(ROLES) - {"api", "web"}
    assert prepare_release(*evidence)["fingerprint"] == prepared["fingerprint"]
    verified = verify_release_result(prepared, prepared["fingerprint"], completed_observation(evidence))
    assert verified == {"status": "published_verified", "fingerprint": prepared["fingerprint"],
                        "schema": "20261204_0134", "target_sha": "2" * 40, "healthy_services": 10}


@pytest.mark.parametrize(("position", "path", "value", "error"), [
    (4, ("schema",), "20261201_0133", "wallet_release_origin_mismatch"),
    (3, ("run_id",), 99, "wallet_release_origin_mismatch"),
    (4, ("bindings", "worker", "configuration"), "f" * 64, "wallet_release_bindings_mismatch"),
    (1, ("bundle_sha256",), "f" * 64, "wallet_release_bundle_mismatch"),
    (1, ("image_manifest", "api_base_image_id"), "sha256:" + "f" * 64, "wallet_release_bundle_mismatch"),
    (2, ("restore", "snapshot_id"), "f" * 64, "wallet_release_restore_mismatch"),
    (2, ("cleanup", "target_identity"), "different", "wallet_release_restore_mismatch"),
])
def test_rejects_drift_before_publication(evidence, position, path, value, error):
    current = evidence[position]
    for key in path[:-1]:
        current = current[key]
    current[path[-1]] = value
    with pytest.raises(PreflightError, match=error):
        prepare_release(*evidence)


@pytest.mark.parametrize(("path", "value", "error"), [
    (("schema",), "20261201_0133", "wallet_release_result_unhealthy"),
    (("wallet_mode",), "finite", "wallet_release_result_unhealthy"),
    (("bindings", "redis", "configuration"), "f" * 64, "wallet_release_preserved_service_changed"),
    (("retained_originals", "api", "running"), True, "wallet_release_replacement_mismatch"),
    (("bindings", "web", "image_id"), "sha256:" + "f" * 64, "wallet_release_replacement_mismatch"),
])
def test_rejects_invalid_result(evidence, path, value, error):
    prepared = prepare_release(*evidence)
    observed = completed_observation(evidence)
    current = observed
    for key in path[:-1]:
        current = current[key]
    current[path[-1]] = value
    with pytest.raises(PreflightError, match=error):
        verify_release_result(prepared, prepared["fingerprint"], observed)


def test_rejects_changed_plan_with_previous_approval(evidence):
    prepared = prepare_release(*evidence)
    prepared["plan"]["preserve"]["db"]["configuration"] = "9" * 64
    with pytest.raises(PreflightError, match="wallet_release_fingerprint_mismatch"):
        verify_release_result(prepared, prepared["fingerprint"], completed_observation(evidence))


def test_verify_rollback_requires_exact_healthy_originals(evidence):
    prepared = prepare_release(*evidence)
    observed = evidence[-1]
    observed["bindings"]["api"]["configuration"] = "f" * 64
    restored = verify_originals_restored(prepared, prepared["fingerprint"], observed)
    assert restored["status"] == "originals_restored"
    assert restored["active_sha"] == evidence[0]["active_sha"]
    observed["bindings"]["api"]["container_id"] = "c" * 64
    with pytest.raises(PreflightError, match="wallet_release_rollback_mismatch"):
        verify_originals_restored(prepared, prepared["fingerprint"], observed)


def staged_fixture(evidence):
    plan = prepare_release(*evidence)
    target = plan["plan"]["target_sha"]
    receipt = {
        "status": "staging_cleanup_verified",
        "independent": {"stage_temporary_path_absent": True, "candidate_images_present": True,
                        "active_service_count": 10},
        "staging": {
            "status": "staged_models_verified", "schema": "20261204_0134", "target_sha": target,
            "evidence_fingerprint": plan["fingerprint"], "services_preserved": 10,
            "http": {"local": 200, "public": 200}, "archive_sha256": "d" * 64, "code_sha256": "e" * 64,
            "images": {role: value["candidate_image"] for role, value in plan["plan"]["replace"].items()},
            "tags": {role: f"pyp-wallet-stage-{role}:{target}" for role in ("api", "web")},
            "model_digests": {"api": "a" * 64, "web": "b" * 64},
        },
    }
    return plan, receipt


def test_stage_receipt_binds_model_digest_and_rejects_replaced_image(evidence):
    plan, receipt = staged_fixture(evidence)
    first = seal_staged_release(plan, receipt)
    receipt["staging"]["model_digests"]["api"] = "c" * 64
    assert seal_staged_release(plan, receipt)["fingerprint"] != first["fingerprint"]
    receipt["staging"]["images"]["api"] = "sha256:" + "a1" * 32
    with pytest.raises(PreflightError, match="wallet_release_staged_models_mismatch"):
        seal_staged_release(plan, receipt)


@pytest.mark.parametrize("failure", ["authorization", "drift", "api", None])
def test_window_sequence_stops_before_web_on_failed_gate(evidence, failure):
    plan, receipt = staged_fixture(evidence)
    fingerprint = seal_staged_release(plan, receipt)["fingerprint"]
    actions = []

    class Host:
        @contextmanager
        def lock(self):
            actions.append("lock")
            yield

        def authorized(self, operation, sha, approval):
            assert (operation, sha, approval) == ("publish-owner-wallet", "2" * 40, fingerprint)
            return failure != "authorization"

        def revalidate(self, observed_plan, observed_receipt):
            assert (observed_plan, observed_receipt) == (plan, receipt)
            return fingerprint if failure != "drift" else ""

        def begin(self, approval, selection):
            assert approval == fingerprint and selection["services"] == ["api", "web"]
            actions.append("begin")

        def assert_preserved(self, preserve, schema):
            assert preserve == plan["plan"]["preserve"] and schema == "20261204_0134"

        def record(self, event, detail=None):
            actions.append(event)

        def replace(self, role, target, model_digest):
            assert target == plan["plan"]["replace"][role]
            assert model_digest == receipt["staging"]["model_digests"][role]
            actions.append(f"replace:{role}")
            return role

        def healthy(self, role, candidate):
            return candidate == role and failure != role

        def publish_routes(self, proxy_id):
            assert proxy_id == plan["plan"]["preserve"]["proxy"]["container_id"]
            actions.append("proxy_reload")

        def observe(self):
            return completed_observation(evidence)

    if failure is None:
        result = execute_staged_release(plan, receipt, fingerprint, Host())
        assert result["window_fingerprint"] == fingerprint
        assert actions == ["lock", "begin", "api_replacement_attempted", "replace:api", "api_healthy",
                           "web_replacement_attempted", "replace:web", "web_healthy", "proxy_reload", "published_verified"]
    else:
        with pytest.raises(PreflightError):
            execute_staged_release(plan, receipt, fingerprint, Host())
        assert "replace:web" not in actions
        assert ("replace:api" in actions) == (failure == "api")
        assert "published_verified" not in actions
