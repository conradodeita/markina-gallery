"""Executor B1 protegido. Preparação privada não executa publicação."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit, urlunsplit

from scripts import global_postgresql_writer_models as private_files
from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_backup_release import verify_imported_bundle_images
from scripts.global_postgresql_host_drain import HostDrain
from scripts.global_postgresql_host_observation import (
    PSQL_SCRIPT,
    lifecycle_configuration,
)
from scripts.global_postgresql_maintenance_executor import (
    ROOT_TARGET,
    MaintenanceExecutor,
    _binding,
)
from scripts.global_postgresql_publication_models import (
    MANAGED_LABELS,
    TARGETS,
    publication_environment,
)
from scripts.global_postgresql_publication_program import (
    FACIALS,
    FLAGS,
    SCHEMA_FINAL,
    SCHEMA_START,
    PublicationProgram,
    PublicationProgramError,
    require,
)
from scripts.nginx_compose_provenance import UnixDocker

CONFIG_ROOT = Path("/etc/pyp-global-postgresql-backup")
SCHEMA_SQL = """BEGIN READ ONLY;
SET LOCAL statement_timeout='5s';
SELECT coalesce(json_agg(version_num ORDER BY version_num),'[]'::json) FROM alembic_version;
ROLLBACK;
"""
BACKUP_CODE = """import json,pathlib,sys
from app import global_postgresql_backup as engine
root=pathlib.Path('/run/pyp-backup')
config=engine.GlobalPostgreSQLBackupConfig((root/'repository').read_text().strip(),
    root/'restic-password',root/'rclone.conf',pathlib.Path('/app'))
private=json.load(sys.stdin)
receipt=engine.create_global_postgresql_backup(private['database_url'],config)
if not receipt.verified: raise RuntimeError('backup_unverified')
environment=engine._command_environment(config.restic_password_file,config.rclone_config_file,pgpass_file=None)[1]
manifest=engine._parse_validation_manifest(engine._run_rclone_manifest_command(
    config=config,restic_environment=environment,command='cat'))
inventory=engine._restic_snapshot_inventory(config=config,restic_environment=environment)
latest=[item for item in inventory if item.created_at==max(item.created_at for item in inventory)]
if (len(latest)!=1 or latest[0].snapshot_id!=receipt.snapshot_id
    or any(item.tags!=(engine.SNAPSHOT_TAG,) for item in inventory)
    or manifest['snapshot_id']!=receipt.snapshot_id or manifest['archive_size_bytes']!=receipt.dump_size_bytes):
    raise RuntimeError('backup_checkpoint_mismatch')
print(json.dumps({key:manifest[key] for key in ('snapshot_id','archive_size_bytes','archive_sha256','validated_at')}))
"""


class PublicationExecutor:
    """Trusted caller owns real CI/environment/evidence authentication.

    Every phase consumes the staged fingerprint and journal. Evidence hashes
    are not authentication, and no callback defaults to success.
    """

    schema_start = SCHEMA_START
    schema_final = SCHEMA_FINAL
    program_type = PublicationProgram
    directory_prefix = "publication-"
    resource_prefix = "pyp-b1-"
    label_prefix = "io.pickyourpic.b1"
    migration_command = ("-B", "-m", "app.global_postgresql_backup_release_migration", "apply-backup-chain")

    def __init__(self, program, maintenance, drain, receipt):
        require(type(program) is self.program_type and isinstance(maintenance, MaintenanceExecutor)
                and isinstance(drain, HostDrain)
                and program.payload["maintenance"] == maintenance.fingerprint
                and program.payload["drain"] == drain.fingerprint
                and drain._maintenance is maintenance
                and program.payload["sha"] == maintenance._plan["sha"] == receipt.target_sha
                and program.payload["bundle_sha256"] == receipt.bundle_sha256)
        self._expansion_source = program.expansion_source
        self._program, self._maintenance, self._drain, self._receipt = program, maintenance, drain, receipt
        # Independently prepared objects must refer to the same inventory,
        # not merely carry each other's fingerprints in otherwise valid JSON.
        plan = program.payload
        for role, expected in drain._observer._plan.items():
            binding = {key: expected[key] for key in ("container_id", "image_id", "configuration")}
            require(maintenance._plan["peers"].get(expected["container_id"]) == binding)
            if role != "db":
                source = plan["sources"][role] if role in TARGETS else plan["facials"][role]
                require(bridge.adoption_runtime_binding({role: source["item"]})[role] == binding)
        for source in plan["sources"].values():
            require(maintenance._plan["peers"].get(source["item"]["Id"]) == source["binding"])
        self.directory = maintenance.directory / (self.directory_prefix + program.fingerprint)

    def __repr__(self):
        return "PublicationExecutor(private_program=True)"

    def _inspect(self, cid):
        items = json.loads(self._maintenance._docker(["inspect", cid]))
        require(isinstance(items, list) and len(items) == 1 and items[0]["Id"] == cid)
        return items[0]

    def _initial_sources(self):
        plan = self._program.payload
        for role in [*TARGETS, *sorted(FACIALS)]:
            source = plan["sources"][role] if role in TARGETS else plan["facials"][role]
            expected = source["item"]
            item = self._inspect(expected["Id"])
            require(bridge.adoption_runtime_binding({role: item}) == bridge.adoption_runtime_binding({role: expected})
                    and item["Name"] == expected["Name"] and item["RestartCount"] == expected["RestartCount"])
            state = item["State"]
            require(state.get("Running") is True and state.get("Status") == "running"
                    and state.get("Paused") is False and state.get("Restarting") is False
                    and state.get("OOMKilled") is False and state.get("Health", {}).get("Status") == "healthy")

    def stage(self, *, approval):
        maintenance, plan = self._maintenance, self._program.payload
        with maintenance._guard("prepare-publication", approval,
                                authorization_fingerprint=self._program.fingerprint):
            maintenance._load()
            require(maintenance.phase == "prepared")
            maintenance._collect()  # all peers unchanged before stage
            self._initial_sources()
            inspections = {target: json.loads(maintenance._docker(["image", "inspect", image]))
                           for target, image in plan["images"].items()}
            verify_imported_bundle_images(self._receipt, inspections)
            require(self._schema() == plan["schema_start"]
                    and self._config_fingerprint() == plan["backup_config_fingerprint"])
            context = self._drain.private_context
            require(bridge.digest(context) == plan["drain"] == self._drain.fingerprint)
            if self._expansion_source is None:
                for kind in ("backup", "migrate"):
                    self._oneoff_body(kind)  # reject unsupported environment before maintenance
            else:
                self._prior_backup()
            for role in TARGETS:
                self._service_request(role)
            stage = maintenance.directory / ("." + self.directory_prefix + "staging-" + uuid.uuid4().hex)
            stage.mkdir(mode=0o700)
            private_files._private_directory(stage)
            bridge._write_private_file(stage / "program.json", json.dumps(plan, sort_keys=True).encode())
            bridge._write_private_file(stage / "drain.json", json.dumps(context, sort_keys=True).encode())
            bridge._write_private_file(stage / "journal.json", json.dumps({
                "phase": "prepared", "fingerprint": self._program.fingerprint, "sha": plan["sha"],
                "attempts": [], "migration_authorized": False,
            }, sort_keys=True).encode())
            self._initial_sources()
            maintenance._collect()
            private_files._sync_directory(stage)
            private_files._publish_no_replace(stage, self.directory)
            private_files._sync_directory(maintenance.directory)
            return {"phase": "prepared", "fingerprint": self._program.fingerprint,
                    "sha": plan["sha"], "services_modified": False, "migration_authorized": False}

    def _load(self):
        private_files._private_directory(self.directory)
        plan = json.loads(self._maintenance._read(self.directory / "program.json"))
        journal = json.loads(self._maintenance._read(self.directory / "journal.json"))
        require(plan == self._program.payload and journal["fingerprint"] == self._program.fingerprint
                and journal["sha"] == plan["sha"])
        return plan, journal

    def _record(self, phase, **values):
        self._maintenance._check_lock()
        _plan, journal = self._load()
        journal.update(phase=phase, **values)
        temporary = self.directory / (".journal-" + uuid.uuid4().hex)
        bridge._write_private_file(temporary, json.dumps(journal, sort_keys=True).encode())
        os.replace(temporary, self.directory / "journal.json")
        private_files._sync_directory(self.directory)
        return journal

    def _attempt(self, phase, callback, *, evidence):
        _, journal = self._load()
        attempts = journal["attempts"]
        attempts.append({"phase": phase, **evidence})
        self._record(phase, attempts=attempts)
        return callback()

    def _schema(self):
        observer, maintenance = self._drain._observer, self._maintenance
        expected = observer._plan["db"]
        item = self._inspect(expected["container_id"])
        require(bridge.adoption_runtime_binding({"db": item})["db"] ==
                {key: expected[key] for key in ("container_id", "image_id", "configuration")}
                and item["State"].get("Running") is True and item["State"].get("Health", {}).get("Status") == "healthy")
        heads = json.loads(maintenance._docker(["exec", "-i", item["Id"], "sh", "-c", PSQL_SCRIPT],
                                             input_text=SCHEMA_SQL, timeout=15))
        require(isinstance(heads, list) and len(heads) == 1 and isinstance(heads[0], str)
                and re.fullmatch(r"[0-9]{8}_[0-9]{4}", heads[0]))
        return heads[0]

    def _create(self, name, body):
        maintenance = self._maintenance
        maintenance._check_lock()
        version = maintenance._docker(["version", "--format", "{{.Server.APIVersion}}"] ).strip()
        require(re.fullmatch(r"1\.[0-9]+", version))
        connection = UnixDocker("localhost", timeout=45)
        try:
            connection.request("POST", "/v" + version + "/containers/create?name=" + quote(name, safe=""),
                               body=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            response = connection.getresponse()
            raw = response.read(65537)
            require(response.status == 201 and len(raw) <= 65536)
            result = json.loads(raw)
            require(not result.get("Warnings") and isinstance(result.get("Id"), str)
                    and re.fullmatch(r"[a-f0-9]{64}", result["Id"]))
            return result["Id"]
        finally:
            connection.close()

    def _oneoff_body(self, kind):
        require(kind in {"backup", "migrate"})
        plan = self._program.payload
        observer = self._drain._observer
        target = "backup-worker" if kind == "backup" else "migrate"
        metadata = json.loads(self._maintenance._docker(["image", "inspect", plan["images"][target]]))[0]
        require(not metadata["Config"].get("Volumes"))
        api_env = bridge.environment_map(plan["sources"]["api"]["item"]["Config"].get("Env") or [])
        # One-shots need DB identity only; payment/SMTP/OAuth credentials remain
        # confined to their existing application service configuration.
        env = {**bridge.environment_map(metadata["Config"].get("Env") or []),
               "DATABASE_URL": api_env["DATABASE_URL"], "APP_ENV": "production",
               "HOME": "/tmp", "PYTHONDONTWRITEBYTECODE": "1"}
        # The existing, reviewed API identity is preserved; only the route is
        # loopback inside the exact DB network namespace, never another host DB.
        database = urlsplit(env["DATABASE_URL"])
        require(database.scheme in {"postgresql", "postgresql+psycopg"} and database.hostname
                and database.username and database.password is not None and database.port in (None, 5432)
                and "@" in database.netloc and not database.fragment)
        db = self._inspect(observer._plan["db"]["container_id"])
        db_env = bridge.environment_map(db["Config"].get("Env") or [])
        names = {db["Name"].lstrip("/")}
        for endpoint in db["NetworkSettings"]["Networks"].values():
            names.update(endpoint.get("Aliases") or [])
            if endpoint.get("IPAddress"): names.add(endpoint["IPAddress"])
        require(database.hostname in names and unquote(database.path.removeprefix("/")) == db_env["POSTGRES_DB"])
        env["DATABASE_URL"] = urlunsplit((database.scheme, database.netloc.rsplit("@", 1)[0] + "@127.0.0.1:5432",
                                          database.path, database.query, ""))
        memory = (2 if kind == "backup" else 1) * 1024**3
        body = {"Image": plan["images"][target], "Entrypoint": ["python"], "User": "0:0",
                "WorkingDir": "/app", "Env": [key + "=" + value for key, value in env.items()],
                "Labels": {self.label_prefix + ".oneoff": self._program.fingerprint, self.label_prefix + ".kind": kind},
                "Healthcheck": {"Test": ["NONE"]}, "AttachStdout": True, "AttachStderr": True,
                "HostConfig": {"NetworkMode": "container:" + observer._plan["db"]["container_id"],
                    "ReadonlyRootfs": True, "Privileged": False, "CapDrop": ["ALL"],
                    "SecurityOpt": ["no-new-privileges"], "Memory": memory, "MemorySwap": memory,
                    "NanoCpus": 1000000000, "PidsLimit": 128, "RestartPolicy": {"Name": "no", "MaximumRetryCount": 0},
                    "Tmpfs": {"/tmp": "rw,noexec,nosuid,size=512m" if kind == "backup" else "rw,noexec,nosuid,size=64m"}}}
        if kind == "backup":
            body.update(Cmd=["-B", "-c", BACKUP_CODE], OpenStdin=True, AttachStdin=True, StdinOnce=True)
            body["HostConfig"]["Mounts"] = [{"Type": "bind", "Source": str(CONFIG_ROOT),
                "Target": "/run/pyp-backup", "ReadOnly": True, "BindOptions": {"Propagation": "rprivate"}}]
            return body, json.dumps({"database_url": env["DATABASE_URL"]})
        body["Cmd"] = list(self.migration_command)
        return body, None

    def _owned_oneoff(self, cid, kind, name):
        item = self._inspect(cid)
        plan = self._program.payload
        target = "backup-worker" if kind == "backup" else "migrate"
        labels, host = item["Config"]["Labels"], item["HostConfig"]
        require(item["Name"] == "/" + name and item["Image"] == plan["images"][target]
                and labels.get(self.label_prefix + ".oneoff") == self._program.fingerprint
                and labels.get(self.label_prefix + ".kind") == kind
                and host["NetworkMode"] == "container:" + self._drain._observer._plan["db"]["container_id"]
                and host["ReadonlyRootfs"] is True and not host.get("Privileged")
                and host["RestartPolicy"] == {"Name": "no", "MaximumRetryCount": 0}
                and not host.get("PortBindings") and host["CapDrop"] == ["ALL"]
                and host["SecurityOpt"] in (["no-new-privileges"], ["no-new-privileges:true"])
                and item["RestartCount"] == 0 and not item["State"].get("OOMKilled"))
        expected, _ = self._oneoff_body(kind)
        require(all(host.get(key) == expected["HostConfig"][key] for key in ("Memory", "MemorySwap", "NanoCpus", "PidsLimit")))
        require(item["Config"]["Entrypoint"] == expected["Entrypoint"]
                and item["Config"]["Cmd"] == expected["Cmd"] and item["Config"]["User"] == "0:0"
                and item["Config"]["WorkingDir"] == expected["WorkingDir"]
                and bridge.environment_map(item["Config"]["Env"]) == bridge.environment_map(expected["Env"])
                and item["Config"]["Healthcheck"] == expected["Healthcheck"]
                and host.get("Tmpfs") == expected["HostConfig"]["Tmpfs"])
        mounts = item.get("Mounts") or []
        if kind == "backup":
            require(len(mounts) == 1 and mounts[0]["Type"] == "bind"
                    and mounts[0]["Source"] == str(CONFIG_ROOT) and mounts[0]["Destination"] == "/run/pyp-backup"
                    and mounts[0]["RW"] is False)
        else:
            require(not mounts)
        return item

    def _oneoff(self, kind, *, timeout_seconds):
        name = self.resource_prefix + kind + "-" + self._program.fingerprint[:20]
        body, private_input = self._oneoff_body(kind)
        cid = self._attempt(kind + "_create_attempted", lambda: self._create(name, body), evidence={"name": name})
        item = self._owned_oneoff(cid, kind, name)
        require(item["State"]["Status"] == "created" and not item["State"]["Running"])
        args = ["start", "--attach", *(["--interactive"] if kind == "backup" else []), cid]
        output = self._attempt(kind + "_start_attempted",
            lambda: self._maintenance._docker(args, input_text=private_input, timeout=timeout_seconds),
            evidence={"container_id": cid, "name": name})
        item = self._owned_oneoff(cid, kind, name)
        require(not item["State"]["Running"] and item["State"]["Status"] == "exited" and item["State"]["ExitCode"] == 0)
        return cid, name, output

    def _cleanup_oneoff(self, cid, kind, name):
        item = self._owned_oneoff(cid, kind, name)
        require(not item["State"]["Running"] and item["State"]["Status"] == "exited" and item["State"]["ExitCode"] == 0)
        self._attempt(kind + "_cleanup_attempted", lambda: self._maintenance._docker(["rm", cid]),
                      evidence={"container_id": cid})
        require(not self._maintenance._docker(["container", "ls", "--all", "--quiet", "--no-trunc",
                                               "--filter", "id=" + cid]).strip())

    def _config_fingerprint(self):
        private_files._private_directory(CONFIG_ROOT)
        files = {}
        for name, limit in (("repository", 1024), ("restic-password", 4096), ("rclone.conf", 131072)):
            value = self._maintenance._read(CONFIG_ROOT / name)
            require(0 < len(value) <= limit)
            files[name] = hashlib.sha256(value).hexdigest()
        return bridge.digest(files)

    def _backup(self, *, timeout_seconds):
        plan, journal = self._load()
        require(journal["phase"] == "quiescence_verified" and self._schema() == self.schema_start
                and self._config_fingerprint() == plan["backup_config_fingerprint"])
        started = datetime.now(timezone.utc)
        cid, name, output = self._oneoff("backup", timeout_seconds=timeout_seconds)
        result = json.loads(output)
        require(set(result) == {"snapshot_id", "archive_size_bytes", "archive_sha256", "validated_at"}
                and all(isinstance(result[key], str) and re.fullmatch(r"[a-f0-9]{64}", result[key])
                        for key in ("snapshot_id", "archive_sha256"))
                and type(result["archive_size_bytes"]) is int and result["archive_size_bytes"] > 0)
        timestamp = result["validated_at"]
        require(isinstance(timestamp, str))
        instant = datetime.fromisoformat(timestamp[:-1] + "+00:00" if timestamp.endswith("Z") else timestamp)
        require(instant.tzinfo is not None and started <= instant <= datetime.now(timezone.utc)
                and self._config_fingerprint() == plan["backup_config_fingerprint"])
        self._cleanup_oneoff(cid, "backup", name)
        return self._record("backup_verified", backup=result)

    def _migrate(self, *, timeout_seconds):
        _, journal = self._load()
        require(journal["phase"] == "backup_verified" and self._schema() == self.schema_start)
        counts = self._drain._observer.database_counts()
        require(all(type(counts[key]) is int and counts[key] == 0
                    for key in ("queued_or_processing", "open_transactions", "other_client_sessions")))
        cid, name, _ = self._oneoff("migrate", timeout_seconds=timeout_seconds)
        require(self._schema() == self.schema_final)
        self._cleanup_oneoff(cid, "migrate", name)
        return self._record("schema_expanded", schema_revision=self.schema_final)

    def _service_request(self, role):
        """Build Engine input from the proven model and pinned original only."""
        plan = self._program.payload
        require(role in TARGETS)
        source = plan["sources"][role]
        original = source["item"]
        document = bridge._decode_compose_literals(source["model"])
        model = document["services"][role]
        image = json.loads(self._maintenance._docker(["image", "inspect", model["image"]]))[0]
        require(model["image"] == plan["images"][TARGETS[role]] == image["Id"]
                and image["Config"]["Labels"]["org.opencontainers.image.revision"] == plan["sha"])
        body = deepcopy(original["Config"])
        env, unset = publication_environment(role, model, original)
        body.update(Image=model["image"], Env=[key + "=" + value for key, value in env.items()] + sorted(unset),
                    Hostname=model.get("hostname", ""), StopSignal=model["stop_signal"])
        for label in MANAGED_LABELS:
            body["Labels"][label] = model["labels"][label]
        prospective = deepcopy(original)
        prospective["Image"] = body["Image"]
        prospective["Config"] = {**deepcopy(body), "Hostname": model.get("hostname", original["Id"][:12])}
        prospective["Config"]["Env"] = [key + "=" + value for key, value in env.items()]
        resolved = json.loads(self._maintenance._docker([
            "compose", "--env-file", "/dev/null", "-p", document["name"], "--project-directory", "/opt/markina-gallery", "-f", "-",
            "config", "--format", "json"], input_text=json.dumps(source["model"])))
        require(set(resolved["services"]) == {role} and resolved["name"] == document["name"])
        bridge._prove_service_model_fields(role, model, document, prospective, image, unset_environment=unset)
        require(resolved["services"][role].get("environment") == model["environment"])
        bridge._prove_service_model_fields(role, resolved["services"][role], resolved, prospective, image,
                                          unset_environment=unset)
        endpoints = {}
        for alias, options in model["networks"].items():
            name = document["networks"][alias]["name"]
            expected = original["NetworkSettings"]["Networks"][name]["NetworkID"]
            observed = json.loads(self._maintenance._docker(["network", "inspect", name]))
            require(len(observed) == 1 and observed[0]["Id"] == expected and observed[0]["Name"] == name)
            endpoints[name] = {"NetworkID": expected, "Aliases": deepcopy(options.get("aliases") or [])}
            if options.get("gw_priority"):
                endpoints[name]["GwPriority"] = options["gw_priority"]
        body["HostConfig"] = deepcopy(original["HostConfig"])
        body["NetworkingConfig"] = {"EndpointsConfig": endpoints}
        return source["name"], body

    def _original(self, role, *, retained, running):
        plan = self._program.payload
        source = plan["sources"][role] if role in TARGETS else plan["facials"][role]
        original = source["item"]
        item = self._inspect(original["Id"])
        expected_name = source["retained_name"] if retained else original["Name"].lstrip("/")
        require(item["Image"] == original["Image"] and item["Name"] == "/" + expected_name
                and lifecycle_configuration(item) == source["lifecycle"]
                and item["RestartCount"] == original["RestartCount"])
        state = item["State"]
        require(state.get("Running") is running and state.get("Status") == ("running" if running else "exited")
                and state.get("Paused") is False and state.get("Restarting") is False
                and state.get("OOMKilled") is False)
        for name, endpoint in item["NetworkSettings"]["Networks"].items():
            expected = original["NetworkSettings"]["Networks"][name]["NetworkID"]
            require(endpoint["NetworkID"] == expected or (not running and endpoint["NetworkID"] == ""))
        if running:
            require(state.get("Health", {}).get("Status") == "healthy")
        else:
            codes = {0, 143} if role == "web" else {0}
            if role == "preview-adjustment-worker" and self._drain._mode == "initial-legacy":
                codes = {130}
            require(type(state.get("ExitCode")) is int and state["ExitCode"] in codes)
        return item

    def _candidate(self, role, cid, *, healthy, allow_exited=False):
        plan = self._program.payload
        source = plan["sources"][role]
        item = self._inspect(cid)
        document = bridge._decode_compose_literals(source["model"])
        model = document["services"][role]
        image = json.loads(self._maintenance._docker(["image", "inspect", model["image"]]))[0]
        require(item["Id"] != source["item"]["Id"] and item["Image"] == model["image"]
                and item["Name"] == "/" + source["name"] and item["RestartCount"] == 0)
        labels = item["Config"]["Labels"]
        require(all(labels.get(key) == value for key, value in source["item"]["Config"]["Labels"].items()
                    if key not in MANAGED_LABELS)
                and labels.get("org.opencontainers.image.revision") == plan["sha"]
                and labels.get("com.markina-gallery.build-target") == TARGETS[role])
        _env, unset = publication_environment(role, model, source["item"])
        proof_item = deepcopy(item)
        raw_env = item["Config"].get("Env") or []
        require(isinstance(raw_env, list))
        bare = [entry for entry in raw_env if isinstance(entry, str) and "=" not in entry]
        require(len(bare) == len(set(bare)) and set(bare) <= unset)
        require(not any(entry.split("=", 1)[0] in unset for entry in raw_env
                        if isinstance(entry, str) and "=" in entry))
        proof_item["Config"]["Env"] = [entry for entry in raw_env if entry not in bare]
        env = bridge.environment_map(proof_item["Config"]["Env"])
        require(all(env.get(flag, "false").lower() in {"false", "0", "off", ""} for flag in FLAGS))
        if role == "api":
            require(env.get("APP_ENV") == "production" and env.get("FACIAL_PROCESSING_ENABLED") == "true"
                    and env.get("APP_VERSION") == plan["sha"])
        if "APP_VERSION" in model["environment"]:
            require(env.get("APP_VERSION") == model["environment"]["APP_VERSION"])
        bridge._adoption_document_fields(role, proof_item, image, project=document["name"], unset_environment=unset)
        bridge._prove_service_model_fields(role, model, document, proof_item, image, unset_environment=unset)
        state = item["State"]
        allowed_states = {"created", "running"}
        if allow_exited:
            allowed_states.add("exited")
        require(state.get("Paused") is False and state.get("Restarting") is False
                and state.get("OOMKilled") is False
                and state.get("Status") in allowed_states
                and state.get("Running") is (state["Status"] == "running"))
        if healthy:
            require(state["Status"] == "running" and state.get("Running") is True
                    and state.get("Health", {}).get("Status") == "healthy")
        for name, endpoint in item["NetworkSettings"]["Networks"].items():
            expected = source["item"]["NetworkSettings"]["Networks"][name]["NetworkID"]
            require(endpoint["NetworkID"] == expected
                    or (state["Status"] in allowed_states - {"running"} and endpoint["NetworkID"] == ""))
        return item

    def _inspect_publication_containers(self):
        ids = self._maintenance._docker(["container", "ls", "--all", "--quiet", "--no-trunc"]).split()
        require(ids and len(ids) <= 256 and len(set(ids)) == len(ids)
                and all(re.fullmatch(r"[a-f0-9]{64}", cid) for cid in ids))
        items = json.loads(self._maintenance._docker(["inspect", *ids]))
        require(len(items) == len(ids) and {item["Id"] for item in items} == set(ids))
        targets = [item for item in items if item["Config"].get("Labels", {}).get("com.docker.compose.project")
                   == "markina-gallery" and item["Config"].get("Labels", {}).get("com.docker.compose.service") == "nginx"]
        require(len(targets) == 1)
        target = targets[0]
        return target, items

    def _publication_inventory(self, *, final=False):
        """All peer IDs are derived from original inventory plus journaled IDs.

        This is deliberately separate from the pre-drain observer and its six
        writer exception. No caller-supplied replacement peer map is accepted.
        """
        plan, journal = self._load()
        services = journal.get("services", {})
        retained = set(journal.get("retained", []))
        resumed = journal.get("facials_resumed", {})
        require(set(services) <= set(TARGETS) and retained <= set(TARGETS) and set(resumed) <= FACIALS)
        if final:
            require(set(services) == retained == set(TARGETS) and set(resumed) == FACIALS
                    and all(record["phase"] == "healthy" for record in services.values()))
        target, items = self._inspect_publication_containers()
        require(set(target["NetworkSettings"]["Networks"]) == set(self._maintenance._plan["networks"]))
        for name, expected in self._maintenance._plan["networks"].items():
            endpoint = target["NetworkSettings"]["Networks"][name]
            require(endpoint["NetworkID"] == expected
                    or (target["State"]["Running"] is False and endpoint["NetworkID"] == ""))
        peers = {item["Id"]: _binding(item) for item in items if item["Id"] != target["Id"]}
        new_ids = {record["id"] for record in services.values()}
        require(len(new_ids) == len(services) and not new_ids.intersection(self._maintenance._plan["peers"])
                and set(peers) == set(self._maintenance._plan["peers"]) | new_ids)
        source_ids = {source["item"]["Id"] for source in [*plan["sources"].values(), *plan["facials"].values()]}
        for cid, expected in self._maintenance._plan["peers"].items():
            if cid not in source_ids:
                require(peers[cid] == expected)
        for role in TARGETS:
            self._original(role, retained=role in retained,
                           running=role == "web" and not journal.get("web_stopped", False))
        for role in FACIALS:
            item = self._original(role, retained=False, running=role in resumed)
            if role in resumed:
                require(_binding(item) == resumed[role])
        for role, record in services.items():
            item = self._candidate(role, record["id"], healthy=record["phase"] == "healthy")
            if record["phase"] == "healthy":
                require(_binding(item) == record["binding"])
        networks = self._maintenance._plan["networks"] | self._drain._observer._networks
        require(all(networks[name] == expected for name, expected in self._maintenance._plan["networks"].items()))
        for name, expected in networks.items():
            network = json.loads(self._maintenance._docker(["network", "inspect", name]))
            require(len(network) == 1 and network[0]["Name"] == name and network[0]["Id"] == expected)
        return target, peers

    def _barrier(self):
        files, maintenance_journal = self._maintenance._load()
        require(self._maintenance.phase == "maintenance_verified")
        target, _ = self._publication_inventory()
        require(_binding(target) == maintenance_journal["binding"])
        _, publication_journal = self._load()
        api_healthy = publication_journal.get("services", {}).get("api", {}).get("phase") == "healthy"
        self._maintenance._verify(target, files["candidate.compose.json"],
            {**self._maintenance._plan["files"], ROOT_TARGET: self._maintenance._plan["models"]["candidate_sha256"]},
            check_syntax=api_healthy)
        self._maintenance._http(True)

    def _wait_healthy(self, role, cid, *, timeout_seconds):
        deadline, previous = time.monotonic() + timeout_seconds, None
        while True:
            now = time.monotonic()
            require(math.isfinite(now) and (previous is None or now >= previous) and now < deadline)
            previous = now
            item = self._candidate(role, cid, healthy=False)
            require(item["State"]["Running"] is True)
            if item["State"].get("Health", {}).get("Status") == "healthy":
                return self._candidate(role, cid, healthy=True)
            time.sleep(min(1.0, deadline - now))

    def _publish_service(self, role, *, timeout_seconds):
        plan, journal = self._load()
        name, body = self._service_request(role)
        self._barrier()
        if role == "web":
            original = self._original(role, retained=False, running=True)
            self._attempt("web_stop_attempted",
                lambda: self._maintenance._docker(["stop", "--timeout", "-1", original["Id"]], timeout=timeout_seconds),
                evidence={"container_id": original["Id"]})
            self._original(role, retained=False, running=False)
            self._record("web_stopped", web_stopped=True)
        original = self._original(role, retained=False, running=False)
        retained_name = plan["sources"][role]["retained_name"]
        self._attempt(role + "_rename_attempted",
            lambda: self._maintenance._docker(["rename", original["Id"], retained_name]),
            evidence={"container_id": original["Id"], "name": retained_name})
        self._original(role, retained=True, running=False)
        self._record(role + "_retained", retained=[*journal.get("retained", []), role])
        self._barrier()
        cid = self._attempt(role + "_create_attempted", lambda: self._create(name, body), evidence={"name": name})
        _, journal = self._load()
        services = journal.get("services", {}) | {role: {"id": cid, "phase": "created"}}
        self._record(role + "_created", services=services)
        item = self._candidate(role, cid, healthy=False)
        require(item["State"]["Status"] == "created" and item["State"]["Running"] is False)
        self._barrier()
        self._attempt(role + "_start_attempted", lambda: self._maintenance._docker(["start", cid]),
                      evidence={"container_id": cid})
        item = self._wait_healthy(role, cid, timeout_seconds=timeout_seconds)
        services[role] = {"id": cid, "phase": "healthy", "binding": _binding(item)}
        self._record(role + "_healthy", services=services)
        self._barrier()

    def _resume_facials(self, *, timeout_seconds):
        for role in sorted(FACIALS):
            self._barrier()
            item = self._original(role, retained=False, running=False)
            self._attempt(role + "_resume_attempted",
                lambda cid=item["Id"]: self._maintenance._docker(["start", cid]), evidence={"container_id": item["Id"]})
            deadline = time.monotonic() + timeout_seconds
            while True:
                observed = self._inspect(item["Id"])
                now = time.monotonic()
                require(math.isfinite(now) and now < deadline and observed["State"]["Running"] is True
                        and not observed["State"].get("OOMKilled") and not observed["State"].get("Restarting")
                        and observed["RestartCount"] == item["RestartCount"])
                if observed["State"].get("Health", {}).get("Status") == "healthy":
                    break
                time.sleep(min(1.0, deadline - now))
            observed = self._original(role, retained=False, running=True)
            _, journal = self._load()
            self._record(role + "_resumed", facials_resumed=journal.get("facials_resumed", {}) | {role: _binding(observed)})
            self._barrier()

    def publish_services(self, *, approval, timeout_seconds=180):
        with self._maintenance._guard("publish-services", approval, authorization_fingerprint=self._program.fingerprint):
            _, journal = self._load()
            require(journal["phase"] == "schema_expanded")
            try:
                require(journal["schema_revision"] == self.schema_final
                        and journal.get("backup") and journal.get("expansion_source") == self._expansion_source
                        and type(timeout_seconds) is int and 0 < timeout_seconds <= 600
                        and self._schema() == self.schema_final)
                # Resolve and prove every candidate before changing any source.
                for role in TARGETS:
                    self._service_request(role)
                self._barrier()
                for role in TARGETS:
                    self._publish_service(role, timeout_seconds=timeout_seconds)
                self._resume_facials(timeout_seconds=timeout_seconds)
                self._publication_inventory(final=True)
                require(self._schema() == self.schema_final)
                return self._record("services_verified")
            except (Exception, KeyboardInterrupt, SystemExit):  # noqa: BLE001 - preserve IDs and uncertain attempts
                self._record("refused", error_code="b1_publication_services_refused")
                raise PublicationProgramError("b1_publication_services_refused") from None

    def reopen(self, *, approval, timeout_seconds=120):
        """Reopen against a final inventory derived from this program only."""
        with self._maintenance._guard("reopen-publication", approval, authorization_fingerprint=self._program.fingerprint):
            _, journal = self._load()
            require(journal["phase"] == "services_verified")
            try:
                require(type(timeout_seconds) is int and 0 < timeout_seconds <= 300
                        and self._schema() == self.schema_final)
                self._barrier()
                _, peers = self._publication_inventory(final=True)
                self._record("reopen_prepared", final_peers=peers)
                result = self._attempt("reopen_attempted",
                    lambda: self._maintenance._reverse_for_publication(self, approval=approval,
                                                                      timeout_seconds=timeout_seconds),
                    evidence={"fingerprint": self._program.fingerprint, "peer_digest": bridge.digest(peers)})
                _, current = self._publication_inventory(final=True)
                require(result["phase"] == "restored_verified" and current == peers
                        and self._schema() == self.schema_final)
                return self._record("published_verified", proxy=result["binding"], peer_digest=bridge.digest(peers))
            except (Exception, KeyboardInterrupt, SystemExit):  # noqa: BLE001 - no automatic rollback or retry
                self._record("refused", error_code="b1_publication_reopen_refused")
                raise PublicationProgramError("b1_publication_reopen_refused") from None

    def _prior_backup(self):
        from scripts.global_postgresql_publication_state import verify_prior_expansion

        return verify_prior_expansion(self, self._expansion_source)

    def _validate_evidence(self, compatibility_evidence, restore_evidence, authenticate):
        plan = self._program.payload
        require(callable(authenticate))
        require(bridge.digest(compatibility_evidence) == plan["compatibility_digest"]
                and bridge.digest(restore_evidence) == plan["restore_evidence_digest"]
                and compatibility_evidence["status"] == "validated"
                and compatibility_evidence["schema_head"] == self.schema_final
                and compatibility_evidence["images"] == {
                    role: source["item"]["Image"] for role, source in plan["facials"].items()}
                and restore_evidence["status"] == "validated"
                and restore_evidence["schema_head"] == self.schema_start
                and restore_evidence["cleanup"] == "verified"
                and authenticate("compatibility", deepcopy(compatibility_evidence), plan["sha"]) is True)
        if self._expansion_source is not None:
            require(authenticate("expansion", deepcopy(self._expansion_source), plan["sha"]) is True)
        require(authenticate("restore", deepcopy(restore_evidence), plan["sha"]) is True)

    def _validate_data_preflight(self, compatibility_evidence, restore_evidence, authenticate):
        plan = self._program.payload
        require(callable(authenticate) and self._drain._current_fingerprint() == self._drain.fingerprint)
        self._validate_evidence(compatibility_evidence, restore_evidence, authenticate)
        self._initial_sources()
        require(self._schema() == plan["schema_start"]
                and self._config_fingerprint() == plan["backup_config_fingerprint"])
        if self._expansion_source is not None:
            return self._prior_backup()
        return None

    def preflight(self, *, approval, compatibility_evidence, restore_evidence, authenticate):
        """Read-only checks under the real lock; never creates a probe or journal."""
        maintenance, plan = self._maintenance, self._program.payload
        with maintenance._guard("preflight-publication", approval,
                                authorization_fingerprint=self._program.fingerprint):
            require(self._load()[1]["phase"] == "prepared" and self._load()[1]["attempts"] == [])
            self._validate_data_preflight(compatibility_evidence, restore_evidence, authenticate)
            files, _ = maintenance._load()
            require(maintenance.phase == "prepared")
            proxy = maintenance._collect()
            maintenance._verify(proxy, files["original.compose.json"], maintenance._plan["files"])
            maintenance._http(False)
            self._drain._observer.preflight()
            self._drain._model_proof(None)
            if self._expansion_source is None:
                for kind in ("backup", "migrate"):
                    self._oneoff_body(kind)
            for role in TARGETS:
                self._service_request(role)
            self._initial_sources()
            maintenance._collect()
            require(self._load()[1]["phase"] == "prepared" and self._load()[1]["attempts"] == [])
            return {"phase": "preflight_verified", "sha": plan["sha"],
                    "fingerprint": self._program.fingerprint, "read_only": True}

    def execute(self, *, approval, compatibility_evidence, restore_evidence, authenticate,
                data_timeout_seconds=1800, service_timeout_seconds=180, proxy_timeout_seconds=120):
        """Protected entry point: retain one real lock across the entire window.

        The host caller supplies authenticated CI/environment and evidence
        validators. Staging or supplying a fingerprint alone never grants this
        authorization. An interrupted program cannot be resumed here.
        """
        with self._maintenance._guard("execute-publication", approval,
                                      authorization_fingerprint=self._program.fingerprint):
            require(self._load()[1]["phase"] == "prepared" and callable(authenticate)
                    and type(data_timeout_seconds) is int and 0 < data_timeout_seconds <= 3600
                    and type(service_timeout_seconds) is int and 0 < service_timeout_seconds <= 600
                    and type(proxy_timeout_seconds) is int and 0 < proxy_timeout_seconds <= 300)
            if self._expansion_source is None:
                self.expand_schema(approval=approval, compatibility_evidence=compatibility_evidence,
                                   restore_evidence=restore_evidence, authenticate=authenticate,
                                   timeout_seconds=data_timeout_seconds)
            else:
                self._continue_expanded(approval=approval, compatibility_evidence=compatibility_evidence,
                                        restore_evidence=restore_evidence, authenticate=authenticate,
                                        timeout_seconds=data_timeout_seconds)
            self.publish_services(approval=approval, timeout_seconds=service_timeout_seconds)
            return self.reopen(approval=approval, timeout_seconds=proxy_timeout_seconds)

    def _quiesce(self, timeout_seconds):
        maintenance = self._maintenance
        self._attempt("maintenance_attempted",
            lambda: maintenance.apply(approval=maintenance.fingerprint),
            evidence={"fingerprint": maintenance.fingerprint})
        result = self._attempt("drain_attempted",
            lambda: self._drain.run(approval=self._drain.fingerprint,
                                    timeout_seconds=min(timeout_seconds, 1800)),
            evidence={"fingerprint": self._drain.fingerprint})
        require(result["phase"] == "quiescence_verified" and result["result"]["status"] == "verified")
        self._record("quiescence_verified", quiescence=result["result"])

    def _continue_expanded(self, *, approval, compatibility_evidence, restore_evidence, authenticate, timeout_seconds):
        maintenance = self._maintenance
        with maintenance._guard("continue-expanded", approval, authorization_fingerprint=self._program.fingerprint):
            require(self._expansion_source is not None and self._load()[1]["phase"] == "prepared")
            try:
                backup = self._validate_data_preflight(compatibility_evidence, restore_evidence, authenticate)
                self._quiesce(timeout_seconds)
                counts = self._drain._observer.database_counts()
                require(self._schema() == self.schema_final and all(type(counts[key]) is int and counts[key] == 0
                        for key in ("queued_or_processing", "open_transactions", "other_client_sessions")))
                return self._record("schema_expanded", schema_revision=self.schema_final, backup=backup,
                                    expansion_source=self._expansion_source)
            except (Exception, KeyboardInterrupt, SystemExit):  # noqa: BLE001 - retain sanitized attempt state
                if self._load()[1]["attempts"]:
                    self._record("refused", error_code="b1_publication_expanded_continuity_refused")
                raise PublicationProgramError("b1_publication_expanded_continuity_refused") from None

    def expand_schema(self, *, approval, compatibility_evidence, restore_evidence,
                      authenticate, timeout_seconds=1800):
        """Execute the data phase only; callers cannot publish through this method.

        authenticate(kind, evidence, target_sha) must verify real external run
        evidence and unchanged engine/tools, not accept a JSON approval flag.
        No evidence callback is defaulted to success.
        """
        maintenance = self._maintenance
        with maintenance._guard("apply-schema", approval, authorization_fingerprint=self._program.fingerprint):
            _, journal = self._load()
            require(self._expansion_source is None and journal["phase"] == "prepared")
            try:
                require(type(timeout_seconds) is int and 0 < timeout_seconds <= 3600)
                self._validate_data_preflight(compatibility_evidence, restore_evidence, authenticate)
                self._quiesce(timeout_seconds)
                self._backup(timeout_seconds=timeout_seconds)
                return self._migrate(timeout_seconds=min(timeout_seconds, 1800))
            except (Exception, KeyboardInterrupt, SystemExit):  # noqa: BLE001 - retain attempts, sanitize all evidence/DB errors
                _, current = self._load()
                if current["attempts"]:
                    self._record("refused", error_code="b1_publication_data_phase_refused")
                raise PublicationProgramError("b1_publication_data_phase_refused") from None
