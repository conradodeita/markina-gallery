"""Prepare the reviewed, source-only overlay for the production indexer."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

BASE = "78fce3769620805d0e80309d3f1a66d85646231b"
PRODUCT = "d1bbe618f188613f38d6b02e040cfd6b094869f0"
IMAGE = "sha256:53acd670e8ca9636fd54c16bbd967103b66a7c1ce40e2b409b014cfefc0b2947"
ORIGINAL_SOURCES = {
    "backend/app/media.py": (
        "cc5ebe16", "0a7788c4c36cbfc91c39524186615bb4e85982c56cd7152b4ab86a5a85fa314d",
    ),
    "backend/app/facial/lifecycle.py": (
        BASE, "bdebaba1f72f0e0131c4a50b64a7139f33600c04baa05ac46db77d3cdd72c085",
    ),
    "backend/app/facial/provider.py": (
        BASE, "c266731d7a59924527fc8ee6934d794ab2bc5a91078b94640ee50d5cc1ef2efd",
    ),
}

ROOT = Path(__file__).resolve().parents[1]


def git(*args: str, cwd: Path = ROOT, data: bytes | None = None) -> bytes:
    return subprocess.run(
        ["git", "-c", f"safe.directory={ROOT}", *args], cwd=cwd, input=data, capture_output=True, check=True, timeout=30,
    ).stdout


def prepare(output: Path) -> dict:
    patch = git("diff", "--no-ext-diff", "--binary", BASE, PRODUCT, "--", *ORIGINAL_SOURCES)
    with tempfile.TemporaryDirectory(prefix="pyp-index-prepare-") as private:
        workspace = Path(private)
        for source, (revision, checksum) in ORIGINAL_SOURCES.items():
            payload = git("show", f"{revision}:{source}")
            if hashlib.sha256(payload.replace(b"\n", b"\r\n")).hexdigest() != checksum:
                raise ValueError(f"Fonte original divergente: {source}")
            path = workspace / source
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
        git("apply", "--check", "-", cwd=workspace, data=patch)
        git("apply", "-", cwd=workspace, data=patch)
        updated = {}
        for source in ORIGINAL_SOURCES:
            payload = (workspace / source).read_bytes()
            ast.parse(payload, filename=source)
            updated[source.removeprefix("backend/")] = payload.replace(b"\n", b"\r\n")

    output.mkdir(parents=True, exist_ok=False)
    for destination, payload in updated.items():
        path = output / destination
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    manifest = {
        "base_image": IMAGE,
        "reviewed_product": PRODUCT,
        "source_sha256": {
            path.removeprefix("backend/"): checksum
            for path, (_, checksum) in ORIGINAL_SOURCES.items()
        },
        "overlay_sha256": {
            path: hashlib.sha256(payload).hexdigest() for path, payload in updated.items()
        },
    }
    (output / "overlay.json").write_text(
        json.dumps(manifest, sort_keys=True) + "\n", encoding="utf-8",
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.output), sort_keys=True))


if __name__ == "__main__":
    main()
