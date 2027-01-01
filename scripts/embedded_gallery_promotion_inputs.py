"""Conferência offline de arquivos protegidos fornecidos ao ensaio."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from scripts import embedded_gallery_release_inventory as probe
from scripts.embedded_gallery_release_bundle import FROM, TO, verify

ROLES = {"api": probe.API, "web": probe.WEB, "worker": probe.WORKER, "proxy": probe.PROXY}
CHECKS = frozenset({"api_health", "direct_login", "web_health", "worker_health",
                   "proxy_switch", "proxy_restore"})
REPOSITORY = "conradodeita/markina-gallery"
RUN_ARTIFACTS = {
    "prepare": "embedded-gallery-release",
    "inventory": "embedded-gallery-inventory",
    "approve": "embedded-gallery-approval",
}


def require(condition, code):
    if not condition:
        raise ValueError(code)


def validated_inputs(receipt, report, folder, expected_sha):
    require(receipt["state"] == "package_approved" and receipt["sha"] == expected_sha
            and report["collector_sha"] == expected_sha, "approval_sha")
    inventory = report["inventory"]
    fingerprint = hashlib.sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest()
    require(receipt["inventory"] == report["fingerprint"] == fingerprint, "inventory_fingerprint")
    require(inventory["schema"] == FROM, "inventory_schema")
    verify(folder, expected_sha, receipt["bundle"])
    previous_images = {role: inventory["services"][name]["image"] for role, name in ROLES.items()}
    require(all(re.fullmatch(r"sha256:[0-9a-f]{64}", image) for image in previous_images.values()),
            "inventory_image_ids")
    return {
        "sha": expected_sha, "bundle_fingerprint": receipt["bundle"],
        "inventory_fingerprint": fingerprint, "schema_from": FROM, "schema_to": TO,
        "previous_images": previous_images,
    }


def verify_reversal_evidence(inputs, evidence):
    """Confere a associação de uma futura evidência. Não autentica sua origem."""
    require(evidence["inventory_fingerprint"] == inputs["inventory_fingerprint"], "reversal_inventory")
    require(evidence["schema"] == inputs["schema_to"], "reversal_schema")
    require(evidence["images"] == inputs["previous_images"], "reversal_image_ids")
    require(evidence["checks"] == dict.fromkeys(CHECKS, True), "reversal_checks")


def review_provenance(receipt, report, sha, get):
    prefix = f"repos/{REPOSITORY}"
    require(get(f"{prefix}/git/ref/heads/main")["object"]["sha"] == sha, "main_changed")
    runs = {"prepare": receipt["preparation"], "inventory": report["run"], "approve": receipt["approval"]}
    verified = {}
    for stage, run_id in runs.items():
        require(isinstance(run_id, str) and re.fullmatch(r"[1-9][0-9]{0,19}", run_id), "invalid_run")
        path = f"{prefix}/actions/runs/{run_id}"
        run = get(path)
        require(
            str(run["id"]) == run_id and run["head_sha"] == sha and run["head_branch"] == "main"
            and run["head_repository"]["full_name"] == REPOSITORY and run["event"] == "workflow_dispatch"
            and run["run_attempt"] == 1 and run["status"] == "completed" and run["conclusion"] == "success"
            and run["path"] == f".github/workflows/embedded-gallery-release-{stage}.yml",
            "run_provenance",
        )
        listing = get(f"{path}/artifacts?per_page=100")
        require(listing["total_count"] == 1 and len(listing["artifacts"]) == 1, "artifact_count")
        artifact = listing["artifacts"][0]
        require(
            artifact["name"] == RUN_ARTIFACTS[stage] and artifact["expired"] is False
            and re.fullmatch(r"sha256:[0-9a-f]{64}", artifact.get("digest") or ""),
            "artifact_provenance",
        )
        verified[stage] = {"run": run_id, "artifact_id": artifact["id"], "digest": artifact["digest"]}
    require(get(f"{prefix}/git/ref/heads/main")["object"]["sha"] == sha, "main_changed")
    return verified


def github_get(path):
    response = subprocess.run(["gh", "api", path], check=True, capture_output=True, timeout=30)
    return json.loads(response.stdout)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--check-provenance", action="store_true")
    args = parser.parse_args()
    receipt = json.loads(args.receipt.read_bytes())
    report = json.loads(args.inventory.read_bytes())
    inputs = validated_inputs(receipt, report, args.package, args.sha)
    if args.check_provenance:
        inputs["artifact_provenance"] = review_provenance(receipt, report, args.sha, github_get)
    print(json.dumps(inputs, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
