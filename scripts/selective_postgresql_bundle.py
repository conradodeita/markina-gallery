"""Build the selective runtime archive exclusively from a reviewed Git commit."""

import hashlib
import io
import os
import re
import subprocess
import tarfile
from pathlib import Path, PurePosixPath

ROOTS = (
    "backend/app",
    "backend/backup-tools.lock",
    "scripts/restore_global_postgresql_backup.py",
    "scripts/selective_postgresql_host.py",
    "scripts/selective_postgresql_isolator.py",
    "scripts/selective_postgresql_handoff.py",
)
REQUIRED = ROOTS[1:] + (
    "backend/app/auth.py",
    "backend/app/global_postgresql_backup.py",
    "backend/app/global_postgresql_tenant_recovery.py",
    "backend/app/global_postgresql_tenant_recovery_inventory.py",
    "backend/app/global_postgresql_tenant_recovery_run.py",
)


def _git(root: Path, *args: str) -> bytes:
    result = subprocess.run(
        [
            "git",
            *(
                ["-c", "safe.directory=/opt/markina-gallery"]
                if str(root) == "/opt/markina-gallery"
                else []
            ),
            "-C",
            str(root),
            *args,
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
        timeout=60,
    )
    if result.returncode:
        raise ValueError("selective_bundle_git_failed")
    return result.stdout


def build_selective_bundle(root: Path, sha: str) -> bytes:
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("selective_bundle_sha_invalid")
    if _git(root, "rev-parse", "refs/remotes/origin/main").decode().strip() != sha:
        raise ValueError("selective_bundle_main_mismatch")
    entries = _git(root, "ls-tree", "-r", "-z", sha, "--", *ROOTS).split(bytes([0]))
    expected = set()
    for entry in entries:
        if not entry:
            continue
        metadata, path = entry.split(bytes([9]), 1)
        mode, kind, _blob = metadata.split()
        name = path.decode("utf-8")
        if mode not in {b"100644", b"100755"} or kind != b"blob":
            raise ValueError("selective_bundle_mode_invalid")
        if not any(name == prefix or name.startswith(prefix + "/") for prefix in ROOTS):
            raise ValueError("selective_bundle_path_invalid")
        expected.add(name)
    if not set(REQUIRED) <= expected:
        raise ValueError("selective_bundle_missing_entry")
    archive = _git(root, "archive", "--format=tar", sha, "--", *ROOTS)
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tar:
        files = set()
        for member in tar:
            if member.isdir():
                continue
            if (
                not member.isfile()
                or member.name not in expected
                or member.name in files
            ):
                raise ValueError("selective_bundle_archive_invalid")
            files.add(member.name)
        if files != expected:
            raise ValueError("selective_bundle_archive_invalid")
    return archive


def verify_selective_bundle(
    root: Path, sha: str, archive: bytes, digest: str
) -> dict[str, bytes]:
    if (
        not isinstance(digest, str)
        or not re.fullmatch(r"[0-9a-f]{64}", digest)
        or hashlib.sha256(archive).hexdigest() != digest
    ):
        raise ValueError("selective_bundle_digest_mismatch")
    expected_archive = build_selective_bundle(root, sha)

    def contents(payload):
        files = {}
        with tarfile.open(fileobj=io.BytesIO(payload), mode="r:") as tar:
            for member in tar:
                path = PurePosixPath(member.name)
                if (
                    path.is_absolute()
                    or ".." in path.parts
                    or str(path) != member.name.rstrip("/")
                ):
                    raise ValueError("selective_bundle_archive_invalid")
                if member.isdir():
                    continue
                if not member.isfile() or member.name in files:
                    raise ValueError("selective_bundle_archive_invalid")
                source = tar.extractfile(member)
                if source is None:
                    raise ValueError("selective_bundle_archive_invalid")
                files[member.name] = source.read()
        return files

    expected, received = contents(expected_archive), contents(archive)
    if expected != received:
        raise ValueError("selective_bundle_content_mismatch")
    return received


def unpack_selective_bundle(
    root: Path, sha: str, archive: bytes, digest: str, private_run: Path
) -> Path:
    files = verify_selective_bundle(root, sha, archive, digest)
    info = private_run.lstat()
    if (
        private_run.is_symlink()
        or not private_run.is_dir()
        or private_run.resolve() != private_run
        or info.st_mode & 0o077
        or (hasattr(os, "getuid") and info.st_uid != os.getuid())
    ):
        raise ValueError("selective_bundle_workspace_invalid")
    destination = private_run / "runtime"
    destination.mkdir(mode=0o700)
    for name, payload in files.items():
        target = destination / name
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with target.open("xb") as output:
            output.write(payload)
        target.chmod(0o600)
    return destination


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha", required=True)
    arguments = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    temporary = os.environ.get("RUNNER_TEMP", "")
    output_root = Path(temporary)
    if not temporary or not output_root.is_absolute() or not output_root.is_dir():
        raise ValueError("selective_bundle_output_invalid")
    archive = build_selective_bundle(root, arguments.sha)
    path = output_root / "pyp-selective-runtime.tar"
    with path.open("xb") as output:
        output.write(archive)
    print(f"selective_bundle_sha256={hashlib.sha256(archive).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
