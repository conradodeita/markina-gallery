"""Prova local protegida de schema; sem CLI ou operação remota implícita."""
from __future__ import annotations

import json
import os
import re
import time
import uuid
from copy import deepcopy

from scripts import global_postgresql_writer_models as private_files
from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_backup_release import verify_imported_bundle_images
from scripts.global_postgresql_maintenance_executor import MaintenanceExecutor
from scripts.global_postgresql_publication_program import FACIALS, SCHEMA_FINAL, require

PREFIX = "io.pickyourpic.b1.compatibility"
DSN = "postgresql+psycopg://postgres@127.0.0.1:5432/pyp_b1_compat"
CLASSES = {"face-search-worker": "search", "face-index-worker": "index", "face-maintenance-worker": "maintenance"}
MIGRATE_CODE = """import base64,json,os
# Empty synthetic baseline only: no production TOTP key or account is copied.
os.environ['ADMIN_TOTP_SECRET_ENV']='test'
os.environ['ADMIN_TOTP_ACTIVE_KEY_ID']='compatibility-only'
os.environ['ADMIN_TOTP_KEYS']=json.dumps({'compatibility-only':base64.b64encode(bytes(range(32))).decode()})
from alembic import command
from sqlalchemy import text
from uuid import uuid4
from app.auth import engine
from app.global_postgresql_backup_release_migration import _verified_config,EXPECTED_START,apply
config=_verified_config()
command.upgrade(config,'20261026_0090')
# Same legacy-owner shape as the existing migration regression fixture.
# It exists only in this disposable DB; no wallet or owner operation is real.
with engine.begin() as db:
    tenant=db.scalar(text('SELECT id FROM tenant'))
    admin=uuid4()
    db.execute(text("INSERT INTO admin_user(id,email,password_hash,email_verified,totp_secret) VALUES (:id,'compatibility@example.test','synthetic',true,:totp)"),
        {'id':admin,'totp':base64.b32encode(b'synthetic fixture only').decode()})
    db.execute(text('INSERT INTO tenant_admin(id,tenant_id,admin_user_id,active,created_at) VALUES (:id,:tenant,:admin,true,CURRENT_TIMESTAMP)'),
        {'id':uuid4(),'tenant':tenant,'admin':admin})
    db.execute(text("INSERT INTO platform_owner(singleton,admin_user_id,authorization_reference,established_at) VALUES (1,:admin,'synthetic-compatibility',CURRENT_TIMESTAMP)"),{'admin':admin})
command.upgrade(config,EXPECTED_START)
if apply()!=0: raise RuntimeError('compatibility_schema_failed')
"""
PROBE_CODE = """import json,os
from sqlalchemy import select,text
from app.auth import Base,SessionLocal
from app.facial.jobs import FacialJobRepository
with SessionLocal() as db:
    if db.scalars(text('select version_num from alembic_version')).all()!=['20261201_0133']:
        raise RuntimeError('compatibility_schema_mismatch')
    tables=list(Base.metadata.sorted_tables)
    if not tables: raise RuntimeError('compatibility_models_missing')
    for table in tables: db.execute(select(table).limit(0)).all()
    claim=FacialJobRepository().claim_next(db,lease_seconds=60,job_class=os.environ['PYP_COMPATIBILITY_CLASS'])
    if claim is not None: raise RuntimeError('compatibility_fixture_not_empty')
    db.rollback()
print(json.dumps({'schema_head':'20261201_0133','tables':len(tables),'empty_claim':True}))
"""


class FacialCompatibility:
    """Approved caller supplies the proven maintenance inventory and bundle.

    This class never stops a preexisting service, copies its environment or
    connects to its DB/Redis. An uncertain attempt cannot be resumed here.
    """

    schema_final = SCHEMA_FINAL
    label_prefix = PREFIX
    resource_prefix = "pyp-b1-compat-"
    directory_prefix = "compatibility-"
    migrate_code = MIGRATE_CODE
    probe_code = PROBE_CODE

    def __init__(self, maintenance, receipt, facials, *, postgres_image, postgres_uid):
        require(isinstance(maintenance, MaintenanceExecutor) and set(facials) == FACIALS
                and receipt.target_sha == maintenance._plan["sha"]
                and isinstance(postgres_image, str) and re.fullmatch(r"sha256:[a-f0-9]{64}", postgres_image)
                and type(postgres_uid) is int and 1 <= postgres_uid <= 65535)
        self._maintenance, self._receipt = maintenance, receipt
        self.plan = {"sha": receipt.target_sha, "bundle_sha256": receipt.bundle_sha256,
            "images": dict(receipt.image_ids), "facials": deepcopy(facials), "maintenance": maintenance.fingerprint,
            "postgres_image": postgres_image, "postgres_uid": postgres_uid}
        for role, item in facials.items():
            require(bridge.adoption_runtime_binding({role: item})[role] == maintenance._plan["peers"].get(item["Id"])
                    and item["Config"]["Labels"].get("com.docker.compose.service") == role)
        require(len({item["Id"] for item in facials.values()}) == 3)
        self.fingerprint = bridge.digest(self.plan)
        self.directory = maintenance.directory / (self.directory_prefix + self.fingerprint)

    def __repr__(self):
        return "FacialCompatibility(private_plan=True, operational_approval_required=True)"

    def _preflight(self):
        require(bridge.digest(self.plan) == self.fingerprint)
        if not self.directory.exists():
            self._maintenance._collect()
        else:
            journal = self._load()
            ids = self._maintenance._docker(["container", "ls", "--all", "--quiet", "--no-trunc"]).split()
            owned = {record["id"] for role, record in journal["containers"].items()
                     if role not in journal.get("removed", [])}
            expected = self._maintenance._plan["peers"] | {
                self._maintenance._plan["binding"]["container_id"]: self._maintenance._plan["binding"]}
            require(len(ids) == len(set(ids)) and set(ids) == set(expected) | owned)
            items = json.loads(self._maintenance._docker(["inspect", *ids]))
            require(len(items) == len(ids) and {item["Id"] for item in items} == set(ids))
            for item in items:
                if item["Id"] not in owned:
                    require(bridge.adoption_runtime_binding({"peer": item})["peer"] == expected[item["Id"]])
            for role in journal["containers"]:
                if role not in journal.get("removed", []): self._owned(role)
        for role, expected in self.plan["facials"].items():
            item = json.loads(self._maintenance._docker(["inspect", expected["Id"]]))[0]
            require(bridge.adoption_runtime_binding({role: item}) == bridge.adoption_runtime_binding({role: expected})
                    and item["Name"] == expected["Name"] and item["RestartCount"] == expected["RestartCount"]
                    and item["State"]["Running"] is True and not item["State"].get("Paused")
                    and not item["State"].get("OOMKilled") and not item["State"].get("Restarting")
                    and item["State"].get("Health", {}).get("Status") == "healthy")
            image = json.loads(self._maintenance._docker(["image", "inspect", item["Image"]]))[0]
            require(image["Id"] == item["Image"] and not image["Config"].get("Volumes"))
        metadata = {target: json.loads(self._maintenance._docker(["image", "inspect", image]))
                    for target, image in self.plan["images"].items()}
        verify_imported_bundle_images(self._receipt, metadata)
        require(not metadata["migrate"][0]["Config"].get("Volumes"))
        pg = json.loads(self._maintenance._docker(["image", "inspect", self.plan["postgres_image"]]))[0]
        require(pg["Id"] == self.plan["postgres_image"]
                and pg["Config"].get("Entrypoint") == ["docker-entrypoint.sh"]
                and set(pg["Config"].get("Volumes") or {}) <= {"/var/lib/postgresql/data"})

    def install(self, *, approval):
        with self._maintenance._guard("prepare-compatibility", approval, authorization_fingerprint=self.fingerprint):
            self._maintenance._load()
            require(self._maintenance.phase == "prepared")
            self._preflight()
            stage = self._maintenance.directory / ("." + self.directory_prefix + "staging-" + uuid.uuid4().hex)
            stage.mkdir(mode=0o700)
            private_files._private_directory(stage)
            bridge._write_private_file(stage / "plan.json", json.dumps(self.plan, sort_keys=True).encode())
            bridge._write_private_file(stage / "journal.json", json.dumps({"phase": "prepared", "attempts": [],
                "fingerprint": self.fingerprint, "containers": {}}).encode())
            private_files._sync_directory(stage)
            self._preflight()
            private_files._publish_no_replace(stage, self.directory)
            private_files._sync_directory(self._maintenance.directory)

    def _load(self):
        private_files._private_directory(self.directory)
        require(json.loads(self._maintenance._read(self.directory / "plan.json")) == self.plan)
        journal = json.loads(self._maintenance._read(self.directory / "journal.json"))
        require(journal["fingerprint"] == self.fingerprint)
        return journal

    def _record(self, phase, **values):
        self._maintenance._check_lock()
        journal = self._load(); journal.update(phase=phase, **values)
        temporary = self.directory / (".journal-" + uuid.uuid4().hex)
        bridge._write_private_file(temporary, json.dumps(journal, sort_keys=True).encode())
        os.replace(temporary, self.directory / "journal.json")
        private_files._sync_directory(self.directory)
        return journal

    def _attempt(self, phase, args, *, timeout=60):
        journal = self._load()
        attempts = journal["attempts"] + [phase]
        self._record(phase, attempts=attempts)
        return self._maintenance._docker(args, timeout=timeout)

    def _owned(self, role):
        record = self._load()["containers"][role]
        item = json.loads(self._maintenance._docker(["inspect", record["id"]]))[0]
        host, config = item["HostConfig"], item["Config"]
        require(item["Id"] == record["id"] and item["Name"] == "/" + record["name"]
                and item["Image"] == record["image"] and config["Labels"].get(self.label_prefix) == self.fingerprint
                and config["Labels"].get(self.label_prefix + ".role") == role and item["RestartCount"] == 0
                and not item["State"].get("OOMKilled") and not item["State"].get("Restarting")
                and host["NetworkMode"] == record["network"] and not host.get("PortBindings")
                and not host.get("Binds") and not host.get("Mounts") and host["ReadonlyRootfs"] is True
                and host["Memory"] == 512 * 1024**2 and host["MemorySwap"] == 512 * 1024**2
                and host["NanoCpus"] == 500000000 and host["PidsLimit"] == 128
                and host["CapDrop"] == ["ALL"] and not host.get("Privileged")
                and host["SecurityOpt"] in (["no-new-privileges"], ["no-new-privileges:true"])
                and host["RestartPolicy"]["Name"] == "no")
        require(config["Cmd"] == record["command"] and config["Entrypoint"] == record["entrypoint"])
        targets = {"/var/lib/postgresql/data", "/var/run/postgresql", "/tmp"} if role == "db" else {"/tmp"}
        require(set(host.get("Tmpfs") or {}) == targets
                and all(mount["Type"] == "tmpfs" and mount["Destination"] in targets for mount in item.get("Mounts", [])))
        env = bridge.environment_map(config.get("Env") or [])
        if role != "db": require(env.get("DATABASE_URL") == DSN and env.get("APP_ENV") == "test")
        return item

    def _create(self, role, image, *, db=None):
        name = self.resource_prefix + self.fingerprint[:20] + "-" + role
        network = "none" if db is None else "container:" + db
        entrypoint = "docker-entrypoint.sh" if role == "db" else "python"
        command = ["postgres", "-c", "listen_addresses=127.0.0.1"] if role == "db" else [
            "-B", "-c", self.migrate_code if role == "migrate" else self.probe_code]
        args = ["create", "--name", name, "--pull=never", "--label", self.label_prefix + "=" + self.fingerprint,
                "--label", self.label_prefix + ".role=" + role, "--network", network, "--read-only",
                "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--memory", "512m",
                "--memory-swap", "512m", "--cpus", "0.5", "--pids-limit", "128", "--restart", "no",
                "--entrypoint", entrypoint]
        if role == "db":
            uid = str(self.plan["postgres_uid"])
            args += ["--user", uid + ":" + uid, "--env", "POSTGRES_HOST_AUTH_METHOD=trust",
                     "--env", "POSTGRES_DB=pyp_b1_compat", "--env", "PGDATA=/var/lib/postgresql/data"]
            for target, size in (("/var/lib/postgresql/data", "256m"), ("/var/run/postgresql", "16m"), ("/tmp", "16m")):
                args += ["--tmpfs", target + ":rw,nosuid,size=" + size + ",uid=" + uid + ",gid=" + uid]
        else:
            args += ["--tmpfs", "/tmp:rw,noexec,nosuid,size=64m", "--env", "DATABASE_URL=" + DSN,
                     "--env", "APP_ENV=test", "--env", "HOME=/tmp", "--env", "PYTHONDONTWRITEBYTECODE=1"]
            if role in CLASSES:
                args += ["--env", "PYP_COMPATIBILITY_CLASS=" + CLASSES[role]]
        cid = self._attempt(role + "_create_attempted", [*args, image, *command]).strip()
        require(re.fullmatch(r"[a-f0-9]{64}", cid))
        records = self._load()["containers"] | {role: {"id": cid, "name": name, "image": image,
            "network": network, "command": command, "entrypoint": [entrypoint]}}
        self._record(role + "_created", containers=records)
        item = self._owned(role)
        require(item["State"]["Status"] == "created" and item["State"]["Running"] is False)
        return cid

    def _oneoff(self, role, image, db):
        cid = self._create(role, image, db=db)
        output = self._attempt(role + "_start_attempted", ["start", "--attach", cid], timeout=600)
        item = self._owned(role)
        require(item["State"]["Running"] is False and item["State"]["Status"] == "exited"
                and item["State"]["ExitCode"] == 0)
        return output

    def run(self, *, approval):
        with self._maintenance._guard("prove-compatibility", approval, authorization_fingerprint=self.fingerprint):
            require(self._load()["phase"] == "prepared")
            try:
                self._maintenance._load()
                require(self._maintenance.phase == "prepared")
                self._preflight()
                db = self._create("db", self.plan["postgres_image"])
                self._attempt("db_start_attempted", ["start", db])
                deadline = time.monotonic() + 60
                while True:
                    item = self._owned("db")
                    require(item["State"]["Running"] is True and time.monotonic() < deadline)
                    try:
                        self._maintenance._docker(["exec", db, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"], timeout=5)
                        break
                    except Exception:  # noqa: BLE001 -- readiness failure is bounded, never retried after the deadline
                        time.sleep(1)
                self._oneoff("migrate", self.plan["images"]["migrate"], db)
                proofs = {}
                for role in sorted(FACIALS):
                    result = json.loads(self._oneoff(role, self.plan["facials"][role]["Image"], db))
                    require(result["schema_head"] == self.schema_final and result["empty_claim"] is True
                            and type(result["tables"]) is int and result["tables"] > 0)
                    proofs[role] = result
                self._preflight()
                for role, record in self._load()["containers"].items():
                    if role == "db": continue
                    item = self._owned(role)
                    require(item["State"]["Running"] is False and item["State"]["ExitCode"] == 0)
                    self._attempt(role + "_cleanup_attempted", ["rm", record["id"]])
                    self._record(role + "_removed", removed=[*self._load().get("removed", []), role])
                self._owned("db")
                self._attempt("db_stop_attempted", ["stop", "--timeout", "-1", db])
                item = self._owned("db")
                require(item["State"]["Running"] is False and item["State"]["Status"] == "exited"
                        and item["State"]["ExitCode"] == 0)
                self._attempt("db_cleanup_attempted", ["rm", db])
                self._record("db_removed", removed=[*self._load().get("removed", []), "db"])
                for record in self._load()["containers"].values():
                    require(not self._maintenance._docker(["container", "ls", "--all", "--quiet", "--no-trunc",
                                                           "--filter", "id=" + record["id"]]).strip())
                self._preflight()
                result = {"status": "validated", "schema_head": self.schema_final, "cleanup": "verified",
                          "images": {role: source["Image"] for role, source in self.plan["facials"].items()}, "proofs": proofs}
                self._record("validated", result=result)
                return result
            except (Exception, KeyboardInterrupt, SystemExit):  # noqa: BLE001 -- preserve uncertain resources and journals
                self._record("refused", cleanup="unverified")
                raise ValueError("b1_facial_compatibility_refused") from None
