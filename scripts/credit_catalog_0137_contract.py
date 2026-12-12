"""Exact source and image contract for publishing the 0137 credit catalog."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

from scripts.web_only_release_contract import digest

PRODUCT = "1d7fa4710de1e44070e809e8e5df1065f01545c8"
BASE = "a5afe4a7c166844be395d167cbe0c8aa18c974d7"
WEB_IMAGE = "sha256:29b4e7002d8066075db93dcbe1eff62702669afbf11565aa31ebe4f72106bc1e"
API_IMAGE = "sha256:0a3ed381181296f667e2206962c7486ce152d3ae3cb828e2862c8172420d3798"
START = "20261209_0136"
FINAL = "20261211_0137"
MIGRATION = "backend/migrations/versions/20261211_0137_credit_package_presentation.py"
MIGRATION_SHA256 = "de936288baa142ce905c80e4a255d14ad5fc332e3bc609b88a57e41d982eeebc"
PROFILE = "credit-catalog-0137-v1"
MARKER = "io.pickyourpic.credit-catalog.0137"
ROLES = ("api", "web")
SHA = re.compile(r"[a-f0-9]{40}")
HEX = re.compile(r"[a-f0-9]{64}")
IMAGE = re.compile(r"sha256:[a-f0-9]{64}")
API_MODULES = ("app/auth.py", "app/main.py", "app/photographer_credits.py")
LOCK_MS = 250
STATEMENT_MS = 2000
ROOT = Path(__file__).resolve().parents[1]


class Refusal(ValueError):
    """Only fixed, non-private error codes cross the operational boundary."""


def require(condition, reason):
    if not condition:
        raise Refusal("credit_catalog_0137_" + reason)


def prepare_stage(phase):
    require(phase in {"inventory_before_build", "inventory_approved", "api_probe", "api_build", "api_verified",
                      "web_probe", "web_compile", "web_build", "web_verified", "inventory_after_build",
                      "manifest_write", "completed"}, "diagnostic_phase_invalid")
    print(json.dumps({"prepare_stage": phase}), flush=True)


def candidate_tag(role, support):
    require(role in ROLES and isinstance(support, str) and SHA.fullmatch(support), "candidate_reference_invalid")
    return f"pyp-credit-catalog-0137-{role}:{PRODUCT}-{support}"


def source_hash(body):
    return hashlib.sha256(body.replace(b"\r\n", b"\n")).hexdigest()


def git(*args, cwd=ROOT):
    return subprocess.run(["git", "-c", "safe.directory=" + str(cwd), *args], cwd=cwd,
                          capture_output=True, check=True, timeout=30).stdout


def verify_source(support):
    require(isinstance(support, str) and SHA.fullmatch(support), "support_invalid")
    git("merge-base", "--is-ancestor", PRODUCT, support)
    paths = git("diff", "--name-only", PRODUCT, support, "--", "backend", "frontend", "docker").decode().splitlines()
    require(all(path.startswith("backend/tests/") for path in paths), "product_changed")
    require(source_hash(git("show", support + ":" + MIGRATION)) == MIGRATION_SHA256, "migration_changed")


def verify_chain(start, final, body):
    require((start, final) == (START, FINAL) and source_hash(body) == MIGRATION_SHA256, "migration_changed")


def verify_web_base(image):
    require(image == WEB_IMAGE, "web_baseline_image_changed")


def reviewed_sources():
    return {path: git("show", PRODUCT + ":backend/" + path) for path in API_MODULES}


def prove_api_sources(before, after):
    """Only the reviewed entry-boundary changes may differ; all engines stay exact."""
    expected = reviewed_sources()
    require(set(after) == set(before) | set(API_MODULES), "api_source_scope_changed")
    for path, body in after.items():
        if path in expected:
            require(source_hash(body) == source_hash(expected[path]), "api_product_changed")
        else:
            require(body == before[path], "api_unreviewed_source_changed")
    for path in API_MODULES:
        require(path in before and source_hash(before[path]) == source_hash(git("show", BASE + ":backend/" + path)),
                "api_original_source_changed")
    return digest({path: source_hash(body) for path, body in sorted(after.items())})


COMPATIBILITY = "openspec/changes/publish-credit-package-catalog-0137/compatibility.json"


def verify_compatibility(support):
    try:
        evidence = json.loads(git("show", support + ":" + COMPATIBILITY))
    except (subprocess.CalledProcessError, ValueError) as exc:
        raise Refusal("credit_catalog_0137_compatibility_evidence_missing") from exc
    require(isinstance(evidence, dict) and set(evidence) == {"product", "baseline_images", "checks", "ci_run"}
            and evidence["product"] == PRODUCT
            and evidence["baseline_images"] == {"api": API_IMAGE, "web": WEB_IMAGE}
            and evidence["checks"] == {
                "previous_api_with_expanded_schema": True,
                "previous_workers_with_expanded_schema": True,
                "candidate_api_with_expanded_schema": True,
                "candidate_web_with_candidate_api": True,
            }
            and type(evidence["ci_run"]) is int and evidence["ci_run"] > 0, "compatibility_evidence_invalid")
