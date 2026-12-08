from hashlib import sha256
from pathlib import Path

import pytest

from scripts.prepare_public_upload_index_overlay import (
    IMAGE,
    ORIGINAL_SOURCES,
    PRODUCT,
    prepare,
)


def test_overlay_preserves_indexer_base_and_contains_only_reviewed_source(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    manifest = prepare(first)
    assert manifest == prepare(second)
    assert manifest["base_image"] == IMAGE
    assert manifest["reviewed_product"] == PRODUCT
    modules = {Path(path.removeprefix("backend/")).as_posix() for path in ORIGINAL_SOURCES}
    assert {path.relative_to(first).as_posix() for path in first.rglob("*") if path.is_file()} == (
        modules | {"overlay.json"}
    )
    assert {
        path: sha256((first / path).read_bytes()).hexdigest()
        for path in modules
    } == manifest["overlay_sha256"]
    assert b"def is_photo_source_jpeg" in (first / "app/media.py").read_bytes()
    assert b"is_photo_source_jpeg(opened)" in (first / "app/facial/provider.py").read_bytes()

    with pytest.raises(FileExistsError):
        prepare(first)
