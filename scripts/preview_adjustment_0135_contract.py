"""Validar o candidato dedicado do ajuste de prévias no schema 0135."""

import gzip
import hashlib
import json
import os
import stat
import tarfile
import zlib

from scripts.web_only_release_contract import (
    HEX,
    IMAGE,
    MAX_ARCHIVE,
    SHA,
    validate_role_archive,
)

PROFILE = "preview-adjustment-0135-v1"
PRODUCT_SHA = "0a1eb1d2c6337405e6f332b2c5a0d0bed9843910"
ROLE = "preview-adjustment-worker"
TAG = f"pyp-preview-adjustment-stage:{PRODUCT_SHA}"
ARCHIVE_NAME = f"{ROLE}.tar.gz"
MANIFEST_FIELDS = {
    "profile", "product_sha", "support_sha", "build_run_id", "tag", "image_id",
    "archive_sha256", "archive_size",
}


def validate_manifest(manifest):
    if (
        not isinstance(manifest, dict)
        or set(manifest) != MANIFEST_FIELDS
        or manifest["profile"] != PROFILE
        or manifest["product_sha"] != PRODUCT_SHA
        or manifest["tag"] != TAG
        or not isinstance(manifest["support_sha"], str)
        or not SHA.fullmatch(manifest["support_sha"])
        or not isinstance(manifest["image_id"], str)
        or not IMAGE.fullmatch(manifest["image_id"])
        or not isinstance(manifest["archive_sha256"], str)
        or not HEX.fullmatch(manifest["archive_sha256"])
        or type(manifest["build_run_id"]) is not int
        or manifest["build_run_id"] <= 0
        or type(manifest["archive_size"]) is not int
        or not 0 < manifest["archive_size"] <= MAX_ARCHIVE
    ):
        raise ValueError("preview_adjustment_manifest_invalid")
    return manifest


def _validate_rootfs(path):
    with tarfile.open(path, "r:gz") as archive:
        entries = json.load(archive.extractfile("manifest.json"))
        (entry,) = entries
        config = json.load(archive.extractfile(entry["Config"]))
        layers = entry["Layers"]
        rootfs = config.get("rootfs")
        diff_ids = rootfs.get("diff_ids") if isinstance(rootfs, dict) else None
        if (
            not isinstance(rootfs, dict)
            or rootfs.get("type") != "layers"
            or not isinstance(layers, list)
            or not layers
            or not isinstance(diff_ids, list)
            or len(diff_ids) != len(layers)
            or not all(isinstance(diff_id, str) and IMAGE.fullmatch(diff_id) for diff_id in diff_ids)
        ):
            raise ValueError("preview_adjustment_rootfs_invalid")

        # Ler por posição mantém uma única passagem de descompressão dos layers.
        members = [(archive.getmember(name), wanted) for name, wanted in zip(layers, diff_ids)]
        expanded = 0
        for member, wanted in sorted(members, key=lambda pair: pair[0].offset_data):
            with archive.extractfile(member) as raw:
                stream = gzip.GzipFile(fileobj=raw) if raw.peek(2)[:2] == b"\x1f\x8b" else raw
                with stream:
                    checksum = hashlib.sha256()
                    for chunk in iter(lambda stream=stream: stream.read(1024 * 1024), b""):
                        expanded += len(chunk)
                        if expanded > 4 * MAX_ARCHIVE:
                            raise ValueError("preview_adjustment_rootfs_size_invalid")
                        checksum.update(chunk)
            if "sha256:" + checksum.hexdigest() != wanted:
                raise ValueError("preview_adjustment_layer_digest_mismatch")


def validate_artifact(path, manifest):
    manifest = validate_manifest(manifest)
    try:
        metadata = os.lstat(path)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
            raise ValueError("preview_adjustment_archive_invalid")
        validate_role_archive(path, manifest, ROLE)
        _validate_rootfs(path)
    except (AttributeError, KeyError, OSError, TypeError, EOFError, tarfile.TarError, zlib.error):
        raise ValueError("preview_adjustment_archive_invalid") from None
    return manifest
