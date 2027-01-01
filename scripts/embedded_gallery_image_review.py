"""Inspeção local das imagens de referência. O SSH recebe somente o relatório."""

import argparse
import base64
import gzip
import hashlib
import json
import os
import re
import stat
from contextlib import ExitStack, contextmanager
from functools import partial
from pathlib import Path, PurePosixPath

DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
FINGERPRINT = re.compile(r"[0-9a-f]{64}")
REVISION = re.compile(r"[0-9a-f]{40}")
MARKERS = {
    "private_key": re.compile(rb"-----BEGIN (?:[A-Z0-9]+ )?PRIVATE KEY-----"),
    "provider_token": re.compile(rb"(?:gh[pousr]_[A-Za-z0-9]{30,255}|(?:AKIA|ASIA)[A-Z0-9]{16})"),
    "credential_assignment": re.compile(
        rb"""(?i)(?:password|api[_-]key|client[_-]secret|access[_-]token)["']?[ \t]{0,8}[:=][ \t]{0,8}"""
        rb"""["']?[A-Za-z0-9_/+=@-]{12,255}"""
    ),
}


def require(condition, code):
    if not condition:
        raise ValueError(code)


def matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value)


def blocks(file):
    while block := file.read(1024 * 1024):
        yield block


def scan_bytes(chunks):
    digest = hashlib.sha256()
    hits = set()
    tail = b""
    for block in chunks:
        digest.update(block)
        data = tail + block
        hits.update(name for name, pattern in MARKERS.items() if name not in hits and pattern.search(data))
        tail = data[-512:]
    return "sha256:" + digest.hexdigest(), hits


def relative_parts(name):
    path = PurePosixPath(name)
    require(path.parts and not path.is_absolute() and ".." not in path.parts, "reference_storage_path")
    return path.parts


@contextmanager
def regular_file(root, name):
    parts = relative_parts(name)
    directories = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY
    with ExitStack() as scope:
        directory = os.open(root, directories)
        scope.callback(os.close, directory)
        for part in parts[:-1]:
            directory = os.open(part, directories, dir_fd=directory)
            scope.callback(os.close, directory)
        expected = os.stat(parts[-1], dir_fd=directory, follow_symlinks=False)
        require(stat.S_ISREG(expected.st_mode), "reference_storage_file")
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as file:
            actual = os.fstat(file.fileno())
            require(stat.S_ISREG(actual.st_mode) and os.path.samestat(expected, actual), "reference_storage_file")
            yield file


def layer_blocks(metadata, read_file, location):
    position = 0
    while line := metadata.readline(1024 * 1024 + 1):
        require(len(line) <= 1024 * 1024, "reference_layer_metadata")
        entry = json.loads(line)
        require(entry["position"] == position, "reference_layer_metadata")
        position += 1
        if entry["type"] == 2:
            yield base64.b64decode(entry["payload"], validate=True)
        else:
            require(entry["type"] == 1 and type(entry.get("size", 0)) is int, "reference_layer_metadata")
            remaining = entry.get("size", 0)
            require(remaining >= 0, "reference_layer_metadata")
            if remaining == 0:
                continue
            name = os.fsdecode(base64.b64decode(entry["name_raw"], validate=True)) if entry.get("name_raw") else entry["name"]
            parts = relative_parts(name)
            with read_file(location + "/" + "/".join(parts)) as file:
                for block in blocks(file):
                    remaining -= len(block)
                    require(remaining >= 0, "reference_layer_file_size")
                    yield block
            require(remaining == 0, "reference_layer_file_size")


def scan_image(identity, layers, read_file):
    config_path = "image/overlay2/imagedb/content/sha256/" + identity[7:]
    with read_file(config_path) as config:
        digest, hits = scan_bytes(blocks(config))
    require(digest == identity, "reference_config_coverage")
    chain = ""
    for diff_id in layers:
        chain = ("sha256:" + hashlib.sha256(f"{chain} {diff_id}".encode()).hexdigest()) if chain else diff_id
        layer_path = "image/overlay2/layerdb/sha256/" + chain[7:]
        with read_file(layer_path + "/cache-id") as cached:
            cache_id = cached.read(65).strip().decode("ascii")
        require(matches(FINGERPRINT, cache_id), "reference_cache_id")
        with read_file(layer_path + "/tar-split.json.gz") as packed, gzip.GzipFile(fileobj=packed) as metadata:
            digest, layer_hits = scan_bytes(layer_blocks(metadata, read_file, f"overlay2/{cache_id}/diff"))
        require(digest == diff_id, "reference_layer_coverage")
        hits.update(layer_hits)
    return sorted(hits)


def overlay_reader(inspect):
    storage = json.loads(inspect("info", "--format",
                                 '{"driver":{{json .Driver}},"status":{{json .DriverStatus}},"root":{{json .DockerRootDir}}}'))
    require(storage["driver"] == "overlay2"
            and ["driver-type", "io.containerd.snapshotter.v1"] not in (storage["status"] or []),
            "reference_storage_unsupported")
    root = storage["root"]
    require(isinstance(root, str) and PurePosixPath(root).is_absolute() and root != "/", "reference_storage_root")
    return partial(regular_file, root)


def parse_request(report, roles):
    inventory = report["inventory"]
    fingerprint = hashlib.sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest()
    require(fingerprint == report["fingerprint"], "reference_inventory_fingerprint")
    require(inventory["schema"] == "20261213_0138", "reference_inventory_schema")
    images = {role: inventory["services"][service]["image"] for role, service in roles.items()}
    require(all(matches(DIGEST, identity) for identity in images.values()), "reference_image_identity")
    return {"fingerprint": fingerprint, "images": images}


def review(request, roles, collect, inspect, scan=None):
    before = collect()
    require(parse_request(before, roles) == request, "reference_inventory_changed")
    if scan is None:
        scan = partial(scan_image, read_file=overlay_reader(inspect))
    images = {}
    for role, identity in request["images"].items():
        [image] = json.loads(inspect("image", "inspect", identity))
        require(image["Id"] == identity and (image["Os"], image["Architecture"]) == ("linux", "arm64"),
                "reference_image_identity")
        layers = image["RootFS"]["Layers"]
        require(layers and all(matches(DIGEST, layer) for layer in layers), "reference_layer_identity")
        revision = (image["Config"].get("Labels") or {}).get("org.opencontainers.image.revision")
        manifests = [ref.rpartition("@")[2] for ref in image.get("RepoDigests") or []]
        images[role] = {
            "id": identity,
            "layers_checked": len(layers),
            "revision_label": revision if matches(REVISION, revision) else None,
            "registry_digests": sorted({digest for digest in manifests if matches(DIGEST, digest)}),
            "indicators": scan(identity, layers),
        }
    require(collect() == before, "reference_inventory_changed")
    return {"state": "patterns_reviewed", "fingerprint": request["fingerprint"], "images": images}


def validated_report(request, report):
    require(report["state"] == "patterns_reviewed" and report["fingerprint"] == request["fingerprint"],
            "reference_report_scope")
    require(set(report["images"]) == set(request["images"]), "reference_report_roles")
    safe = {}
    for role, identity in request["images"].items():
        item = report["images"][role]
        require(item["id"] == identity and type(item["layers_checked"]) is int and item["layers_checked"] > 0,
                "reference_report_identity")
        revision = item["revision_label"]
        require(revision is None or matches(REVISION, revision), "reference_report_revision")
        digests = item["registry_digests"]
        indicators = item["indicators"]
        require(isinstance(digests, list) and all(matches(DIGEST, digest) for digest in digests),
                "reference_report_digests")
        require(isinstance(indicators, list) and all(isinstance(name, str) and name in MARKERS for name in indicators),
                "reference_report_indicators")
        safe[role] = {key: item[key] for key in ("id", "layers_checked", "revision_label", "registry_digests", "indicators")}
    return {"state": "patterns_reviewed", "fingerprint": request["fingerprint"], "images": safe}


def remote_source(request, roles):
    sources = Path(__file__).resolve().parent
    inventory = (sources / "embedded_gallery_release_inventory.py").read_text(encoding="utf-8")
    audit = Path(__file__).read_text(encoding="utf-8")
    return f"""import json
import signal
import sys

def deadline(*_):
    raise TimeoutError

signal.signal(signal.SIGALRM, deadline)
signal.alarm(720)
try:
    inventory = {{"__name__": "inventory"}}
    audit = {{"__name__": "audit"}}
    exec(compile({inventory!r}, "inventory", "exec"), inventory)
    exec(compile({audit!r}, "audit", "exec"), audit)
    report = audit["review"]({request!r}, {roles!r}, inventory["collect"], inventory["docker"])
    print(json.dumps(report, sort_keys=True))
except PermissionError:
    sys.exit("embedded_gallery_image_review_storage_access_denied")
except Exception as error:
    if isinstance(error, ValueError) and str(error) in ("reference_storage_unsupported", "reference_storage_root"):
        sys.exit(str(error))
    sys.exit("embedded_gallery_image_review_refused")
"""


def main():
    from scripts.embedded_gallery_promotion_inputs import ROLES

    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--check-report", type=Path)
    args = parser.parse_args()
    request = parse_request(json.loads(args.inventory.read_bytes()), ROLES)
    if args.check_report:
        result = validated_report(request, json.loads(args.check_report.read_bytes()))
        print(json.dumps(result, sort_keys=True))
    else:
        print(remote_source(request, ROLES))


if __name__ == "__main__":
    main()
