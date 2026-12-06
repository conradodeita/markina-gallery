"""Derive a two-image staging archive with no tags from the active release."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import tarfile
import tempfile
from pathlib import Path

from scripts.production_app_artifact import _hash_stream, verify_bundle

ROLES = ("api", "web")
BLOB = re.compile(r"blobs/sha256/([0-9a-f]{64})")
METADATA = {"index.json", "manifest.json", "oci-layout", "repositories"}
MAX_METADATA = 128 * 1024


def _require(condition):
    if not condition:
        raise ValueError("wallet_staging_archive_invalid")


def _unique_pairs(pairs):
    result = dict(pairs)
    _require(len(result) == len(pairs))
    return result


def _read_json(payload):
    return json.loads(payload, object_pairs_hook=_unique_pairs)


def _rewrite_metadata(data, names, image_ids, oci_configs):
    tag = next(iter(names.values())).rsplit(":", 1)[1]
    legacy = data["manifest.json"]
    index = data["index.json"]
    repositories = data["repositories"]
    _require(isinstance(legacy, list) and len(legacy) == len(ROLES)
             and index["schemaVersion"] == 2 and len(index["manifests"]) == len(ROLES)
             and set(repositories) == {f"markina-gallery-{role}" for role in ROLES}
             and data["oci-layout"] == {"imageLayoutVersion": "1.0.0"})
    for role in ROLES:
        repository = f"markina-gallery-{role}"
        original = f"{repository}:latest"
        rows = [row for row in legacy if row.get("RepoTags") == [original]]
        matches = [entry for entry in index["manifests"] if entry.get("annotations") == {
            "io.containerd.image.name": f"docker.io/library/{original}",
            "org.opencontainers.image.ref.name": "latest",
        }]
        _require(len(rows) == len(matches) == 1)
        row, descriptor = rows[0], matches[0]
        image_id = image_ids[role]
        digest = descriptor["digest"]
        _require(row["Config"] == f"blobs/{image_id.replace(':', '/')}"
                 and oci_configs.get(digest) == image_id
                 and set(repositories[repository]) == {"latest"})
        row["RepoTags"] = [names[role]]
        descriptor["annotations"] = {
            "io.containerd.image.name": f"docker.io/library/{names[role]}",
            "org.opencontainers.image.ref.name": tag,
        }
        repo = names[role].rsplit(":", 1)[0]
        repositories[repo] = {tag: repositories.pop(repository)["latest"]}
    return data


class _HashingReader:
    def __init__(self, source):
        self.source = source
        self.digest = hashlib.sha256()

    def read(self, size):
        content = self.source.read(size)
        self.digest.update(content)
        return content


def stage_archive(source, destination, manifest):
    """Copy content-addressed blobs as-is and change only archive tagging metadata."""
    target = manifest["target_sha"]
    _require(re.fullmatch(r"[0-9a-f]{40}", target) is not None)
    names = {role: f"pyp-wallet-stage-{role}:{target}" for role in ROLES}
    image_ids = {role: manifest[f"{role}_image_id"] for role in ROLES}
    metadata, oci_configs, visited = {}, {}, set()
    with tarfile.open(source, "r|gz") as original, tarfile.open(destination, "w|gz", compresslevel=1) as staged:
        for entry in original:
            name = entry.name
            _require(name not in visited and not entry.pax_headers)
            visited.add(name)
            if entry.isdir() and name in {"blobs", "blobs/sha256"}:
                staged.addfile(entry)
                continue
            _require(entry.isfile())
            with original.extractfile(entry) as raw:
                if name in METADATA:
                    _require(0 < entry.size <= MAX_METADATA)
                    metadata[name] = _read_json(raw.read())
                    continue
                blob = BLOB.fullmatch(name)
                _require(blob is not None)
                digest = "sha256:" + blob[1]
                if entry.size <= MAX_METADATA:
                    content = raw.read()
                    try:
                        item = _read_json(content)
                    except (ValueError, UnicodeDecodeError):
                        item = None
                    if isinstance(item, dict) and item.get("mediaType") == "application/vnd.oci.image.manifest.v1+json":
                        oci_configs[digest] = item["config"]["digest"]
                    reader = _HashingReader(io.BytesIO(content))
                else:
                    reader = _HashingReader(raw)
                staged.addfile(entry, reader)
                _require(reader.digest.hexdigest() == blob[1])
        _require(set(metadata) == METADATA and all(
            f"blobs/{image_id.replace(':', '/')}" in visited for image_id in image_ids.values()
        ))
        for name, record in _rewrite_metadata(metadata, names, image_ids, oci_configs).items():
            data = json.dumps(record, separators=(",", ":"), sort_keys=True).encode()
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            staged.addfile(entry, io.BytesIO(data))
    return names


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--bundle-sha256", required=True)
    parser.add_argument("--target-sha", required=True)
    parser.add_argument("--api-base-image-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.exit(1, "wallet_staging_output_exists\n")
    with tempfile.TemporaryDirectory(prefix="wallet-staging-", dir=args.output.parent) as directory:
        work = Path(directory)
        manifest, original = verify_bundle(args.bundle, args.target_sha, args.bundle_sha256,
                                           args.api_base_image_id, work)
        derived = work / "staged.tar.gz"
        tags = stage_archive(original, derived, manifest)
        with derived.open("rb") as source:
            digest, _size = _hash_stream(source)
        os.link(derived, args.output)
    print(json.dumps({"target_sha": args.target_sha, "source_bundle_sha256": args.bundle_sha256,
                      "archive_sha256": digest, "archive_size_bytes": args.output.stat().st_size,
                      "tags": tags, "images": {role: manifest[f"{role}_image_id"] for role in ROLES}}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
