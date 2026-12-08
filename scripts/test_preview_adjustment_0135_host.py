"""Exercise the request boundary without running production commands."""

import io
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts import global_postgresql_publication_caller as caller
from scripts import preview_adjustment_0135_bootstrap as bootstrap
from scripts import preview_adjustment_0135_host as host
from scripts.preview_adjustment_0135_contract import PRODUCT_SHA, PROFILE, TAG
from scripts.web_only_release_contract import digest

SUPPORT = "a" * 40
FINGERPRINT = "b" * 64


def request(operation, release, approval):
    return {
        "support_sha": SUPPORT, "run_id": 24, "token": "synthetic", "operation": operation,
        "release": release, "approval": approval,
        "manifest": {
            "profile": PROFILE, "product_sha": PRODUCT_SHA, "support_sha": SUPPORT,
            "build_run_id": 23, "tag": TAG, "image_id": "sha256:" + "c" * 64,
            "archive_sha256": "d" * 64, "archive_size": 6,
        },
    }


@pytest.mark.parametrize(("operation", "release", "approval"), [
    ("inventory", "none", "none"),
    ("publish", FINGERPRINT, FINGERPRINT),
    ("recovery-inventory", FINGERPRINT, "none"),
    ("recover", FINGERPRINT, "e" * 64),
])
def test_routes_only_bound_operations(operation, release, approval):
    payload = request(operation, release, approval)
    assert host.validate_request(payload, SUPPORT) == (payload["manifest"], operation, release, approval)


def test_stage_requires_exact_manifest_and_support():
    payload = request("stage", "none", FINGERPRINT)
    with pytest.raises(ValueError, match="preview_artifact_approval_invalid"):
        host.validate_request(payload, SUPPORT)
    payload["approval"] = digest(payload["manifest"])
    assert host.validate_request(payload, SUPPORT)[1] == "stage"
    with pytest.raises(ValueError, match="preview_request_invalid"):
        host.validate_request(payload, "f" * 40)
    for operation, release, approval in (
        ("migration", "none", "none"), ("publish", FINGERPRINT, "none"), ("recover", FINGERPRINT, FINGERPRINT),
    ):
        with pytest.raises(ValueError):
            host.validate_request(request(operation, release, approval), SUPPORT)


@pytest.mark.parametrize(("source", "error"), [
    (b"abc", "preview_artifact_truncated"),
    (b"abcdefgh", "preview_artifact_trailing_data"),
    (b"abcdef", None),
])
def test_receive_verifies_exact_archive_before_any_use(monkeypatch, tmp_path, source, error):
    called = []
    manifest = request("stage", "none", "none")["manifest"]
    monkeypatch.setattr(host, "validate_artifact", lambda archive, _: called.append(archive.read_bytes()))
    archive = tmp_path / "candidate.tar.gz"
    if error:
        with pytest.raises(ValueError, match=error):
            host.receive(io.BytesIO(source), archive, manifest)
        assert not called
    else:
        host.receive(io.BytesIO(source), archive, manifest)
        assert called == [source]



def test_host_imports_with_only_modules_from_the_approved_tree():
    root = Path(__file__).parents[1]
    modules = tuple(dict.fromkeys((*caller.MODULES, *bootstrap.ALLOWED)))

    def read(command, kind, ref):
        assert (command, kind) == ("cat-file", "blob")
        revision, filename = ref.split(":", 1)
        assert revision == SUPPORT
        return (root / filename).read_bytes()

    with patch.object(caller, "MODULES", modules), caller.pinned_scripts(SUPPORT, read=read):
        from scripts import preview_adjustment_0135_host as pinned_host

        assert pinned_host is not host
        assert pinned_host.STATE.name == "preview-adjustment-0135"
