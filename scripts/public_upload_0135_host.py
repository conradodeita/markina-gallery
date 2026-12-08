"""Host entrypoint for the reviewed upload release, without database writes."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from scripts.login_photo_release_contract import validate_manifest
from scripts.login_photo_release_host import receive
from scripts.login_photo_release_inventory import (
    TARGET_SCHEMA,
    schema_revision,
    select_runtime,
)
from scripts.owner_wallet_release_docker import WalletDockerHost
from scripts.owner_wallet_release_stage import docker, image
from scripts.prepare_public_upload_index_overlay import IMAGE, prepare
from scripts.production_app_compose_bridge import adoption_runtime_binding
from scripts.public_upload_0135_approval import PublicUploadApproval
from scripts.public_upload_0135_execute import collect, publish
from scripts.public_upload_0135_recovery import recover, recovery_inventory
from scripts.public_upload_index_docker import INDEX_ID, RUNTIME_DIGEST
from scripts.public_upload_index_stage import require
from scripts.public_upload_index_stage import stage as stage_index
from scripts.web_only_release_contract import HEX, digest, validate_role_image
from scripts.web_only_release_host import containers, peers

STATE = Path("/var/lib/markina-gallery/deploy-state/public-upload-0135")
RESERVE = 2 * 1024 ** 3


def stage(stream, manifest, authorization, host):
    with host.lock(), tempfile.TemporaryDirectory(prefix="pyp-public-upload-0135-") as private:
        directory = Path(private)
        docker_root = Path(docker("info", "--format", "{{.DockerRootDir}}").decode().strip())
        need = sum(entry["archive_size"] for entry in manifest["images"].values())
        require(docker_root.is_absolute(), "docker_root_invalid")
        same_disk = directory.stat().st_dev == docker_root.stat().st_dev
        require(shutil.disk_usage(directory).free >= need + RESERVE
                and shutil.disk_usage(docker_root).free >= (5 if same_disk else 4) * need + RESERVE,
                "insufficient_stage_space")
        receive(stream, directory, manifest)
        items = containers()
        selected = select_runtime(items)
        require(schema_revision(selected["db"]) == TARGET_SCHEMA, "schema_changed")
        original = items[INDEX_ID]
        require(original["Image"] == IMAGE and
                adoption_runtime_binding({"face-index-worker": original})["face-index-worker"]["configuration"]
                == RUNTIME_DIGEST, "index_original_changed")
        before = peers(items, set())

        # Check every app tag slot before importing any archive.
        for entry in manifest["images"].values():
            known = docker("image", "ls", "--no-trunc", "--quiet", entry["tag"]).decode().split()
            require(not known or set(known) == {entry["image_id"]}, "app_candidate_tag_conflict")

        overlay_dir = directory / "overlay"
        overlay = prepare(overlay_dir)
        index = stage_index(overlay_dir, overlay, manifest["revision"], host._assert_locked,
                            authorization.check)
        for role, entry in manifest["images"].items():
            authorization.check()
            host._assert_locked()
            docker("image", "load", "--input", str(directory / f"{role}.tar.gz"), timeout=240)
            validate_role_image(image(entry["tag"]), {**entry, "product_sha": manifest["revision"]}, role)
        require(peers(containers(), set()) == before, "stage_peers_changed")
    return {"status": "staged_verified", "artifact_fingerprint": digest(manifest), "index_image": index}


def validate_request(stream, support):
    row = stream.readline(65537)
    require(len(row) <= 65536 and row.endswith(b"\n"), "request_size_invalid")
    request = json.loads(row)
    require(set(request) == {"support_sha", "run_id", "token", "operation", "manifest", "release", "approval"}
            and request["support_sha"] == support and type(request["run_id"]) is int and request["run_id"] > 0,
            "request_invalid")
    manifest = request["manifest"]
    validate_manifest(manifest, manifest["revision"], manifest["build_run_id"])
    operation, release, approval = (request[p] for p in ("operation", "release", "approval"))
    if operation == "stage":
        require(release == "none" and approval == digest(manifest), "artifact_approval_changed")
        return request
    require(not stream.read(1), "unexpected_payload")
    if operation == "inventory":
        require(release == approval == "none", "inventory_inputs_invalid")
    elif operation == "publish":
        require(HEX.fullmatch(release) and approval == release, "publish_inputs_invalid")
    elif operation == "recovery-inventory":
        require(HEX.fullmatch(release) and approval == "none", "recovery_inventory_inputs_invalid")
    else:
        require(operation == "recover" and HEX.fullmatch(release) and HEX.fullmatch(approval)
                and release != approval, "recovery_inputs_invalid")
    return request


def main(expected_support_sha):
    phase = "request"
    try:
        os.umask(0o077)
        stream = sys.stdin.buffer
        request = validate_request(stream, expected_support_sha)
        phase = "authorization"
        approval = PublicUploadApproval(request)
        approval.validate()
        host = WalletDockerHost(approval, STATE)
        manifest, operation, release = (request[p] for p in ("manifest", "operation", "release"))
        phase = operation
        if operation == "stage":
            receipt = stage(stream, manifest, approval, host)
        elif operation == "inventory":
            with host.lock():
                plan, _, _ = collect(manifest)
            receipt = {"status": "inventory_verified", "inventory": plan, "fingerprint": digest(plan)}
        elif operation == "publish":
            receipt = publish(manifest, release, approval, host, STATE)
        elif operation == "recovery-inventory":
            with host.lock():
                plan, _ = recovery_inventory(manifest, release, STATE)
            receipt = {"status": "recovery_inventory_verified", "recovery": plan, "fingerprint": digest(plan)}
        else:
            receipt = recover(manifest, release, request["approval"], approval, host, STATE)
        print(json.dumps(receipt, sort_keys=True))
    except Exception:  # noqa: BLE001 - production output must never disclose private models or secrets
        print(json.dumps({"status": "refused", "error": "public_upload_host_failed", "phase": phase}, sort_keys=True))
        return 1
    return 0
