"""Approved stage, inventory, publication and recovery for one preview worker."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from scripts.login_photo_release_inventory import (
    TARGET_SCHEMA,
    require,
    schema_revision,
    select_runtime,
)
from scripts.owner_wallet_release_docker import WalletDockerHost
from scripts.owner_wallet_release_stage import docker, image
from scripts.preview_adjustment_0135_approval import PreviewAdjustmentApproval
from scripts.preview_adjustment_0135_contract import (
    ROLE,
    validate_artifact,
    validate_manifest,
)
from scripts.preview_adjustment_0135_runtime import (
    collect,
    publish,
    recover,
    recovery_inventory,
)
from scripts.web_only_release_contract import HEX, digest, validate_role_image
from scripts.web_only_release_host import containers, peers

STATE = Path("/var/lib/markina-gallery/deploy-state/preview-adjustment-0135")
RESERVE = 2 * 1024 ** 3
OPERATIONS = {"stage", "inventory", "publish", "recovery-inventory", "recover"}


def validate_request(request, support_sha):
    require(isinstance(request, dict) and
            set(request) == {"support_sha", "run_id", "token", "operation", "manifest", "release", "approval"}
            and request["support_sha"] == support_sha and type(request["run_id"]) is int and request["run_id"] > 0
            and request["operation"] in OPERATIONS, "preview_request_invalid")
    manifest = validate_manifest(request["manifest"])
    operation, release, approval = (request[field] for field in ("operation", "release", "approval"))
    require(isinstance(release, str) and isinstance(approval, str), "preview_fingerprint_invalid")
    if operation == "stage":
        require(release == "none" and digest(manifest) == approval, "preview_artifact_approval_invalid")
    elif operation == "inventory":
        require(release == approval == "none", "preview_inventory_request_invalid")
    elif operation == "publish":
        require(HEX.fullmatch(release) and release == approval, "preview_publication_request_invalid")
    elif operation == "recovery-inventory":
        require(HEX.fullmatch(release) and approval == "none", "preview_recovery_inventory_request_invalid")
    else:
        require(HEX.fullmatch(release) and HEX.fullmatch(approval) and release != approval,
                "preview_recovery_request_invalid")
    return manifest, operation, release, approval


def receive(stream, archive, manifest):
    remaining = manifest["archive_size"]
    with archive.open("xb") as output:
        while remaining:
            data = stream.read(min(remaining, 1024 * 1024))
            require(bool(data), "preview_artifact_truncated")
            output.write(data)
            remaining -= len(data)
    require(not stream.read(1), "preview_artifact_trailing_data")
    validate_artifact(archive, manifest)


def stage(stream, manifest, authorization, host):
    with host.lock(), tempfile.TemporaryDirectory(prefix="pyp-preview-adjustment-0135-") as private:
        host._assert_locked()
        directory = Path(private)
        docker_root = Path(docker("info", "--format", "{{.DockerRootDir}}").decode().strip())
        size = manifest["archive_size"]
        require(docker_root.is_absolute(), "preview_docker_storage_invalid")
        same_disk = directory.stat().st_dev == docker_root.stat().st_dev
        require(shutil.disk_usage(directory).free >= size + RESERVE
                and shutil.disk_usage(docker_root).free >= (5 if same_disk else 4) * size + RESERVE,
                "preview_stage_disk_space_low")
        archive = directory / f"{ROLE}.tar.gz"
        receive(stream, archive, manifest)
        items = containers()
        selected = select_runtime(items)
        require(schema_revision(selected["db"]) == TARGET_SCHEMA, "preview_stage_schema_changed")
        before = peers(items, set())
        tag = manifest["tag"]
        known = docker("image", "ls", "--no-trunc", "--quiet", tag).decode().split()
        require(not known or set(known) == {manifest["image_id"]}, "preview_stage_tag_occupied")
        authorization.check()
        host._assert_locked()
        docker("image", "load", "--input", str(archive), timeout=240)
        validate_role_image(image(tag), manifest, ROLE)
        require(peers(containers(), set()) == before, "preview_stage_peers_changed")
    return {"status": "staged_verified", "artifact_fingerprint": digest(manifest)}


def main(expected_support_sha):
    try:
        os.umask(0o077)
        stream = sys.stdin.buffer
        line = stream.readline(65537)
        require(len(line) <= 65536 and line.endswith(b"\n"), "preview_request_size_invalid")
        request = json.loads(line)
        manifest, operation, release, approval = validate_request(request, expected_support_sha)
        require(operation == "stage" or not stream.read(1), "preview_unexpected_payload")
        authorization = PreviewAdjustmentApproval(request)
        authorization.validate()
        host = WalletDockerHost(authorization, STATE)
        if operation == "stage":
            receipt = stage(stream, manifest, authorization, host)
        elif operation == "inventory":
            with host.lock():
                plan, _ = collect(manifest)
            receipt = {"status": "inventory_verified", "inventory": plan, "fingerprint": digest(plan)}
        elif operation == "publish":
            receipt = publish(manifest, release, authorization, host, STATE)
        elif operation == "recovery-inventory":
            with host.lock():
                proof, _, _, _ = recovery_inventory(manifest, release, STATE)
            receipt = {"status": "recovery_inventory_verified", "recovery": proof, "fingerprint": digest(proof)}
        else:
            receipt = recover(manifest, release, approval, authorization, host, STATE)
        print(json.dumps(receipt, sort_keys=True))
    except Exception:  # noqa: BLE001 - runtime details and credentials must not escape
        print('{"status":"refused","error":"preview_adjustment_host_failed"}')
        return 1
    return 0
