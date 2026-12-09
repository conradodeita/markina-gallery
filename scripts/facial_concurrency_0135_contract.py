"""Pinned source patch for the current 0135 facial runtimes; no service effects."""

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

BASE = "c72f40ec6be08e1281d349defc08edcaff35a07c"
PRODUCT = "6c38d9180dd61b6252b735d2108eabac1f75132c"
MODULES = tuple("app/facial/" + name + ".py" for name in (
    "face_worker", "jobs", "retention", "rollout", "search_worker",
))
ORIGINALS = {
    "api": ("9211a23d3369583a14516add722b3a9cd1ff4f52ecf524a5304c2727b69198fb",
            "sha256:427745816ee8ccd54312dfb2bad6693624a111a937c4e2830d882dd6864ef423"),
    "face-search-worker": ("bda8017ec6d2014e3eeb98766f6fddb3fb3906b46f1c5a50b30ebc6ef2222173",
                           "sha256:f81cf4a7606d12a3e23318cb9998999ddc3e14557d3c0a6fbfc66fcb6c1d6692"),
    "face-maintenance-worker": ("b04c57313a63c89042560d464a5070038a8eb716bf288da9b83c1c144d008e84",
                                "sha256:ed8e1b063411bcdfd3634332860a72e9a229d43b52be1ec68a0d407bb50af46a"),
    "face-index-worker": ("b2451302c598f34d64a4c7d3079bdb274ec94b90374e11babe7683c3846733db",
                          "sha256:fdb6e5830f9eceb711d86b9fd749f8cfdfeddc6660f8378f55bf38b9292bbc0b"),
}
WORKER_HASHES = dict(zip(MODULES, (
    "9dccd26e72fc8fb3686032d7f380b37e680de9e580d8d718074fb89649ae0c88",
    "91a4fa8d7273fa085bdb01a4fdc5bdafde185caf23cdaeac2d110ffad1bc7bb6",
    "d7efc696709c23ae9142b67e91a71cb4e08c8b002f3dd44a06401f34c69d3c59",
    "fe656ef28b76045b8179cb12230ceaa1629b8edec81579fdaff58d9f801cc451",
    "97d9679b564666beb1b5c2d1244fad2a4a4c45bf7fd4d1eeebe6e7c1f8d65fdc",
), strict=True))
API_HASHES = dict(zip(MODULES, (
    "4d447114b3e9a1933e6fac1f75b3b4ec13382f9658130515c16ae9c07fb38edb",
    "d43aa6566a3d1c7f5157f675477de360aff0d749148ac68f2cd482413f8a91c8",
    "878463eb7be06921959d7da87268e224e5640ea56df089992f4cb7ed8520e650",
    "bf44804780a81430c880fb26463f863087fa8a6ca455d476e1278b40fd6a3f3c",
    "41f3c1e5ca8cba40f4298418dfb2c30b78a20803f6a2fcd2bcb9f55a3688d291",
), strict=True))


class Refusal(ValueError):
    """Only fixed codes from this operation may be emitted in its receipt."""


def require(condition, reason):
    if not condition:
        raise Refusal("facial_concurrency_0135_" + reason)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def git(*args, cwd=None, data=None):
    return subprocess.run(["git", "-c", "safe.directory=/opt/markina-gallery", *args], cwd=cwd, input=data, capture_output=True,
                          check=True, timeout=30).stdout


def reviewed_patch():
    paths = ["backend/" + path for path in MODULES]
    changed = git("diff", "--name-only", BASE, PRODUCT, "--", "backend/app").decode().splitlines()
    require(set(changed) == set(paths), "patch_scope_changed")
    return git("diff", "--binary", BASE, PRODUCT, "--", *paths)


def patched_sources(role, sources, patch=None):
    require(role in ORIGINALS and set(sources) == set(MODULES), "source_scope_invalid")
    expected = API_HASHES if role == "api" else WORKER_HASHES
    require(all(hashlib.sha256(sources[path]).hexdigest() == expected[path] for path in MODULES),
            "original_source_changed")
    patch = reviewed_patch() if patch is None else patch
    with tempfile.TemporaryDirectory(prefix="pyp-facial-patch-") as private:
        root = Path(private)
        for path in MODULES:
            target = root / "backend" / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(sources[path].replace(b"\r\n", b"\n"))
        git("apply", "--check", "-", cwd=root, data=patch)
        git("apply", "-", cwd=root, data=patch)
        result = {}
        for path in MODULES:
            body = (root / "backend" / path).read_bytes()
            ast.parse(body, filename=path)
            result[path] = body.replace(b"\n", b"\r\n") if b"\r\n" in sources[path] else body
        return result


def prove_image(base, candidate, sources):
    require(base["Os"] == candidate["Os"] == "linux"
            and base["Architecture"] == candidate["Architecture"] == "arm64", "architecture_changed")
    layers, updated = base["RootFS"]["Layers"], candidate["RootFS"]["Layers"]
    require(updated[:-1] == layers and len(updated) == len(layers) + 1, "image_layers_changed")
    require(base["Config"] == candidate["Config"], "image_configuration_changed")
    require(set(sources) == set(MODULES), "overlay_modules_changed")
