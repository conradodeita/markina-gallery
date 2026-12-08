"""Prepare a source-only ARM64 index candidate under the caller's production lock."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROLE = "face-index-worker"
TARGET_LABEL = "com.markina-gallery.build-target"
REVISION_LABEL = "org.opencontainers.image.revision"
SHA = re.compile(r"[0-9a-f]{40}")
IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")
ALLOWED_MODULES = frozenset({"app/media.py", "app/facial/lifecycle.py", "app/facial/provider.py"})
SMOKE = r"""
from io import BytesIO
from struct import unpack_from, pack_into
from PIL import Image
from app.media import is_photo_source_jpeg

photo = Image.new("RGB", (128, 96))
thumb = Image.new("RGB", (32, 24))
regular = BytesIO()
photo.save(regular, "JPEG")
with Image.open(BytesIO(regular.getvalue())) as ordinary:
    assert is_photo_source_jpeg(ordinary)

container = BytesIO()
photo.save(container, "MPO", save_all=True, append_images=[thumb])
body = bytearray(container.getvalue())
base = body.index(b"MPF\0") + 4
ifd = base + unpack_from("<I", body, base + 4)[0]
count = unpack_from("<H", body, ifd)[0]
entries = (unpack_from("<HHII", body, ifd + 2 + 12 * i) for i in range(count))
offset = next(value for tag, _, _, value in entries if tag == 0xB002)
with Image.open(BytesIO(body)) as multicamera:
    assert not is_photo_source_jpeg(multicamera)
pack_into("<I", body, base + offset + 16, 0x010002)
with Image.open(BytesIO(body)) as camera:
    camera.load()
    assert camera.format == "MPO" and camera.size == (128, 96)
    assert is_photo_source_jpeg(camera)
"""


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError("public_upload_index_" + reason)


def candidate_tag(revision: str) -> str:
    require(bool(SHA.fullmatch(revision)), "revision_invalid")
    return "pyp-public-upload-stage-index:" + revision


def verify_candidate(base: dict, staged: dict, revision: str) -> None:
    for metadata in (base, staged):
        require(metadata.get("Os") == "linux" and metadata.get("Architecture") == "arm64",
                "architecture_invalid")
        require(bool(IMAGE_ID.fullmatch(metadata.get("Id", ""))), "image_id_invalid")
    layers = base["RootFS"]["Layers"]
    require(bool(layers) and staged["RootFS"]["Layers"][:-1] == layers, "base_layers_changed")
    before = base["Config"]
    after = staged["Config"]
    expected = {
        **before.get("Labels", {}),
        TARGET_LABEL: ROLE,
        REVISION_LABEL: revision,
    }
    require(after.get("Labels") == expected, "labels_changed")
    for field in ("Env", "Entrypoint", "Cmd", "User", "WorkingDir", "Healthcheck", "Volumes"):
        require(after.get(field) == before.get(field), "image_settings_changed")


def source_digests(ref: str, docker) -> dict[str, str]:
    code = (
        "import hashlib,json; from pathlib import Path; "
        f"keys={sorted(ALLOWED_MODULES)!r}; "
        "print(json.dumps({p:hashlib.sha256((Path('/app')/p).read_bytes()).hexdigest() for p in keys}))"
    )
    raw = docker("run", "--rm", "--network", "none", "--read-only", "--entrypoint",
                 "python", ref, "-B", "-c", code, timeout=30)
    return json.loads(raw)


def stage(directory: Path, manifest: dict, revision: str, assert_locked, authorize) -> str:
    """Make the candidate, without installing or starting any production role."""
    from hashlib import sha256

    from scripts.owner_wallet_release_stage import docker, image

    tag = candidate_tag(revision)
    base_id = manifest["base_image"]
    before = manifest["source_sha256"]
    after = manifest["overlay_sha256"]
    require(set(before) == set(after) == ALLOWED_MODULES and bool(IMAGE_ID.fullmatch(base_id)),
            "sources_invalid")
    for path, digest in after.items():
        source = directory / path
        require(source.is_file() and not source.is_symlink() and
                sha256(source.read_bytes()).hexdigest() == digest, "overlay_bytes_changed")

    assert_locked()
    authorize()
    base = image(base_id)
    require(base["Id"] == base_id and not base["Config"].get("Volumes"), "base_image_invalid")
    require(source_digests(base_id, docker) == before, "active_base_sources_changed")
    existing = image(tag, missing=True)
    if existing is None:
        builder = docker(
            "create", "--network", "none", base_id,
        ).decode().strip()
        require(bool(re.fullmatch(r"[0-9a-f]{64}", builder)), "builder_creation_unknown")
        try:
            for path in sorted(ALLOWED_MODULES):
                assert_locked()
                docker("cp", str(directory / path), f"{builder}:/app/{path}")
            authorize()
            docker("commit", "--change", f"LABEL {TARGET_LABEL}={ROLE}", "--change",
                   f"LABEL {REVISION_LABEL}={revision}", builder, tag, timeout=120)
        finally:
            assert_locked()
            docker("rm", builder)
        existing = image(tag)
    verify_candidate(base, existing, revision)
    require(source_digests(existing["Id"], docker) == after, "candidate_sources_changed")
    docker("run", "--rm", "--network", "none", "--read-only", "--entrypoint", "python",
           existing["Id"], "-B", "-c", SMOKE, timeout=45)
    docker("run", "--rm", "--network", "none", "--read-only", "--entrypoint", "python",
           existing["Id"], "-B", "-m", "app.facial.model_assets", "verify",
           "--manifest", "/app/facial-assets/model-manifest.json",
           "--model-root", "/opt/markina-face-models", timeout=90)
    return existing["Id"]
