"""Bounded source and Docker-save artifact contract for web-only releases."""

from __future__ import annotations

import hashlib
import json
import re
import tarfile

PROFILE = "web-only-0134-v1"
SHA = re.compile(r"[0-9a-f]{40}")
HEX = re.compile(r"[0-9a-f]{64}")
IMAGE = re.compile(r"sha256:[0-9a-f]{64}")
MAX_ARCHIVE = 1024 * 1024 * 1024
REVISION = "org.opencontainers.image.revision"
TARGET = "com.markina-gallery.build-target"


def require(condition, code):
    if not condition:
        raise ValueError("web_only_" + code)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def tag(sha):
    require(isinstance(sha, str) and SHA.fullmatch(sha), "sha_invalid")
    return "pyp-web-stage:" + sha


def validate_paths(paths):
    """Dependencies/runtime changes require a different reviewed release profile."""
    forbidden = {"frontend/Dockerfile", "frontend/.dockerignore", "frontend/package.json",
                 "frontend/package-lock.json", "frontend/next.config.js", "frontend/next.config.ts",
                 "frontend/next.config.mjs"}
    require(bool(paths) and all(
        p.startswith(("frontend/app/", "frontend/components/", "frontend/lib/", "frontend/styles/",
                      "frontend/public/", "docs/", "openspec/")) and p not in forbidden
        and not any(part in {"", ".", ".."} for part in p.split("/")) for p in paths
    ), "source_scope_invalid")


def validate_manifest(value):
    require(isinstance(value, dict) and set(value) == {
        "profile", "product_sha", "support_sha", "build_run_id", "image_id", "tag",
        "archive_sha256", "archive_size",
    }, "manifest_fields_invalid")
    require(value["profile"] == PROFILE and SHA.fullmatch(value["product_sha"])
            and SHA.fullmatch(value["support_sha"]) and IMAGE.fullmatch(value["image_id"])
            and HEX.fullmatch(value["archive_sha256"])
            and type(value["build_run_id"]) is int and value["build_run_id"] > 0
            and type(value["archive_size"]) is int and 0 < value["archive_size"] <= MAX_ARCHIVE
            and value["tag"] == tag(value["product_sha"]), "manifest_invalid")
    return value


def validate_image(value, manifest):
    validate_role_image(value, manifest, "web")


def validate_role_image(value, manifest, role):
    require(value["Id"] == manifest["image_id"] and value["Os"] == "linux"
            and value["Architecture"] == "arm64"
            and value["Config"]["Labels"].get(REVISION) == manifest["product_sha"]
            and value["Config"]["Labels"].get(TARGET) == role, "image_invalid")


def validate_archive(path, manifest):
    """Read metadata, never extract untrusted paths; bind config and all bytes."""
    validate_manifest(manifest)
    validate_role_archive(path, manifest, "web")


def validate_role_archive(path, manifest, role):
    checksum = hashlib.sha256()
    size = 0
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(chunk)
            require(size <= manifest["archive_size"], "archive_size_invalid")
            checksum.update(chunk)
    require(size == manifest["archive_size"] and checksum.hexdigest() == manifest["archive_sha256"],
            "archive_hash_invalid")
    with tarfile.open(path, "r:gz") as archive:
        members = archive.getmembers()
        require(len(members) <= 10000 and sum(m.size for m in members) <= 4 * MAX_ARCHIVE,
                "archive_expansion_invalid")
        names = {m.name: m for m in members}
        require(len(names) == len(members) and all(
            (m.isfile() or m.isdir()) and not m.name.startswith("/")
            and ".." not in m.name.split("/") for m in members), "archive_member_invalid")

        def read(name):
            require(name in names and names[name].isfile() and names[name].size <= 4 * 1024 * 1024,
                    "archive_metadata_invalid")
            with archive.extractfile(names[name]) as source:
                return source.read()

        entries = json.loads(read("manifest.json"))
        require(len(entries) == 1 and entries[0]["RepoTags"] == [manifest["tag"]], "archive_tags_invalid")
        entry = entries[0]
        config = read(entry["Config"])
        require("sha256:" + hashlib.sha256(config).hexdigest() == manifest["image_id"],
                "archive_image_invalid")
        decoded = json.loads(config)
        validate_role_image({"Id": manifest["image_id"], "Os": decoded["os"],
                             "Architecture": decoded["architecture"], "Config": decoded["config"]}, manifest, role)
        require(all(name in names and names[name].isfile() for name in entry["Layers"]),
                "archive_layers_invalid")
