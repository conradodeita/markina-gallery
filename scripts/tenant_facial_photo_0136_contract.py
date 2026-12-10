"""Exact contract for publishing tenant photo-source switches, without engine changes."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

from scripts.web_only_release_contract import digest

PRODUCT = "a5afe4a7c166844be395d167cbe0c8aa18c974d7"
BASE = "a663605ad14ad1aff0198d8f37e3e991fd4cc22f"
WEB_SOURCE = "b24e76e02c85627437686b3ce0298053af61b34e"
WEB_IMAGE = "sha256:eb2dd415e427d784d242445590bca6890cdac5242bd10d43ef99fc3d91925f74"
START = "20261207_0135"
FINAL = "20261209_0136"
MIGRATION = "backend/migrations/versions/20261209_0136_tenant_facial_photo_options.py"
MIGRATION_SHA256 = "59c5b20362bbdc043baba5c2cbd79f67e0c5cde80227d02de6a541713cb3c412"
PROFILE = "tenant-facial-photo-0136-v1"
MARKER = "io.pickyourpic.tenant-facial-photo.0136"
ROLES = ("api", "web")
SHA = re.compile(r"[a-f0-9]{40}")
HEX = re.compile(r"[a-f0-9]{64}")
IMAGE = re.compile(r"sha256:[a-f0-9]{64}")
API_MODULES = ("app/auth.py", "app/main.py", "app/tenant_facial_photo_options.py")
LOCK_MS = 250
STATEMENT_MS = 2000
ROOT = Path(__file__).resolve().parents[1]


class Refusal(ValueError):
    """Only fixed, non-private error codes cross the operational boundary."""


def require(condition, reason):
    if not condition:
        raise Refusal("tenant_facial_photo_0136_" + reason)


def prepare_stage(phase):
    require(phase in {"inventory_before_build", "inventory_approved", "api_probe", "api_build", "api_verified",
                      "web_probe", "web_compile", "web_build", "web_verified", "inventory_after_build",
                      "manifest_write", "completed"}, "diagnostic_phase_invalid")
    print(json.dumps({"prepare_stage": phase}), flush=True)


def candidate_tag(role, support):
    require(role in ROLES and isinstance(support, str) and SHA.fullmatch(support), "candidate_reference_invalid")
    return f"pyp-facial-photo-0136-{role}:{PRODUCT}-{support}"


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
    # Exact image from protected inventory 48156515168 / publication 48157032539.
    require(image == WEB_IMAGE, "web_baseline_image_changed")
    require(git("rev-parse", WEB_SOURCE + ":frontend") == git("rev-parse", BASE + ":frontend"),
            "web_baseline_source_changed")
    git("merge-base", "--is-ancestor", WEB_SOURCE, PRODUCT)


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
    for path in API_MODULES[:2]:
        require(path in before and source_hash(before[path]) == source_hash(git("show", BASE + ":backend/" + path)),
                "api_original_source_changed")
    return digest({path: source_hash(body) for path, body in sorted(after.items())})
