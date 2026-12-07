"""Backup and expansion commands bound to known images and the PostgreSQL namespace."""

from __future__ import annotations

import hashlib
import json
import stat
from urllib.parse import unquote, urlsplit, urlunsplit

from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_publication_executor import BACKUP_CODE, CONFIG_ROOT
from scripts.login_photo_release_inventory import (
    INITIAL_SCHEMA,
    TARGET_SCHEMA,
    require,
    schema_revision,
)
from scripts.owner_wallet_release_docker import create_container
from scripts.owner_wallet_release_stage import docker, image
from scripts.web_only_release_contract import HEX, IMAGE, digest

MARKER = "io.pickyourpic.login-photo.0135"
BACKUP_WORKER = "/markina-gallery-worker-1"
APPLY_CODE = """import json,os,sys
os.environ['DATABASE_URL']=json.load(sys.stdin)['database_url']
from app.login_photo_release_migration import main
sys.exit(main(['apply-0135']))
"""


def backup_config_digest():
    directory = CONFIG_ROOT.lstat()
    require(not any(path.is_symlink() for path in (CONFIG_ROOT, *CONFIG_ROOT.parents))
            and stat.S_ISDIR(directory.st_mode) and directory.st_uid == 0
            and stat.S_IMODE(directory.st_mode) == 0o700, "backup_configuration_invalid")
    files = {}
    for name in ("repository", "restic-password", "rclone.conf"):
        path = CONFIG_ROOT / name
        metadata = path.lstat()
        require(stat.S_ISREG(metadata.st_mode) and metadata.st_uid == 0 and metadata.st_nlink == 1
                and stat.S_IMODE(metadata.st_mode) == 0o600 and 0 < metadata.st_size <= 1024 ** 2,
                "backup_configuration_invalid")
        files[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest(files)


def backup_source(items):
    workers = [item for item in items.values() if item["Name"] == BACKUP_WORKER]
    require(len(workers) == 1, "backup_worker_missing")
    worker = workers[0]
    labels = worker["Config"]["Labels"]
    require(labels.get("com.docker.compose.project") == "markina-gallery"
            and labels.get("com.docker.compose.service") == "worker"
            and worker["State"]["Running"] is True and IMAGE.fullmatch(worker["Image"]),
            "backup_worker_unproven")
    metadata = image(worker["Image"])
    require(metadata["Id"] == worker["Image"] and metadata["Architecture"] == "arm64"
            and metadata["Os"] == "linux" and not metadata["Config"].get("Volumes")
            and metadata["Config"]["Labels"].get("com.markina-gallery.build-target") == "backup-worker",
            "backup_image_unproven")
    return {"id": worker["Id"], "image": worker["Image"], "configuration": backup_config_digest()}


def database_input(api, db):
    env = bridge.environment_map(api["Config"]["Env"])
    target = urlsplit(env["DATABASE_URL"])
    db_env = bridge.environment_map(db["Config"]["Env"])
    api_networks = api["NetworkSettings"]["Networks"]
    db_networks = db["NetworkSettings"]["Networks"]
    names = {db["Name"].lstrip("/")}
    shared_networks = set(api_networks) & set(db_networks)
    for network in shared_networks:
        endpoint = db_networks[network]
        names.update(endpoint.get("Aliases") or [])
        names.add(endpoint.get("IPAddress"))
    require(shared_networks and target.scheme in {"postgresql", "postgresql+psycopg"}
            and target.hostname in names and target.port in (None, 5432)
            and target.username and target.password is not None and not target.query and not target.fragment
            and unquote(target.path[1:]) == db_env["POSTGRES_DB"], "database_binding_invalid")
    authority = target.netloc.rsplit("@", 1)[0] + "@127.0.0.1:5432"
    url = urlunsplit((target.scheme, authority, target.path, "", ""))
    return json.dumps({"database_url": url}).encode()


def command_body(kind, image_id, database_id, fingerprint):
    require(kind in {"backup", "migration"} and IMAGE.fullmatch(image_id)
            and HEX.fullmatch(database_id) and HEX.fullmatch(fingerprint), "oneoff_identity_invalid")
    backup = kind == "backup"
    memory = (2 if backup else 1) * 1024 ** 3
    host = {"NetworkMode": "container:" + database_id, "ReadonlyRootfs": True,
            "Privileged": False, "CapDrop": ["ALL"], "SecurityOpt": ["no-new-privileges"],
            "Memory": memory, "MemorySwap": memory, "NanoCpus": 1000000000, "PidsLimit": 128,
            "RestartPolicy": {"Name": "no", "MaximumRetryCount": 0},
            "Tmpfs": {"/tmp": "rw,noexec,nosuid,size=512m" if backup else "rw,noexec,nosuid,size=64m"}}
    if backup:
        host["Mounts"] = [{"Type": "bind", "Source": str(CONFIG_ROOT), "Target": "/run/pyp-backup",
                           "ReadOnly": True, "BindOptions": {"Propagation": "rprivate"}}]
    return {"Image": image_id, "Entrypoint": ["python"], "Cmd": ["-B", "-c", BACKUP_CODE if backup else APPLY_CODE],
            "User": "0:0", "WorkingDir": "/app", "Env": ["APP_ENV=production", "HOME=/tmp"],
            "Healthcheck": {"Test": ["NONE"]}, "Labels": {MARKER: fingerprint, MARKER + ".kind": kind},
            "OpenStdin": True, "AttachStdin": True, "StdinOnce": True, "AttachStdout": True,
            "AttachStderr": True, "HostConfig": host}


def owned(inspect, cid, name, body):
    item = inspect(cid)
    config, host = item["Config"], item["HostConfig"]
    require(item["Name"] == "/" + name and item["Image"] == body["Image"]
            and all(config["Labels"].get(key) == value for key, value in body["Labels"].items())
            and all(config[key] == body[key] for key in ("Entrypoint", "Cmd", "User", "WorkingDir", "Healthcheck"))
            and all(host[key] == body["HostConfig"][key] for key in (
                "NetworkMode", "ReadonlyRootfs", "Privileged", "Memory", "MemorySwap", "NanoCpus",
                "PidsLimit", "RestartPolicy", "Tmpfs", "CapDrop"))
            and host.get("SecurityOpt") in (["no-new-privileges"], ["no-new-privileges:true"])
            and not host.get("PortBindings") and not host.get("Binds") and item["RestartCount"] == 0
            and not item["State"].get("OOMKilled"), "oneoff_drift")
    mounts = item.get("Mounts", [])
    if body["HostConfig"].get("Mounts"):
        require(len(mounts) == 1 and mounts[0]["Source"] == str(CONFIG_ROOT)
                and mounts[0]["Destination"] == "/run/pyp-backup" and mounts[0]["RW"] is False, "backup_mount_drift")
    else:
        require(not mounts, "migration_mount_invalid")
    return item["State"]


def run_oneoff(kind, image_id, private, db, journal, effects, host):
    name = f"pyp-login-photo-{kind}-" + journal.fingerprint[:16]
    body = command_body(kind, image_id, db["Id"], journal.fingerprint)
    host._assert_locked()
    effects._no_container(name)
    journal.record(kind + "_create_attempted", name)
    cid = create_container(name, body)
    journal.record(kind + "_identified", cid)
    require(owned(effects.inspect, cid, name, body)["Status"] == "created", "oneoff_state_invalid")
    host._assert_locked()
    journal.record(kind + "_start_attempted", cid)
    output = docker("start", "--attach", "--interactive", cid, data=private,
                    timeout=1800 if kind == "backup" else 90)
    state = owned(effects.inspect, cid, name, body)
    require(state["Status"] == "exited" and not state["Running"] and state["ExitCode"] == 0, "oneoff_failed")
    if kind == "backup":
        result = json.loads(output)
        require(set(result) == {"snapshot_id", "archive_sha256", "archive_size_bytes", "validated_at"}
                and all(HEX.fullmatch(result[key]) for key in ("snapshot_id", "archive_sha256"))
                and type(result["archive_size_bytes"]) is int and result["archive_size_bytes"] > 0
                and isinstance(result["validated_at"], str) and result["validated_at"]
                and schema_revision(db) == INITIAL_SCHEMA, "backup_unverified")
    else:
        require(output.decode().strip() == "schema_revision=" + TARGET_SCHEMA
                and schema_revision(db) == TARGET_SCHEMA, "migration_unverified")
        result = {"schema": TARGET_SCHEMA}
    journal.record(kind + "_verified", result)
    host._assert_locked()
    journal.record(kind + "_cleanup_attempted", cid)
    docker("rm", cid)
    journal.record(kind + "_cleaned", cid)
    return result
