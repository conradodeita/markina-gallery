"""Immutable product, baseline and proof contract for the credit editor release."""

import json
import subprocess

from scripts.credit_catalog_0137_contract import (
    FINAL,
    HEX,
    IMAGE,
    ROLES,
    SHA,
    digest,
    git,
)

PRODUCT = "477e0c3b6acb444b2808e12d845fb95f1e777717"
BASE = "1d7fa4710de1e44070e809e8e5df1065f01545c8"
BASE_IMAGES = {
    "api": "sha256:ffac67c09469ce6237a0f4c3940c6fcd5711d83ad9aad9dd1fa007ee6ae750b8",
    "web": "sha256:b10f2d488fc3f38d1c24a1317975053820fadd91bada6756e151e6dc5c744612",
}
PROFILE = "credit-editor-0137-v1"
MAIN = "app/main.py"
PRODUCT_PATHS = {
    "backend/app/main.py",
    "frontend/app/admin/credits/credit-package-presentation.tsx",
    "frontend/app/admin/credits/credits.module.css",
    "frontend/app/admin/credits/page.test.tsx",
    "frontend/app/admin/credits/page.tsx",
}
PROOF_PATH = "openspec/changes/release-credit-editor-on-0137/compatibility.json"
PROOF_CHECKS = {
    "owner_create_edit_and_authorization",
    "tenant_catalog_and_purchase_snapshot",
    "api_first_with_previous_web",
    "recover_before_web_exposure",
    "recover_web_with_new_icons",
}


class Refusal(ValueError):
    """Only closed error codes are emitted by the release entry point."""


def require(condition, code):
    if not condition:
        raise Refusal("credit_editor_0137_" + code)


def verify_source(support):
    require(isinstance(support, str) and SHA.fullmatch(support), "support_invalid")
    git("merge-base", "--is-ancestor", PRODUCT, support)
    paths = set(git("diff", "--name-only", BASE, PRODUCT, "--", "backend", "frontend", "docker").decode().splitlines())
    require(paths - {"backend/tests/test_photographer_credits.py", "backend/tests/test_credit_catalog_0137_publication.py"}
            == PRODUCT_PATHS, "product_scope_changed")
    later = git("diff", "--name-only", PRODUCT, support, "--", "backend", "frontend", "docker").decode().splitlines()
    require(all(path.startswith("backend/tests/") for path in later), "support_changed_product")


def builder_binding(support):
    paths = (
        "scripts/credit_editor_0137_artifacts.py", "scripts/credit_editor_0137_contract.py",
        "scripts/credit_catalog_0137_artifacts.py", "scripts/credit_catalog_0137_contract.py",
    )
    return digest([git("rev-parse", support + ":" + path).decode().strip() for path in paths])


def validate_manifest(value):
    require(isinstance(value, dict) and set(value) == {"profile", "product", "builder", "images"}
            and value["profile"] == PROFILE and value["product"] == PRODUCT
            and isinstance(value["builder"], str) and HEX.fullmatch(value["builder"])
            and isinstance(value["images"], dict) and set(value["images"]) == set(ROLES), "manifest_invalid")
    for role, item in value["images"].items():
        require(isinstance(item, dict) and set(item) == {"base", "image", "proof"}
                and item["base"] == BASE_IMAGES[role]
                and isinstance(item["image"], str) and IMAGE.fullmatch(item["image"])
                and item["image"] not in BASE_IMAGES.values()
                and isinstance(item["proof"], str) and HEX.fullmatch(item["proof"]), "image_manifest_invalid")
    require(len({item["image"] for item in value["images"].values()}) == len(ROLES), "image_role_reused")
    return value


def validate_evidence(evidence, manifest):
    require(isinstance(evidence, dict)
            and set(evidence) == {"product", "manifest", "schema", "architecture", "checks", "receipt_sha256"}
            and evidence["product"] == PRODUCT and evidence["manifest"] == digest(manifest)
            and evidence["schema"] == FINAL and evidence["architecture"] == "arm64"
            and isinstance(evidence["receipt_sha256"], str) and HEX.fullmatch(evidence["receipt_sha256"])
            and evidence["checks"] == dict.fromkeys(PROOF_CHECKS, True)
            and all(value is True for value in evidence["checks"].values()), "compatibility_evidence_invalid")


def verify_evidence(support, manifest):
    try:
        evidence = json.loads(git("show", support + ":" + PROOF_PATH))
    except (ValueError, subprocess.CalledProcessError) as error:
        raise Refusal("credit_editor_0137_compatibility_evidence_missing") from error
    validate_evidence(evidence, manifest)
    return digest(evidence)
