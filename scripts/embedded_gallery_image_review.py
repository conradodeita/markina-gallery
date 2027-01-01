"""Inspeção local das imagens de referência. O SSH recebe somente o relatório."""

import argparse
import gzip
import hashlib
import json
import re
import subprocess
import tarfile
from pathlib import Path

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


def scan_bytes(source):
    digest = hashlib.sha256()
    hits = set()
    tail = b""
    while block := source.read(1024 * 1024):
        digest.update(block)
        data = tail + block
        hits.update(name for name, pattern in MARKERS.items() if name not in hits and pattern.search(data))
        tail = data[-512:]
    return "sha256:" + digest.hexdigest(), hits


def scan_archive(source, expected):
    found = set()
    hits = set()
    with tarfile.open(fileobj=source, mode="r|*") as archive:
        for entry in archive:
            if not entry.isfile():
                continue
            with archive.extractfile(entry) as member:
                if member.peek(2).startswith(b"\x1f\x8b"):
                    with gzip.GzipFile(fileobj=member) as layer:
                        digest, detected = scan_bytes(layer)
                else:
                    digest, detected = scan_bytes(member)
            if digest in expected:
                found.add(digest)
                hits.update(detected)
    require(found == expected, "reference_layer_coverage")
    return sorted(hits)


def scan_image(identity, expected):
    with subprocess.Popen(["docker", "image", "save", identity], stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as process:
        try:
            hits = scan_archive(process.stdout, expected)
            require(process.wait() == 0, "reference_image_read")
        except BaseException:
            if process.poll() is None:
                process.kill()
            raise
    return hits


def parse_request(report, roles):
    inventory = report["inventory"]
    fingerprint = hashlib.sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest()
    require(fingerprint == report["fingerprint"], "reference_inventory_fingerprint")
    require(inventory["schema"] == "20261213_0138", "reference_inventory_schema")
    images = {role: inventory["services"][service]["image"] for role, service in roles.items()}
    require(all(matches(DIGEST, identity) for identity in images.values()), "reference_image_identity")
    return {"fingerprint": fingerprint, "images": images}


def review(request, roles, collect, inspect, scan=scan_image):
    before = collect()
    require(parse_request(before, roles) == request, "reference_inventory_changed")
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
            "indicators": scan(identity, {identity, *layers}),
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
except Exception:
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
