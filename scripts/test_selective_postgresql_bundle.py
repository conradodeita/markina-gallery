import io
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import selective_postgresql_bundle as bundle


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def test_bundle_uses_committed_bytes_and_refuses_different_main(tmp_path):
    git(tmp_path, "init")
    for name in bundle.REQUIRED:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("committed fixture", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(
        tmp_path,
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.test",
        "commit",
        "-m",
        "fixture",
    )
    sha = git(tmp_path, "rev-parse", "HEAD").decode().strip()
    git(tmp_path, "update-ref", "refs/remotes/origin/main", sha)
    (tmp_path / "backend/app/auth.py").write_text("dirty fixture", encoding="utf-8")
    with tarfile.open(
        fileobj=io.BytesIO(bundle.build_selective_bundle(tmp_path, sha))
    ) as tar:
        assert tar.extractfile("backend/app/auth.py").read() == b"committed fixture"
    with pytest.raises(ValueError, match="selective_bundle_main_mismatch"):
        bundle.build_selective_bundle(tmp_path, "a" * 40)


def test_bundle_rejects_missing_committed_launcher(tmp_path):
    git(tmp_path, "init")
    (tmp_path / "fixture").write_text("fixture", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(
        tmp_path,
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.test",
        "commit",
        "-m",
        "fixture",
    )
    sha = git(tmp_path, "rev-parse", "HEAD").decode().strip()
    git(tmp_path, "update-ref", "refs/remotes/origin/main", sha)
    with pytest.raises(ValueError, match="selective_bundle_missing_entry"):
        bundle.build_selective_bundle(tmp_path, sha)


def test_received_bundle_rejects_digest_and_committed_content_mismatch(tmp_path):
    import hashlib

    git(tmp_path, "init")
    for name in bundle.REQUIRED:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("committed fixture", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(
        tmp_path,
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.test",
        "commit",
        "-m",
        "fixture",
    )
    sha = git(tmp_path, "rev-parse", "HEAD").decode().strip()
    git(tmp_path, "update-ref", "refs/remotes/origin/main", sha)
    archive = bundle.build_selective_bundle(tmp_path, sha)
    files = bundle.verify_selective_bundle(
        tmp_path, sha, archive, hashlib.sha256(archive).hexdigest()
    )
    assert files["backend/app/auth.py"] == b"committed fixture"
    with pytest.raises(ValueError, match="selective_bundle_digest_mismatch"):
        bundle.verify_selective_bundle(tmp_path, sha, archive, "0" * 64)
    rewritten = io.BytesIO()
    with (
        tarfile.open(fileobj=io.BytesIO(archive)) as source,
        tarfile.open(fileobj=rewritten, mode="w") as target,
    ):
        for member in source:
            data = source.extractfile(member).read() if member.isfile() else None
            if member.name == "backend/app/auth.py":
                data = b"tampered fixture"
                member.size = len(data)
            target.addfile(member, io.BytesIO(data) if data is not None else None)
    changed = rewritten.getvalue()
    with pytest.raises(ValueError, match="selective_bundle_content_mismatch"):
        bundle.verify_selective_bundle(
            tmp_path, sha, changed, hashlib.sha256(changed).hexdigest()
        )


def test_bundle_rejects_symlink_blob_in_commit(tmp_path):
    git(tmp_path, "init")
    for name in bundle.REQUIRED:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("committed fixture", encoding="utf-8")
    git(tmp_path, "add", ".")
    blob = git(tmp_path, "hash-object", "-w", "backend/app/auth.py").decode().strip()
    git(tmp_path, "update-index", "--cacheinfo", f"120000,{blob},backend/app/auth.py")
    git(
        tmp_path,
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.test",
        "commit",
        "-m",
        "fixture",
    )
    sha = git(tmp_path, "rev-parse", "HEAD").decode().strip()
    git(tmp_path, "update-ref", "refs/remotes/origin/main", sha)
    with pytest.raises(ValueError, match="selective_bundle_mode_invalid"):
        bundle.build_selective_bundle(tmp_path, sha)
