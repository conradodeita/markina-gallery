"""Protected stdlib controller for the selective PostgreSQL recovery executor."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import signal
import socket
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import UUID

ROOT = Path("/opt/markina-gallery")
DOCKER = ["docker", "--host", "unix:///var/run/docker.sock"]
CONFIG = Path("/etc/pyp-global-postgresql-backup")
LOCK = Path("/var/lib/markina-gallery/deploy-state/production-release.lock")
LABEL = "io.pickyourpic.selective-postgresql-executor"
MAX_BUNDLE = 32 * 1024 * 1024
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")


class HandoffError(RuntimeError):
    pass


def command(args, *, timeout=60, data=None):
    environment = {
        "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "HOME": "/root",
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "safe.directory",
        "GIT_CONFIG_VALUE_0": str(ROOT),
    }
    try:
        r = subprocess.run(
            args,
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            check=False,
            env=environment,
        )
    except (OSError, subprocess.SubprocessError):
        raise HandoffError("selective_handoff_command_failed") from None
    if r.returncode:
        raise HandoffError("selective_handoff_command_failed")
    return r.stdout


def docker(*args, timeout=60):
    return command([*DOCKER, *args], timeout=timeout).decode().strip()


def inspect(kind, name):
    try:
        value = json.loads(docker(kind, "inspect", "--format", "{{json .}}", name))
    except (ValueError, TypeError):
        raise HandoffError("selective_handoff_inspection_invalid") from None
    if not isinstance(value, dict):
        raise HandoffError("selective_handoff_inspection_invalid")
    return value


def private_file(path):
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0
        or info.st_gid != 0
        or stat.S_IMODE(info.st_mode) != 0o600
        or info.st_nlink != 1
    ):
        raise HandoffError("selective_handoff_private_file_invalid")


def verify_host(sha, *, cleanup=False):
    if (
        os.name != "posix"
        or os.geteuid() != 0
        or socket.gethostname().split(".")[0] != "clearbudget-vnic"
    ):
        raise HandoffError("selective_handoff_host_invalid")
    if Path.cwd().resolve() != ROOT or not HEX40.fullmatch(sha):
        raise HandoffError("selective_handoff_identity_invalid")
    origin = (
        command(
            [
                "git",
                "-c",
                f"safe.directory={ROOT}",
                "-C",
                str(ROOT),
                "remote",
                "get-url",
                "origin",
            ]
        )
        .decode()
        .strip()
    )
    if origin not in (
        "https://github.com/conradodeita/markina-gallery.git",
        "git@github.com:conradodeita/markina-gallery.git",
        "ssh://git@github.com/conradodeita/markina-gallery.git",
    ):
        raise HandoffError("selective_handoff_repository_invalid")
    latest = (
        command(
            [
                "git",
                "-C",
                str(ROOT),
                "ls-remote",
                "--exit-code",
                "origin",
                "refs/heads/main",
            ]
        )
        .decode()
        .strip()
    )
    remote_sha, remote_ref = latest.split()
    if remote_ref != "refs/heads/main" or not HEX40.fullmatch(remote_sha):
        raise HandoffError("selective_handoff_main_invalid")
    if remote_sha != sha:
        if not cleanup:
            raise HandoffError("selective_handoff_main_changed")
        command(
            [
                "git",
                "-c",
                f"safe.directory={ROOT}",
                "-C",
                str(ROOT),
                "merge-base",
                "--is-ancestor",
                sha,
                remote_sha,
            ]
        )
    if (
        not cleanup
        and command(
            [
                "git",
                "-c",
                f"safe.directory={ROOT}",
                "-C",
                str(ROOT),
                "status",
                "--porcelain",
            ]
        ).strip()
    ):
        raise HandoffError("selective_handoff_checkout_dirty")
    return remote_sha


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise HandoffError("selective_handoff_module_unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def runtime_identities(sha):
    ids = docker(
        "image",
        "ls",
        "--no-trunc",
        "--quiet",
        "--filter",
        f"label=org.opencontainers.image.revision={sha}",
        "--filter",
        "label=com.markina-gallery.build-target=backup-worker",
    ).splitlines()
    ids = sorted(set(ids))
    if len(ids) != 1 or not re.fullmatch(r"sha256:[0-9a-f]{64}", ids[0]):
        raise HandoffError("selective_handoff_image_unavailable")
    image = inspect("image", ids[0])
    labels = image.get("Config", {}).get("Labels") or {}
    if (
        image.get("Id") != ids[0]
        or labels.get("org.opencontainers.image.revision") != sha
        or labels.get("com.markina-gallery.build-target") != "backup-worker"
    ):
        raise HandoffError("selective_handoff_image_invalid")
    dbs = docker(
        "container",
        "ls",
        "-q",
        "--no-trunc",
        "--filter",
        "label=com.docker.compose.project=markina-gallery",
        "--filter",
        "label=com.docker.compose.service=db",
    ).splitlines()
    if len(dbs) != 1 or not HEX64.fullmatch(dbs[0]):
        raise HandoffError("selective_handoff_database_ambiguous")
    db = inspect("container", dbs[0])
    db_labels = db.get("Config", {}).get("Labels") or {}
    if (
        db.get("Id") != dbs[0]
        or not db.get("State", {}).get("Running")
        or db.get("State", {}).get("Health", {}).get("Status") != "healthy"
        or db_labels.get("com.docker.compose.project") != "markina-gallery"
        or db_labels.get("com.docker.compose.service") != "db"
    ):
        raise HandoffError("selective_handoff_database_unhealthy")
    return ids[0], dbs[0]


def executor_names(run_id, attempt):
    return {
        docker_name
        for docker_name in docker(
            "container",
            "ls",
            "-a",
            "--format",
            "{{.Names}}",
            "--filter",
            f"label={LABEL}.run={run_id}",
            "--filter",
            f"label={LABEL}.attempt={attempt}",
        ).splitlines()
        if docker_name
    }


def cleanup_executors(run_id, attempt, sha):
    for name in executor_names(run_id, attempt):
        c = inspect("container", name)
        labels = c.get("Config", {}).get("Labels") or {}
        image = inspect("image", c.get("Image", ""))
        image_labels = image.get("Config", {}).get("Labels") or {}
        expected_labels = {
            **image_labels,
            f"{LABEL}.run": run_id,
            f"{LABEL}.attempt": attempt,
        }
        host = c.get("HostConfig") or {}

        if (
            name
            not in {
                f"pyp-selective-exec-{run_id}-{attempt}-preflight",
                f"pyp-selective-exec-{run_id}-{attempt}-execute",
            }
            or c.get("Name") != "/" + name
            or labels != expected_labels
            or image_labels.get("org.opencontainers.image.revision") != sha
            or image_labels.get("com.markina-gallery.build-target") != "backup-worker"
            or host.get("ReadonlyRootfs") is not True
            or host.get("Privileged") is not False
            or host.get("PortBindings") not in (None, {})
            or not str(host.get("NetworkMode", "")).startswith("container:")
            or host.get("CapDrop") != ["ALL"]
            or (host.get("CapAdd") or [])
            != (["DAC_OVERRIDE"] if name.endswith("-execute") else [])
            or host.get("Binds") not in (None, [])
            or any(
                mount.get("Type") not in {"bind", "volume"}
                or mount.get("RW") is not False
                or mount.get("Destination")
                not in {
                    str(ROOT),
                    str(CONFIG),
                    str(CONFIG / "repository"),
                    str(CONFIG / "restic-password"),
                    str(CONFIG / "rclone.conf"),
                    str(CONFIG / "selective-ledger-dsn"),
                    "/pyp-socket",
                }
                for mount in c.get("Mounts", [])
            )
            or not HEX64.fullmatch(c.get("Id", ""))
        ):
            raise HandoffError("selective_executor_cleanup_unverified")
        docker("container", "rm", "--force", c["Id"])
    if executor_names(run_id, attempt):
        raise HandoffError("selective_executor_cleanup_unverified")


def run_executor(
    phase, *, runtime, image_id, db_id, operation_id, run_id, attempt, sha, volume=None
):
    name = f"pyp-selective-exec-{run_id}-{attempt}-{phase}"
    if executor_names(run_id, attempt):
        raise HandoffError("selective_executor_identity_conflict")
    args = [
        "run",
        "--detach",
        "--pull=never",
        "--name",
        name,
        "--label",
        f"{LABEL}.run={run_id}",
        "--label",
        f"{LABEL}.attempt={attempt}",
        "--network",
        f"container:{db_id}",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=128",
        "--memory=1g",
        "--cpus=1",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=128m",
        "--mount",
        f"type=bind,source={runtime},target=/opt/markina-gallery,readonly",
        "--env",
        "PYTHONPATH=/opt/markina-gallery/backend:/opt/markina-gallery/scripts",
        "--env",
        "HOME=/tmp",
        "--entrypoint",
        "python",
    ]
    skeleton = runtime.parent / "config"
    skeleton.mkdir(mode=0o700, exist_ok=True)
    args += ["--mount", f"type=bind,source={skeleton},target={CONFIG},readonly"]
    for filename in (
        "repository",
        "restic-password",
        "rclone.conf",
        "selective-ledger-dsn",
    ):
        (skeleton / filename).touch(mode=0o600, exist_ok=True)
        path = CONFIG / filename
        private_file(path)
        args += ["--mount", f"type=bind,source={path},target={path},readonly"]
    if volume:
        args += [
            "--cap-add=DAC_OVERRIDE",
            "--mount",
            f"type=volume,source={volume},target=/pyp-socket,readonly",
        ]
    args += [
        image_id,
        "-B",
        "/opt/markina-gallery/scripts/selective_postgresql_host.py",
        "--phase",
        phase,
        "--operation-id",
        str(operation_id),
        "--run-id",
        run_id,
        "--attempt",
        attempt,
        "--sha",
        sha,
    ]
    try:
        container_id = docker(*args, timeout=120)
        if not HEX64.fullmatch(container_id):
            raise HandoffError("selective_executor_identity_invalid")
        record = inspect("container", container_id)
        if (
            record.get("Id") != container_id
            or record.get("Image") != image_id
            or record.get("HostConfig", {}).get("NetworkMode") != f"container:{db_id}"
        ):
            raise HandoffError("selective_executor_identity_invalid")
        code = docker("container", "wait", container_id, timeout=900)
        if code != "0":
            raise HandoffError("selective_executor_failed")
        output = docker("container", "logs", "--tail", "2", container_id)
        if len(output.encode()) > 32768:
            raise HandoffError("selective_executor_receipt_invalid")
        receipt = json.loads(output)
        if not isinstance(receipt, dict):
            raise HandoffError("selective_executor_receipt_invalid")
        return receipt
    finally:
        cleanup_executors(run_id, attempt, sha)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--operation-id", type=UUID, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--attempt", required=True)
    parser.add_argument("--digest")
    parser.add_argument("--cleanup", action="store_true")
    args = parser.parse_args()
    try:
        if (
            not re.fullmatch(r"[1-9][0-9]{0,19}", args.run_id)
            or args.attempt != "1"
            or not args.operation_id.int
        ):
            raise HandoffError("selective_handoff_identity_invalid")
        verify_host(args.sha, cleanup=args.cleanup)
        import fcntl
        import pwd

        directory = LOCK.parent.lstat()
        ubuntu = pwd.getpwnam("ubuntu")
        if (
            not stat.S_ISDIR(directory.st_mode)
            or directory.st_uid != ubuntu.pw_uid
            or stat.S_IMODE(directory.st_mode) != 0o700
        ):
            raise HandoffError("selective_handoff_lock_invalid")
        descriptor = os.open(LOCK, os.O_RDONLY | os.O_NOFOLLOW)
        lock_file = os.fdopen(descriptor, "rb")
        info = os.fstat(lock_file.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != ubuntu.pw_uid
            or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_nlink != 1
        ):
            lock_file.close()
            raise HandoffError("selective_handoff_lock_invalid")
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        # The process retains lock_file until exit, serializing host operations.
        # Load all controller dependencies from the same immutable Git revision.
        with tempfile.TemporaryDirectory(
            prefix="pyp-selective-bootstrap-", dir="/tmp"
        ) as bootstrap:
            bootstrap = Path(bootstrap)
            for filename in (
                "selective_postgresql_bundle.py",
                "selective_postgresql_isolator.py",
                "restore_global_postgresql_backup.py",
            ):
                (bootstrap / filename).write_bytes(
                    command(
                        [
                            "git",
                            "-C",
                            str(ROOT),
                            "show",
                            f"{args.sha}:scripts/{filename}",
                        ]
                    )
                )
            (bootstrap / "backend" / "app").mkdir(parents=True)
            (bootstrap / "backend" / "app" / "__init__.py").write_text("")
            (bootstrap / "backend" / "app" / "global_postgresql_backup.py").write_bytes(
                command(
                    [
                        "git",
                        "-C",
                        str(ROOT),
                        "show",
                        f"{args.sha}:backend/app/global_postgresql_backup.py",
                    ]
                )
            )
            # restore_global loads its stdlib engine relative to its own parent.
            (bootstrap / "scripts").mkdir()
            for filename in (
                "selective_postgresql_isolator.py",
                "restore_global_postgresql_backup.py",
            ):
                (bootstrap / "scripts" / filename).write_bytes(
                    (bootstrap / filename).read_bytes()
                )
            sys.path.insert(0, str(bootstrap / "scripts"))
            isolator = load_module(
                bootstrap / "scripts" / "selective_postgresql_isolator.py",
                "selective_postgresql_isolator",
            )
            if args.cleanup:
                cleanup_executors(args.run_id, args.attempt, args.sha)
                # The deterministic isolator context checks ownership for cleanup.
                cleanup = getattr(isolator, "cleanup_selective_postgres", None)
                if cleanup is None:
                    raise HandoffError("selective_isolator_cleanup_unavailable")
                cleanup(args.run_id, args.attempt)
                print('{"isolator_cleanup":"verified"}')
                return 0
            bundle = load_module(
                bootstrap / "selective_postgresql_bundle.py",
                "selective_postgresql_bundle",
            )
            archive = sys.stdin.buffer.read(MAX_BUNDLE + 1)
            if len(archive) > MAX_BUNDLE:
                raise HandoffError("selective_bundle_too_large")
            runtime = bundle.unpack_selective_bundle(
                ROOT, args.sha, archive, args.digest, bootstrap
            )
            image_id, db_id = runtime_identities(args.sha)
            directory_info = CONFIG.lstat()
            if (
                not stat.S_ISDIR(directory_info.st_mode)
                or directory_info.st_uid != 0
                or directory_info.st_gid != 0
                or stat.S_IMODE(directory_info.st_mode) != 0o700
            ):
                raise HandoffError("selective_handoff_configuration_invalid")
            for filename in (
                "repository",
                "restic-password",
                "rclone.conf",
                "selective-ledger-dsn",
            ):
                private_file(CONFIG / filename)
            preflight = run_executor(
                "preflight",
                runtime=runtime,
                image_id=image_id,
                db_id=db_id,
                operation_id=args.operation_id,
                run_id=args.run_id,
                attempt=args.attempt,
                sha=args.sha,
            )
            if preflight != {"binding": "verified"}:
                raise HandoffError("selective_preflight_invalid")
            with isolator.provision_selective_postgres(
                args.run_id,
                args.attempt,
                operation_id=args.operation_id,
            ):
                receipt = run_executor(
                    "execute",
                    runtime=runtime,
                    image_id=image_id,
                    db_id=db_id,
                    operation_id=args.operation_id,
                    run_id=args.run_id,
                    attempt=args.attempt,
                    sha=args.sha,
                    volume=f"pyp-tenant-pg-{args.run_id}-{args.attempt}",
                )
            print(
                json.dumps(
                    {**receipt, "isolator_cleanup": "verified"},
                    sort_keys=True,
                    separators=(",", ":"),
                )
            )
            return 0
    except KeyboardInterrupt:
        print("selective_handoff_cancelled", file=sys.stderr)
        return 130
    except Exception:  # noqa: BLE001 -- the host boundary must never leak DSNs or subprocess output.
        print("selective_handoff_failed", file=sys.stderr)
        return 1


if __name__ == "__main__":
    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(signum, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    raise SystemExit(main())
