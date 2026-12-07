"""Verify the exact pair produced by the 0135 ARM64 build."""

from scripts.web_only_release_contract import (
    HEX,
    IMAGE,
    MAX_ARCHIVE,
    SHA,
    validate_role_archive,
)

PROFILE = "login-photo-api-web-0135-v1"
ROLES = ("api", "web")


def validate_manifest(manifest, revision, build_run):
    if (
        not SHA.fullmatch(revision)
        or type(build_run) is not int
        or build_run < 1
        or not isinstance(manifest, dict)
        or set(manifest) != {"profile", "revision", "build_run_id", "images"}
        or manifest["profile"] != PROFILE
        or manifest["revision"] != revision
        or type(manifest["build_run_id"]) is not int
        or manifest["build_run_id"] != build_run
        or not isinstance(manifest["images"], dict)
        or set(manifest["images"]) != set(ROLES)
    ):
        raise ValueError("login_photo_manifest_invalid")
    for role in ROLES:
        item = manifest["images"][role]
        if (
            not isinstance(item, dict)
            or set(item) != {"tag", "image_id", "archive_sha256", "archive_size"}
            or item["tag"] != f"pyp-login-photo-stage-{role}:{revision}"
            or not isinstance(item["image_id"], str)
            or not IMAGE.fullmatch(item["image_id"])
            or not isinstance(item["archive_sha256"], str)
            or not HEX.fullmatch(item["archive_sha256"])
            or type(item["archive_size"]) is not int
            or not 0 < item["archive_size"] < MAX_ARCHIVE
        ):
            raise ValueError("login_photo_image_manifest_invalid")
    if len({item["image_id"] for item in manifest["images"].values()}) != len(ROLES):
        raise ValueError("login_photo_image_reused")
    return manifest


def verify_artifacts(directory, manifest, revision, build_run):
    manifest = validate_manifest(manifest, revision, build_run)
    for role in ROLES:
        path = directory / f"{role}.tar.gz"
        if path.is_symlink() or not path.is_file():
            raise ValueError("login_photo_artifact_invalid")
        validate_role_archive(path, {**manifest["images"][role], "product_sha": revision}, role)
    return manifest
