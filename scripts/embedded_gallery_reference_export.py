"""Exportador de imagem de referência para uso por um comando SSH restrito."""

import gzip
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from datetime import datetime, timezone

from scripts import embedded_gallery_release_inventory as probe
from scripts.embedded_gallery_promotion_inputs import ROLES, require
from scripts.embedded_gallery_release_bundle import FROM

POLICY_PATH = "/etc/markina-embedded-gallery-reference-export.json"
COMMAND = re.compile(
    r"MARKINA_EMBEDDED_REFERENCE_EXPORT ([1-9][0-9]{0,19}) ([0-9a-f]{40}) ([0-9a-f]{64}) "
    r"(api|web|worker|proxy) (sha256:[0-9a-f]{64})"
)


def verified_image(role, expected_id, expected_fingerprint, collect, inspect):
    require(role in ROLES, "reference_role")
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", expected_id), "reference_image_format")
    require(re.fullmatch(r"[0-9a-f]{64}", expected_fingerprint), "reference_fingerprint_format")
    report = collect()
    require(report["fingerprint"] == expected_fingerprint, "reference_inventory_changed")
    inventory = report["inventory"]
    require(inventory["schema"] == FROM, "reference_schema_changed")
    require(inventory["services"][ROLES[role]]["image"] == expected_id, "reference_image_changed")
    [image] = json.loads(inspect("image", "inspect", expected_id))
    require(image["Id"] == expected_id and (image["Os"], image["Architecture"]) == ("linux", "arm64"),
            "reference_image_identity")
    return expected_id


def stream_docker_image(image_id, output):
    """Only image bytes are copied. This function does not tag or load images."""
    with subprocess.Popen(
        ["docker", "image", "save", image_id], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    ) as process:
        try:
            with gzip.GzipFile(fileobj=output, mode="wb", compresslevel=1, mtime=0) as archive:
                shutil.copyfileobj(process.stdout, archive, length=1024 * 1024)
            require(process.wait() == 0, "reference_export_failed")
        except BaseException:
            if process.poll() is None:
                process.kill()
            raise


def export_reference(role, expected_id, expected_fingerprint, output, *,
                     collect=probe.collect, inspect=probe.docker, stream=stream_docker_image):
    """The protected caller owns authorization, timeout and discarding failed output."""
    image_id = verified_image(role, expected_id, expected_fingerprint, collect, inspect)
    stream(image_id, output)
    verified_image(role, expected_id, expected_fingerprint, collect, inspect)



def read_policy():
    fd = os.open(POLICY_PATH, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as file:
        info = os.fstat(file.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022,
                "reference_policy_untrusted")
        data = file.read(4097)
    require(len(data) <= 4096, "reference_policy_size")
    return json.loads(data)


def serve_reference(command, output, *, now, load_policy=read_policy, export=export_reference):
    requested = COMMAND.fullmatch(command)
    require(requested, "reference_command")
    run_id, sha, fingerprint, role, identity = requested.groups()
    policy = load_policy()
    expires = datetime.strptime(policy["expires_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    require(now < expires, "reference_approval_expired")
    require(policy["run"] == run_id and policy["sha"] == sha
            and policy["inventory_fingerprint"] == fingerprint, "reference_approval_scope")
    require(set(policy["images"]) == set(ROLES) and policy["images"][role] == identity,
            "reference_approval_image")
    export(role, identity, fingerprint, output)


def main():
    try:
        serve_reference(os.environ.get("SSH_ORIGINAL_COMMAND", ""), sys.stdout.buffer, now=datetime.now(timezone.utc))
        sys.stdout.buffer.flush()
    except Exception:  # noqa: BLE001 - Keep exception details out of the forced SSH channel.
        print("embedded_gallery_reference_export_refused", file=sys.stderr)
        return 1
    return 0
