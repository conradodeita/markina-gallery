"""Exportador de imagem de referência para revisão, sem integração ao host."""

import gzip
import json
import re
import shutil
import subprocess

from scripts import embedded_gallery_release_inventory as probe
from scripts.embedded_gallery_promotion_inputs import ROLES, require
from scripts.embedded_gallery_release_bundle import FROM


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
