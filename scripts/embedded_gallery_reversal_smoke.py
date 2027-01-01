"""Smoke de compatibilidade ORM em runner descartável, sem acesso ao host."""

import argparse
import json
import os
import platform
import re
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from scripts.embedded_gallery_promotion_inputs import ROLES, require
from scripts.embedded_gallery_release_bundle import FROM, TO

POSTGRES = "postgres:17-alpine"
SYNTHETIC_BASELINE = """
from sqlalchemy import text
from app.auth import Base, engine
Base.metadata.create_all(engine)
with engine.begin() as db:
    db.execute(text("CREATE TABLE alembic_version (version_num varchar(32) PRIMARY KEY)"))
    db.execute(text("INSERT INTO alembic_version VALUES ('20261213_0138')"))
"""
SCHEMA_CHECK = """
from sqlalchemy import select, text
from app.auth import AuthChallenge, ParentGallery, engine
with engine.connect() as db:
    assert db.scalar(text("SELECT version_num FROM alembic_version")) == "20261230_0139"
    db.execute(select(ParentGallery).limit(1)).all()
    db.execute(select(AuthChallenge).limit(1)).all()
"""


def docker(*args):
    return subprocess.run(["docker", *args], check=True, capture_output=True, timeout=90).stdout


def verify_runner(environment, architecture):
    require(environment.get("GITHUB_ACTIONS") == "true"
            and environment.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and architecture == "aarch64", "disposable_arm64_runner_required")


def require_image_id(identity):
    require(isinstance(identity, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", identity), "image_id")


def inspect_image(identity, run):
    [image] = json.loads(run("image", "inspect", identity))
    require(image["Id"] == identity and (image["Os"], image["Architecture"]) == ("linux", "arm64"),
            "image_identity")


def receive_reference(command, identity, *, timeout, run=docker, environment=None, architecture=None):
    """Receive one approved export. The caller owns SSH identity and image authorization."""
    verify_runner(os.environ if environment is None else environment,
                  platform.machine() if architecture is None else architecture)
    require_image_id(identity)
    local_images = run("image", "ls", "--all", "--no-trunc", "--quiet").decode().splitlines()
    require(identity not in local_images, "reference_image_already_present")

    with TemporaryDirectory(prefix="pyp-reference-") as directory:
        archive = Path(directory) / "image.tar.gz"
        try:
            with archive.open("xb") as output:
                subprocess.run(command, check=True, timeout=timeout, stdin=subprocess.DEVNULL,
                               stdout=output, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            raise RuntimeError("reference_transfer_failed") from None
        require(archive.stat().st_size > 0, "reference_transfer_empty")
        run("image", "load", "--quiet", "--input", str(archive))
        inspect_image(identity, run)


def verify_images(previous, migration, run):
    require(set(previous) == set(ROLES), "previous_roles")
    for identity in (*previous.values(), migration):
        require_image_id(identity)
        inspect_image(identity, run)


def smoke(previous, migration, *, run=docker, pause=time.sleep, environment=None, architecture=None):
    verify_runner(os.environ if environment is None else environment,
                  platform.machine() if architecture is None else architecture)
    verify_images(previous, migration, run)
    network = "pyp-embedded-reversal-" + uuid4().hex
    db = network + "-db"
    run("network", "create", "--internal", network)
    try:
        run("run", "-d", "--pull=never", "--name", db, "--network", network, "--network-alias", "db",
            "-e", "POSTGRES_HOST_AUTH_METHOD=trust", POSTGRES)
        for _attempt in range(40):
            try:
                run("exec", db, "pg_isready", "-h", "127.0.0.1", "-U", "postgres")
                break
            except subprocess.CalledProcessError:
                pause(1)
        else:
            raise RuntimeError("synthetic_database_unavailable")

        def probe(image, entrypoint, *args):
            run("run", "--rm", "--pull=never", "--network", network, "--entrypoint", entrypoint,
                "-e", "APP_ENV=development", "-e", "DATABASE_URL=postgresql+psycopg://postgres@db/postgres",
                image, *args)

        probe(previous["api"], "python", "-c", SYNTHETIC_BASELINE)
        probe(migration, "alembic", "upgrade", TO)
        probe(previous["api"], "python", "-c", "from app import main\n" + SCHEMA_CHECK)
        probe(previous["worker"], "python", "-c", "from app import worker\n" + SCHEMA_CHECK)
        probe(previous["web"], "node", "--check", "/app/server.js")
        probe(previous["proxy"], "nginx", "-v")
        return {"state": "orm_compatibility_smoke_passed", "schema": TO, "images": previous}
    finally:
        # These names were generated for this invocation only.
        try:
            run("rm", "-f", db)
        finally:
            run("network", "rm", network)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--candidate-images", type=Path)
    action.add_argument("--receive-role", choices=tuple(ROLES))
    parser.add_argument("transport", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    inputs = json.loads(args.inputs.read_bytes())
    require(inputs["schema_from"] == FROM and inputs["schema_to"] == TO, "schema_contract")
    try:
        if args.receive_role:
            require(args.transport[:2] == ["--", "ssh"], "reference_ssh_transport_required")
            require(set(inputs["previous_images"]) == set(ROLES), "previous_roles")
            identity = inputs["previous_images"][args.receive_role]
            receive_reference(args.transport[1:], identity, timeout=420)
            result = {"state": "reference_received", "role": args.receive_role, "image": identity}
        else:
            require(not args.transport, "unsupported_transport")
            candidate = json.loads(args.candidate_images.read_bytes())
            require(inputs["sha"] == candidate["sha"]
                    and inputs["bundle_fingerprint"] == candidate["bundle_fingerprint"], "candidate_binding")
            result = smoke(inputs["previous_images"], candidate["image_ids"]["migrate"])
    except subprocess.SubprocessError:
        raise SystemExit("synthetic_smoke_command_failed") from None
    print(json.dumps({**result, "inventory_fingerprint": inputs["inventory_fingerprint"]}, sort_keys=True))


if __name__ == "__main__":
    main()
