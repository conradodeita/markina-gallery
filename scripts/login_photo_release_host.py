"""Entry point for the protected 0135 release."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from scripts.login_photo_release_approval import LoginPhotoApproval
from scripts.login_photo_release_contract import (
    ROLES,
    validate_manifest,
    verify_artifacts,
)
from scripts.login_photo_release_execute import (
    publication_plan,
    publish,
    recover,
    recovery_inventory,
)
from scripts.login_photo_release_inventory import (
    INITIAL_SCHEMA,
    TARGET_SCHEMA,
    require,
    schema_revision,
    select_runtime,
)
from scripts.owner_wallet_release_docker import WalletDockerHost
from scripts.owner_wallet_release_stage import docker, image
from scripts.web_only_release_contract import HEX, digest, validate_role_image
from scripts.web_only_release_host import containers, peers

STATE = Path("/var/lib/markina-gallery/deploy-state/login-photo-0135")
API_WEB_STATE = STATE.with_name("api-web-0135")
RESERVE = 2 * 1024 ** 3


def receive(stream, directory, manifest):
    for role in ROLES:
        remaining = manifest["images"][role]["archive_size"]
        with (directory / f"{role}.tar.gz").open("xb") as output:
            while remaining:
                data = stream.read(min(remaining, 1024 * 1024))
                require(bool(data), "artifact_truncated")
                output.write(data)
                remaining -= len(data)
    require(not stream.read(1), "artifact_trailing_data")
    verify_artifacts(directory, manifest, manifest["revision"], manifest["build_run_id"])


def stage(stream, manifest, authorization, host, *, schema=INITIAL_SCHEMA):
    with host.lock(), tempfile.TemporaryDirectory(prefix="pyp-login-photo-0135-") as private:
        host._assert_locked()
        directory = Path(private)
        docker_root = Path(docker("info", "--format", "{{.DockerRootDir}}").decode().strip())
        total_bytes = sum(entry["archive_size"] for entry in manifest["images"].values())
        require(docker_root.is_absolute(), "docker_storage_invalid")
        same_disk = directory.stat().st_dev == docker_root.stat().st_dev
        require(shutil.disk_usage(directory).free >= total_bytes + RESERVE
                and shutil.disk_usage(docker_root).free >= (5 if same_disk else 4) * total_bytes + RESERVE,
                "stage_disk_space_low")
        receive(stream, directory, manifest)
        items = containers()
        selected = select_runtime(items)
        require(schema_revision(selected["db"]) == schema, "initial_schema_invalid")
        before = peers(items, set())
        # Validate both tag slots before importing either image.
        for item in manifest["images"].values():
            known = docker("image", "ls", "--no-trunc", "--quiet", item["tag"]).decode().split()
            require(not known or set(known) == {item["image_id"]}, "stage_tag_occupied")
        for role in ROLES:
            authorization.check()
            host._assert_locked()
            docker("image", "load", "--input", str(directory / f"{role}.tar.gz"), timeout=240)
            item = manifest["images"][role]
            validate_role_image(image(item["tag"]), {**item, "product_sha": manifest["revision"]}, role)
        require(peers(containers(), set()) == before, "stage_peers_changed")
    return {"status": "staged_verified", "artifact_fingerprint": digest(manifest)}


def main(expected_support_sha):
    try:
        os.umask(0o077)
        stream = sys.stdin.buffer
        line = stream.readline(65537)
        require(len(line) <= 65536 and line.endswith(b"\n"), "request_size_invalid")
        request = json.loads(line)
        require(set(request) == {"support_sha", "run_id", "token", "profile", "operation", "manifest", "release", "approval"}
                and request["support_sha"] == expected_support_sha
                and type(request["run_id"]) is int and request["run_id"] > 0
                and request["profile"] in {"migration", "api-web"}
                and request["operation"] in {"stage", "inventory", "publish", "recovery-inventory", "recover"},
                "request_invalid")
        manifest = request["manifest"]
        validate_manifest(manifest, manifest["revision"], manifest["build_run_id"])
        approval = request["approval"]
        operation = request["operation"]
        release = request["release"]
        if operation == "stage":
            require(release == "none" and HEX.fullmatch(approval) and approval == digest(manifest),
                    "artifact_approval_invalid")
        else:
            require(not stream.read(1), "unexpected_payload")
            if operation == "inventory":
                require(release == approval == "none", "inventory_request_invalid")
            elif operation == "publish":
                require(HEX.fullmatch(release) and release == approval, "publication_request_invalid")
            elif operation == "recovery-inventory":
                require(HEX.fullmatch(release) and approval == "none", "recovery_inventory_request_invalid")
            else:
                require(HEX.fullmatch(release) and HEX.fullmatch(approval) and release != approval,
                        "recovery_request_invalid")
        authorization = LoginPhotoApproval(request)
        authorization.validate()
        if request["profile"] == "api-web":
            schema, root = TARGET_SCHEMA, API_WEB_STATE
        else:
            schema, root = INITIAL_SCHEMA, STATE
        host = WalletDockerHost(authorization, root)
        if operation == "stage":
            receipt = stage(stream, manifest, authorization, host, schema=schema)
        elif operation == "inventory":
            with host.lock():
                plan, _ = publication_plan(manifest, schema=schema)
            receipt = {"status": "inventory_verified", "inventory": plan, "fingerprint": digest(plan)}
        elif operation == "publish":
            receipt = publish(manifest, release, authorization, host, root, schema=schema)
        elif operation == "recovery-inventory":
            with host.lock():
                proof, _, _, _ = recovery_inventory(manifest, release, root, schema=schema)
            receipt = {"status": "recovery_inventory_verified", "recovery": proof, "fingerprint": digest(proof)}
        else:
            receipt = recover(manifest, release, approval, authorization, host, root, schema=schema)
        print(json.dumps(receipt, sort_keys=True))
    except Exception:  # noqa: BLE001 - host details and credentials must not escape
        print('{"status":"refused","error":"login_photo_host_failed"}')
        return 1
    return 0
