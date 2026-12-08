"""Contratos locais do artefato, com um Docker-save sintético."""

import gzip
import hashlib
import io
import json
import tarfile

import pytest

from scripts.preview_adjustment_0135_contract import (
    ARCHIVE_NAME,
    PRODUCT_SHA,
    PROFILE,
    ROLE,
    TAG,
    validate_artifact,
    validate_manifest,
)
from scripts.web_only_release_contract import MAX_ARCHIVE, REVISION, TARGET


def artifact(tmp_path, *, role=ROLE, revision=PRODUCT_SHA, architecture="arm64",
             tags=(TAG,), gzip_layer=False, actual_layer=b"synthetic layer", declared_layers=None):
    diff_id = "sha256:" + hashlib.sha256(b"synthetic layer").hexdigest()
    config = json.dumps({
        "os": "linux",
        "architecture": architecture,
        "config": {"Labels": {REVISION: revision, TARGET: role}},
        "rootfs": {"type": "layers", "diff_ids": [diff_id] if declared_layers is None else declared_layers},
    }).encode()
    config_id = hashlib.sha256(config).hexdigest()
    entries = [{"Config": config_id + ".json", "RepoTags": list(tags), "Layers": ["layer.tar"]}]
    path = tmp_path / ARCHIVE_NAME
    layer = gzip.compress(actual_layer) if gzip_layer else actual_layer
    with tarfile.open(path, "w:gz") as archive:
        for name, data in {
            config_id + ".json": config,
            "manifest.json": json.dumps(entries).encode(),
            "layer.tar": layer,
        }.items():
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    manifest = {
        "profile": PROFILE,
        "product_sha": PRODUCT_SHA,
        "support_sha": "a" * 40,
        "build_run_id": 123,
        "tag": TAG,
        "image_id": "sha256:" + config_id,
        "archive_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "archive_size": path.stat().st_size,
    }
    return path, manifest


@pytest.mark.parametrize("gzip_layer", [False, True])
def test_accepts_exact_arm64_worker_with_authenticated_rootfs(tmp_path, gzip_layer):
    path, manifest = artifact(tmp_path, gzip_layer=gzip_layer)
    assert validate_manifest(manifest) is manifest
    assert validate_artifact(path, manifest) is manifest


@pytest.mark.parametrize(("key", "value"), [
    ("product_sha", "b" * 40), ("support_sha", None), ("image_id", []),
    ("build_run_id", True), ("archive_size", 0), ("archive_size", MAX_ARCHIVE + 1),
    ("tag", "pyp-preview-adjustment-stage:latest"), ("profile", "wrong"),
    ("unexpected", "extra"),
])
def test_rejects_unbound_manifest(tmp_path, key, value):
    _, manifest = artifact(tmp_path)
    with pytest.raises(ValueError, match="manifest_invalid"):
        validate_manifest(manifest | {key: value})


@pytest.mark.parametrize("options", [
    {"role": "worker"}, {"revision": "b" * 40}, {"architecture": "amd64"},
    {"tags": (TAG, "another:tag")}, {"actual_layer": b"tampered"},
    {"actual_layer": b"tampered", "gzip_layer": True}, {"declared_layers": []},
])
def test_rejects_wrong_image_metadata_or_layers_even_with_resealed_archive(tmp_path, options):
    path, manifest = artifact(tmp_path, **options)
    with pytest.raises(ValueError):
        validate_artifact(path, manifest)


def test_rejects_corrupt_archive_before_import(tmp_path):
    path, manifest = artifact(tmp_path)
    damaged = bytearray(path.read_bytes())
    damaged[-2] ^= 1
    path.write_bytes(damaged)
    with pytest.raises(ValueError, match="archive_hash_invalid"):
        validate_artifact(path, manifest)
