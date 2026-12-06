"""Tests for retagging the archive without changing image identities."""

import hashlib
import io
import json
import tarfile

import pytest

from scripts.owner_wallet_staging_artifact import stage_archive


def fixture_archive(path, *, corrupt=False, extra_tag=False):
    archive = {}
    index, legacy, repos, ids = [], [], {}, {}
    for role in ("api", "web"):
        name = f"markina-gallery-{role}"
        config = json.dumps({"os": "linux", "architecture": "arm64", "role": role}).encode()
        config_hash = hashlib.sha256(config).hexdigest()
        config_path = f"blobs/sha256/{config_hash}"
        manifest = json.dumps({"mediaType": "application/vnd.oci.image.manifest.v1+json",
                               "config": {"digest": f"sha256:{config_hash}"}}).encode()
        manifest_hash = hashlib.sha256(manifest).hexdigest()
        archive[config_path] = config if not corrupt or role == "web" else config + b" "
        archive[f"blobs/sha256/{manifest_hash}"] = manifest
        index.append({"digest": f"sha256:{manifest_hash}", "annotations": {
            "io.containerd.image.name": f"docker.io/library/{name}:latest",
            "org.opencontainers.image.ref.name": "latest",
        }})
        legacy.append({"Config": config_path, "RepoTags": [f"{name}:latest"], "Layers": []})
        repos[name] = {"latest": config_hash}
        ids[f"{role}_image_id"] = f"sha256:{config_hash}"
    if extra_tag:
        legacy[0]["RepoTags"].append("unrelated:latest")
    metadata = {"index.json": {"schemaVersion": 2, "manifests": index}, "manifest.json": legacy,
                "repositories": repos, "oci-layout": {"imageLayoutVersion": "1.0.0"}}
    with tarfile.open(path, "w:gz") as tar:
        for key, val in archive.items() | {k: json.dumps(v).encode() for k, v in metadata.items()}.items():
            info = tarfile.TarInfo(key)
            info.size = len(val)
            tar.addfile(info, io.BytesIO(val))
    return ids, archive


def test_rewrite_produces_only_exclusive_tags_and_preserves_all_blobs(tmp_path):
    source = tmp_path / "source.tar.gz"
    destination = tmp_path / "stage.tar.gz"
    ids, original = fixture_archive(source)
    sha = "a" * 40
    refs = stage_archive(source, destination, {"target_sha": sha, **ids})
    with tarfile.open(destination, "r:gz") as staged:
        assert all(staged.extractfile(k).read() == v for k, v in original.items())
        manifest = json.load(staged.extractfile("manifest.json"))
        index = json.load(staged.extractfile("index.json"))
        repos = json.load(staged.extractfile("repositories"))
    assert {row["RepoTags"][0] for row in manifest} == set(refs.values())
    assert {entry["annotations"]["io.containerd.image.name"] for entry in index["manifests"]} == {
        "docker.io/library/" + tag for tag in refs.values()
    }
    assert set(repos) == {"pyp-wallet-stage-api", "pyp-wallet-stage-web"}
    assert all(set(refs) == {sha} for refs in repos.values())


@pytest.mark.parametrize("case", ["corrupt", "extra_tag"])
def test_rewrite_refuses_invalid_or_additionally_tagged_input(tmp_path, case):
    source = tmp_path / "source.tar.gz"
    ids, _ = fixture_archive(source, **{case: True})
    with pytest.raises(ValueError, match="wallet_staging_archive_invalid"):
        stage_archive(source, tmp_path / "stage.tar.gz", {"target_sha": "a" * 40, **ids})
