"""Prepare two wallet release images on the authenticated Oracle host."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import socket
import stat
import subprocess
import sys
import tempfile
import types
from copy import deepcopy
from pathlib import Path
from urllib.request import urlopen

PROJECT = Path("/opt/markina-gallery")
LOCK = Path("/var/lib/markina-gallery/deploy-state/production-release.lock")
ACTIVE = "d59ad96610cae503a5f6b9fc2ccca6ba903cdf71"
SOURCE_PROGRAM = "8b503845dc87a38600981905ef5ad6c4b2359bddd46617bb82d7faef58d63c5a"
SOURCE_CANDIDATE = "da38c89d2b5b1de408517bcbd5961b9c7585d2b05ba89d30912be2b561469992"
SOURCE = Path("/var/lib/markina-gallery/b1-maintenance") / (SOURCE_CANDIDATE + "-" + ACTIVE)
ROLES = ("api", "web")
DOCKER = ("/usr/bin/docker", "--host", "unix:///var/run/docker.sock")
MANAGED_LABELS = ("org.opencontainers.image.revision", "com.markina-gallery.build-target")
SCHEMA = "20261204_0134"


class StageError(ValueError):
    pass


def require(condition):
    if not condition:
        raise StageError("wallet_stage_evidence_invalid")


def command(*args, data=None, timeout=45, missing=False):
    result = subprocess.run(args, input=data, capture_output=True, timeout=timeout, check=False)
    if missing and result.returncode == 1 and b"No such image" in result.stderr:
        return b""
    require(result.returncode == 0)
    return result.stdout


def docker(*args, **kwargs):
    return command(*DOCKER, *args, **kwargs)


def git(*args):
    return command("/usr/bin/git", "-c", "safe.directory=" + str(PROJECT), "-C", str(PROJECT), *args)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def private_json(path):
    require(not any(part.is_symlink() for part in (path, *path.parents)))
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600 and 0 < info.st_size <= 5 * 1024 * 1024)
    return json.loads(path.read_bytes())


def image(ref, *, missing=False):
    raw = docker("image", "inspect", ref, missing=missing)
    if not raw:
        return None
    items = json.loads(raw)
    require(len(items) == 1)
    return items[0]


def endpoint_health():
    results = {}
    for label, url in (("local", "http://127.0.0.1:8080"), ("public", "https://markina.pickyourpic.com.br")):
        with urlopen(url + "/api/health", timeout=12) as response:
            require(response.status == 200)
            results[label] = response.status
    return results


def runtime(bridge, expected):
    containers = json.loads(docker("inspect", *(value["container_id"] for value in expected.values())))
    by_id = {item["Id"]: item for item in containers}
    require(len(by_id) == len(expected) == 10)
    items = {role: by_id[value["container_id"]] for role, value in expected.items()}
    require(bridge.adoption_runtime_binding(items) == expected)
    require(all(item["State"]["Running"] is True
                and item["State"]["Health"]["Status"] == "healthy" for item in items.values()))
    statement = b"BEGIN READ ONLY; SET LOCAL statement_timeout='5s'; SELECT version_num FROM alembic_version; ROLLBACK;"
    psql = 'exec psql -X -q -A -t -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
    require(docker("exec", "-i", items["db"]["Id"], "sh", "-c", psql, data=statement).decode().split() == [SCHEMA])
    return items


def prepare_service_model(bridge, role, original, old_image, candidate, target_sha):
    project = original["Config"]["Labels"]["com.docker.compose.project"]
    require(re.fullmatch(r"markina-gallery(?:-[a-z0-9-]+)?", project))
    baseline = bridge._adoption_document_fields(role, original, old_image, project=project)
    baseline["name"] = project
    replacement = bridge.replacement_document(role, baseline, original, candidate["Id"], target_sha)
    model = replacement["services"][role]
    model["stop_signal"] = original["Config"].get("StopSignal") or "SIGTERM"
    for key in MANAGED_LABELS:
        model["labels"][key] = candidate["Config"]["Labels"][key]
    prospective = deepcopy(original)
    prospective["Image"] = candidate["Id"]
    prospective["Config"]["Env"] = [key + "=" + value for key, value in model["environment"].items()]
    prospective["Config"]["Labels"].update(model["labels"])
    prospective["Config"]["StopSignal"] = model["stop_signal"]
    escaped = bridge._escape_compose(replacement)
    resolved = json.loads(docker("compose", "--env-file", "/dev/null", "-p", project,
                                 "--project-directory", str(PROJECT), "-f", "-", "config",
                                 "--format", "json", data=json.dumps(escaped).encode()))
    require(set(resolved["services"]) == {role} and resolved["name"] == replacement["name"]
            and resolved["services"][role].get("environment") == model["environment"])
    bridge._prove_service_model_fields(role, model, replacement, prospective, candidate)
    bridge._prove_service_model_fields(role, resolved["services"][role], resolved, prospective, candidate)
    return escaped, replacement, prospective


def prove_model(bridge, role, original, old_image, candidate, target_sha):
    escaped, _, _ = prepare_service_model(bridge, role, original, old_image, candidate, target_sha)
    return digest(escaped)


def validated_request(request, target_sha):
    require(isinstance(request, dict) and set(request) == {"evidence", "bundle", "descriptors"})
    evidence, bundle, descriptors = (request[key] for key in ("evidence", "bundle", "descriptors"))
    require(re.fullmatch(r"[0-9a-f]{64}", evidence["fingerprint"]))
    require(digest(evidence["plan"]) == evidence["fingerprint"])
    plan = evidence["plan"]
    require(plan["profile"] == "owner-wallet-api-web-0134-v1" and plan["schema"] == SCHEMA
            and plan["active_sha"] == ACTIVE and plan["target_sha"] == bundle["target_sha"] == target_sha
            and plan["bundle"]["bundle_sha256"] == bundle["source_bundle_sha256"]
            and set(plan["replace"]) == set(bundle["tags"]) == set(bundle["images"]) == set(descriptors) == set(ROLES)
            and len(plan["preserve"]) == 8 and not set(ROLES) & set(plan["preserve"])
            and re.fullmatch(r"[0-9a-f]{64}", bundle["archive_sha256"])
            and type(bundle["archive_size_bytes"]) is int and 0 < bundle["archive_size_bytes"] < 1024**3)
    for role in ROLES:
        require(re.fullmatch(r"sha256:[0-9a-f]{64}", descriptors[role])
                and re.fullmatch(r"sha256:[0-9a-f]{64}", bundle["images"][role])
                and bundle["images"][role] == plan["replace"][role]["candidate_image"]
                and bundle["tags"][role] == f"pyp-wallet-stage-{role}:{target_sha}")
    return plan, bundle, descriptors


def receive(stream, destination, bundle):
    checksum = hashlib.sha256()
    remaining = bundle["archive_size_bytes"]
    with destination.open("xb") as output:
        while remaining:
            chunk = stream.read(min(remaining, 1024 * 1024))
            require(bool(chunk))
            checksum.update(chunk)
            output.write(chunk)
            remaining -= len(chunk)
    require(not stream.read(1) and checksum.hexdigest() == bundle["archive_sha256"])


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--support-sha", required=True)
    parser.add_argument("--target-sha", required=True)
    parser.add_argument("--read-only", action="store_true")
    args = parser.parse_args()
    support_sha, target_sha = args.support_sha, args.target_sha
    phase = "request"
    try:
        require(os.geteuid() == os.getegid() == 0 and socket.gethostname().split(".")[0] == "clearbudget-vnic")
        os.umask(0o077)
        require(all(re.fullmatch(r"[0-9a-f]{40}", sha) for sha in (support_sha, target_sha))
                and target_sha != ACTIVE)
        read_only = args.read_only
        stream = sys.stdin.buffer
        request = json.loads(stream.readline(128 * 1024))
        plan, bundle, descriptors = validated_request(request, target_sha)
        phase = "source_and_bundle"
        require(git("ls-remote", "origin", "refs/heads/main").decode().split() == [support_sha, "refs/heads/main"])
        git("merge-base", "--is-ancestor", target_sha, support_sha)
        caller = types.ModuleType("pyp_wallet_stage_pinned")
        source = git("cat-file", "blob", ACTIVE + ":scripts/global_postgresql_publication_caller.py")
        exec(compile(source, "<pinned-publication-caller>", "exec"), caller.__dict__)  # noqa: S102
        require(not any(part.is_symlink() for part in (LOCK, *LOCK.parents)))
        lock_info = LOCK.lstat()
        require(stat.S_ISREG(lock_info.st_mode) and stat.S_IMODE(lock_info.st_mode) == 0o600
                and lock_info.st_nlink == 1)
        with tempfile.TemporaryDirectory(prefix="pyp-owner-wallet-stage-", dir="/var/tmp") as temp:
            archive = Path(temp) / "images.tar.gz"
            if read_only:
                require(not stream.read(1))
            else:
                receive(stream, archive, bundle)
            with LOCK.open("rb") as lock, caller.pinned_scripts(ACTIVE):
                from scripts import production_app_compose_bridge as bridge
                from scripts.global_postgresql_host_observation import (
                    lifecycle_configuration,
                )

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                held, named = os.fstat(lock.fileno()), LOCK.lstat()
                require((held.st_dev, held.st_ino) == (lock_info.st_dev, lock_info.st_ino)
                        == (named.st_dev, named.st_ino))
                require(git("ls-remote", "origin", "refs/heads/main").decode().split()
                        == [support_sha, "refs/heads/main"])
                directory = SOURCE / ("post-b1-ui-" + SOURCE_PROGRAM)
                old = private_json(directory / "program.json")
                source_journal = private_json(directory / "journal.json")
                require(digest(old) == SOURCE_PROGRAM and source_journal["fingerprint"] == SOURCE_PROGRAM
                        and source_journal["phase"] == "published_verified"
                        and source_journal["sha"] == ACTIVE and source_journal["schema_revision"] == SCHEMA
                        and str(source_journal["publication_run_id"]) == plan["source_publication_run"])
                expected = {role: record["binding"] for role, record in source_journal["services"].items()}
                expected.update(source_journal["facials_resumed"])
                expected["proxy"] = source_journal["proxy"]
                for role in ("db", "redis"):
                    cid = plan["preserve"][role]["container_id"]
                    expected[role] = source_journal["final_peers"][cid]
                require(expected == plan["preserve"] | {role: plan["replace"][role]["original"] for role in ROLES})
                items = runtime(bridge, expected)
                require(all(lifecycle_configuration(items[role]) == plan["replace"][role]["original_lifecycle"]
                            for role in ROLES))
                endpoint_health()
                latest = {role: image(f"markina-gallery-{role}:latest", missing=True) for role in ROLES}
                previous = {role: image(bundle["tags"][role], missing=True) for role in ROLES}
                require(all(item is None for item in previous.values()))
                phase = "load_isolated_tags"
                if not read_only:
                    docker("image", "load", "--input", str(archive), timeout=240)
                phase = "prove_models"
                modeled, identities = {}, {}
                for role in ROLES:
                    old_image = image(items[role]["Image"])
                    if read_only:
                        candidate = deepcopy(old_image)
                        candidate.update(Id=bundle["images"][role], RepoTags=[bundle["tags"][role]])
                        candidate["Config"]["Labels"].update(dict(zip(MANAGED_LABELS, (target_sha, role), strict=True)))
                    else:
                        candidate = image(bundle["tags"][role])
                    require(candidate["Id"] in {bundle["images"][role], descriptors[role]}
                            and (candidate["Os"], candidate["Architecture"]) == ("linux", "arm64")
                            and set(candidate["RepoTags"]) == {bundle["tags"][role]}
                            and candidate["Config"]["Labels"][MANAGED_LABELS[0]] == target_sha
                            and candidate["Config"]["Labels"][MANAGED_LABELS[1]] == role)
                    modeled[role] = prove_model(bridge, role, items[role], old_image, candidate, target_sha)
                    identities[role] = candidate["Id"]
                phase = "postcheck"
                require({role: image(f"markina-gallery-{role}:latest", missing=True) for role in ROLES} == latest)
                after = runtime(bridge, expected)
                require(all(items[role]["State"]["StartedAt"] == after[role]["State"]["StartedAt"] for role in items))
                http = endpoint_health()
        require(not Path(temp).exists())
        status = "prospective_models_verified" if read_only else "staged_models_verified"
        receipt = {"status": status, "schema": SCHEMA, "target_sha": target_sha,
                   "evidence_fingerprint": request["evidence"]["fingerprint"], "archive_sha256": bundle["archive_sha256"],
                   "images": identities, "tags": bundle["tags"], "model_digests": modeled,
                   "services_preserved": len(after), "http": http, "temporary_archive_removed": True}
    except Exception as error:  # noqa: BLE001 - do not expose private host metadata or command output
        print(json.dumps({"status": "refused", "phase": phase, "error_type": type(error).__name__}))
        return 1
    print(json.dumps(receipt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
