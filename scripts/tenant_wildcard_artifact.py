"""Prepare the fixed source-only ARM64 overlay for tenant wildcard ingress."""

import hashlib
import tempfile
from pathlib import Path

from scripts.credit_catalog_0137_artifacts import image_presence, probe, prove_layers
from scripts.tenant_signup_0138_contract import digest, require

BASE = "d8c1b6289b35d4335dda94ea6fff4d320ded039e"
PRODUCT = "d940445cca11045e2fc16136ce5f6bd6c57a7f86"
LIVE_API = "markina-gallery-api-1"
BASE_IMAGE = "sha256:1e5645aef4ef85f6054d44fa9e01c085e8828d4682b7a297d17c61453cef1a63"
TAG = "pyp-tenant-wildcard-origin-api:" + PRODUCT
BASE_TAG = "pyp-tenant-wildcard-origin-base:" + BASE_IMAGE.removeprefix("sha256:")
FILES = frozenset(
    ("app/auth.py", "app/main.py", "app/photographer_subdomain.py", "app/tenant_hosts.py")
)


def sha256(content):
    return hashlib.sha256(content).hexdigest()


def reviewed_sources(read):
    changed = read("diff", "--name-only", BASE, PRODUCT, "--",
                   "backend/app", "backend/migrations", "backend/requirements.txt",
                   "backend/requirements-push.txt", "frontend", "docker").decode().splitlines()
    require(set(changed) == {"backend/" + name for name in FILES}, "runtime_scope_changed")
    return {name: (read("show", f"{BASE}:backend/{name}"),
                   read("show", f"{PRODUCT}:backend/{name}"))
            for name in sorted(FILES)}


def prove_base(before, sources):
    require(set(sources) == FILES, "overlay_scope_changed")
    require(all(before["modules"].get(name) == sha256(old) for name, (old, _) in sources.items()),
            "base_source_changed")


def prove_sources(before, after, sources):
    prove_base(before, sources)
    expected = before["modules"] | {name: sha256(new) for name, (_, new) in sources.items()}
    require(after["modules"] == expected
            and all(before[field] == after[field] for field in ("metadata", "packages", "models")),
            "unreviewed_runtime_change")
    return {name: sha256(new) for name, (_, new) in sources.items()}


def prepare(run, inspect_image, read):
    """Keep the candidate on the Oracle. Never start a production service."""
    import json

    rows = json.loads(run("inspect", LIVE_API))
    require(len(rows) == 1 and rows[0]["Name"] == "/" + LIVE_API
            and rows[0]["Image"] == BASE_IMAGE
            and rows[0]["State"].get("Health", {}).get("Status") == "healthy",
            "running_api_changed")
    before = probe(run, BASE_IMAGE, "api")
    sources = reviewed_sources(read)
    prove_base(before, sources)
    existing = image_presence(run, TAG)
    if not existing["present"]:
        base_slot = image_presence(run, BASE_TAG)
        require(not base_slot["present"] or base_slot["image"] == BASE_IMAGE, "base_tag_occupied")
        if not base_slot["present"]:
            run("image", "tag", BASE_IMAGE, BASE_TAG)
        with tempfile.TemporaryDirectory(prefix="pyp-ingress-source-") as scratch:
            root = Path(scratch)
            for name, (_, content) in sources.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
                path.chmod(before["metadata"][name][0])
            (root / "Dockerfile").write_text(
                "FROM " + BASE_TAG + "\nCOPY app/ /app/app/\n", encoding="ascii")
            run("build", "--network=none", "--pull=false", "--tag", TAG, str(root), timeout=180)
    candidate = inspect_image(TAG)
    base = inspect_image(BASE_IMAGE)
    require(base["Id"] == BASE_IMAGE and candidate["Id"] != BASE_IMAGE, "candidate_identity_changed")
    prove_layers(base, candidate)
    require(len(candidate["RootFS"]["Layers"]) == len(base["RootFS"]["Layers"]) + 1,
            "unexpected_overlay_layers")
    after = probe(run, candidate["Id"], "api")
    hashes = prove_sources(before, after, sources)
    receipt = {"product": PRODUCT, "base": BASE_IMAGE, "image": candidate["Id"], "files": hashes}
    return {"status": "candidate_prepared", "receipt": receipt, "fingerprint": digest(receipt)}
