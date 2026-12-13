"""Identity-bound Docker adapter for the protected 0138 release."""

import json
import shutil
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from scripts.credit_catalog_0137_execute import valid_backup
from scripts.credit_catalog_0137_inventory import (
    NAMES,
    PROJECT,
    SCHEMA_SQL,
    binding,
    configuration,
    peers_digest,
    selected_runtime,
    sql,
)
from scripts.credit_catalog_0137_runtime import Runtime as CatalogRuntime
from scripts.credit_catalog_0137_runtime import name, networks
from scripts.facial_concurrency_0135_runtime import state_fingerprint
from scripts.login_photo_release_oneoff import (
    backup_source,
    command_body,
    database_input,
    owned,
)
from scripts.owner_wallet_release_docker import reload_existing_proxy
from scripts.owner_wallet_release_journal import ReleaseJournal
from scripts.tenant_signup_0138_contract import (
    BASE_IMAGES,
    FINAL,
    HEX,
    HOST,
    PREPARED_MANIFEST,
    PREPARED_SUPPORT,
    PRODUCT,
    ROLES,
    START,
    builder_binding,
    digest,
    git,
    require,
    validate_manifest,
)
from scripts.web_only_release_host import http_health

STATE = Path("/var/lib/markina-gallery/deploy-state/tenant-signup-0138")
WORKERS = tuple(role for role in NAMES if role.endswith("worker"))
PROOF = "openspec/changes/publish-tenant-signup-0138/compatibility.json"
CHECKS = frozenset({"expand_closed", "previous_api_reads_expanded", "previous_workers_resume_expanded",
                    "candidate_api_then_web", "recover_expanded", "owner_binding_preserves_routes"})
OFF_FLAGS = (
    "PHOTOGRAPHER_SIGNUP_PRODUCTION_ENABLED", "PHOTOGRAPHER_EMAIL_RECOVERY_PRODUCTION_ENABLED",
    "PHOTOGRAPHER_SIGNUP_TURNSTILE_ENABLED", "PHOTOGRAPHER_SIGNUP_EMAIL_DELIVERY_ENABLED",
)
_MIGRATION = """import json,os,sys
from pathlib import Path
data=json.load(sys.stdin)
os.environ['DATABASE_URL']=data['database_url']
sys.path.insert(0,'/app')
from sqlalchemy import create_engine
from app.tenant_signup_0138_release import apply_migration, migration_config
config=migration_config(Path('/app'))
with create_engine(data['database_url']).begin() as connection:
    connection.exec_driver_sql('SET LOCAL search_path=public,pg_catalog')
    apply_migration(config,connection)
print(json.dumps({'schema':'20261213_0138'}))
"""
_BIND = """import json,sys
from sqlalchemy import text
from app.auth import SessionLocal
from app.tenant_signup_0138_release import bind_owner_host, owner_inventory
data=json.load(sys.stdin)
with SessionLocal.begin() as db:
    db.execute(text('SET LOCAL search_path=public,pg_catalog'))
    if data:
        result=bind_owner_host(db,data['owner'],data['receipt'])
    else:
        db.execute(text('SET TRANSACTION READ ONLY'))
        db.execute(text("SET LOCAL statement_timeout='5s'"))
        result=owner_inventory(db)
print(json.dumps(result))
"""
_CLOSED = b"""BEGIN READ ONLY;
SET LOCAL statement_timeout='5s';
SELECT id::text || ':' || enabled::text FROM public.platform_tenant_signup_setting;
ROLLBACK;
"""


def _flags_closed(api):
    environment = dict(entry.split("=", 1) for entry in api["Config"]["Env"])
    require(environment.get("APP_ENV") == "production"
            and environment.get("PUBLIC_APP_ORIGIN", "").rstrip("/") == "https://" + HOST
            and all(environment.get(key, "").strip().lower() in {"", "false"} for key in OFF_FLAGS),
            "runtime_signup_configuration_changed")


def _oneoff_body(kind, image_id, plan, fingerprint):
    body = command_body(kind, image_id, plan["database"], fingerprint)
    if kind == "migration":
        body["Cmd"] = ["-B", "-c", _MIGRATION]
    body["Labels"] = {"io.pickyourpic.signup0138": fingerprint, "io.pickyourpic.signup0138.kind": kind}
    return body


def verify_http(url, expected, deadline, label, *, exact=False):
    while True:
        remaining = deadline - time.monotonic()
        require(remaining > 0, "probe_timeout_" + label)
        try:
            with urlopen(url, timeout=min(5, remaining)) as response:
                require(response.status == expected and not exact
                        and response.geturl() == url, "probe_unexpected_" + label)
                return
        except HTTPError as error:
            try:
                if error.code == expected and error.geturl() == url:
                    return
                require(error.code in {502, 503, 504} and error.geturl() == url,
                        "probe_unexpected_" + label)
            finally:
                error.close()
        except URLError as error:
            require(isinstance(error.reason, (TimeoutError, ConnectionError)),
                    "probe_transport_" + label)
        except (TimeoutError, ConnectionError):
            pass
        time.sleep(min(1, max(0, deadline - time.monotonic())))


class Runtime(CatalogRuntime):
    product = PRODUCT

    def __init__(self, approval, support):
        super().__init__(approval, support, directory=STATE)

    def validate_manifest(self, manifest):
        require(digest(manifest) == PREPARED_MANIFEST, "prepared_manifest_changed")
        git("merge-base", "--is-ancestor", PREPARED_SUPPORT, self.support)
        return validate_manifest(manifest, builder_binding(PREPARED_SUPPORT))

    def collect(self, manifest=None, exclude=(), *, resume=None):
        if manifest is not None:
            self.validate_manifest(manifest)
        http_health()
        items = self.items()
        selected = selected_runtime(items)
        self.database = selected["db"]
        expected_schema = FINAL if resume is not None else START
        require(self.schema() == expected_schema, "initial_schema_invalid")
        if resume is not None:
            self.assert_signup_closed()
        _flags_closed(selected["api"])
        require({role: selected[role]["Image"] for role in ROLES} == BASE_IMAGES, "baseline_image_changed")
        require(selected["nginx"]["HostConfig"].get("PortBindings") == {
            "80/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]}, "entry_binding_changed")
        require(all(not selected[role]["HostConfig"].get("PortBindings") for role in NAMES if role != "nginx"),
                "unexpected_public_port")
        require(all(selected[role]["HostConfig"]["RestartPolicy"]["MaximumRetryCount"] == 0
                    for role in (*WORKERS, *ROLES)), "restart_policy_unsupported")
        roles = {role: binding(selected[role]) for role in ROLES}
        workers = {role: binding(selected[role]) for role in WORKERS}
        omitted = {selected[role]["Id"] for role in (*ROLES, *WORKERS)} | set(exclude)
        return ({
            "support": self.support, "product": PRODUCT, "schema": expected_schema, "manifest": digest(manifest),
            **({"resume": resume} if resume is not None else {}),
            "roles": roles, "workers": workers, "database": self.database["Id"], "proxy": selected["nginx"]["Id"],
            "networks": {role: networks(selected[role]) for role in ROLES},
            "peers": peers_digest(items, omitted), "backup": backup_source(items),
        }, selected, {"disk_free_bytes": shutil.disk_usage(self.directory.parent).free})

    def verified_expansion(self, release):
        journal = ReleaseJournal(self.directory, release)
        require(journal.path.exists(), "previous_release_missing")
        rows = journal.read()
        previous = rows[0]["detail"]
        require(digest(previous) == release and previous["product"] == PRODUCT
                and previous["schema"] == START and previous["manifest"] == digest(self.manifest)
                and rows[-1]["event"] == "recovered_verified"
                and rows[-1]["detail"] == {"status": "recovered_verified", "product": PRODUCT, "schema": FINAL}
                and any(row["event"] == "migration_verified" and row["detail"] == {"schema": FINAL}
                        for row in rows)
                and any(row["event"] == "backup_verified" and valid_backup(row["detail"]) for row in rows),
                "previous_expansion_unverified")
        return {"release": release, "journal": digest(rows)}, previous

    def collect_resume(self, manifest, release):
        self.assert_no_pending_journal()
        resume, previous = self.verified_expansion(release)
        plan, selected, activity = self.collect(manifest, resume=resume)
        require(plan["database"] == previous["database"] and plan["proxy"] == previous["proxy"]
                and plan["networks"] == previous["networks"]
                and all(plan[group][role][key] == previous[group][role][key]
                        for group in ("roles", "workers") for role in plan[group]
                        for key in ("image", "id", "configuration")), "recovered_runtime_changed")
        return plan, selected, activity

    def revalidate(self, plan, candidates=()):
        if "resume" not in plan:
            return super().revalidate(plan, candidates)
        candidates = tuple(candidates)
        require(len(candidates) == len(ROLES) and len(set(candidates)) == len(ROLES),
                "candidate_scope_invalid")
        release = self.approval.selection["approval"]
        for role, identity in zip(ROLES, candidates, strict=True):
            self.verify_candidate(role, identity, plan, release, {name(role, release, "staged")}, created=True)
        actual, _, _ = self.collect(self.manifest, candidates, resume=plan["resume"])
        require(actual == plan, "resume_inventory_changed")

    def schema(self):
        value = sql(self.run, self.database, SCHEMA_SQL)
        require(value in {START, FINAL}, "schema_unknown")
        return value

    def assert_signup_closed(self):
        value = self.run("exec", "-i", self.database["Id"], "sh", "-c",
                         'exec psql -XqAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
                         data=_CLOSED, timeout=10)
        require(self.schema() == FINAL and value.strip() == b"1:false", "signup_closed_unverified")

    def assert_expanded(self):
        # The inherited recovery reader calls this at the 0137 baseline.
        if self.schema() == FINAL:
            self.assert_signup_closed()

    def assert_peers(self, plan, candidates=()):
        excluded = {value["id"] for value in (*plan["roles"].values(), *plan["workers"].values())}
        excluded.update(self.recovery_transient)
        excluded.update(candidates)
        items = self.items()
        require(peers_digest(items, excluded) == plan["peers"], "peers_changed")
        self._worker_states(plan, items)

    def _worker_states(self, plan, items):
        require(set(plan["workers"]) == set(WORKERS), "worker_scope_changed")
        output = {}
        for role, source in plan["workers"].items():
            item = items.get(source["id"])
            require(item and item["Name"] == "/" + NAMES[role] and item["Image"] == source["image"]
                    and not item["State"].get("Paused") and not item["State"].get("Restarting"),
                    "worker_identity_changed")
            require(not any(other["Id"] != item["Id"] and other["State"]["Running"]
                            and other["Config"].get("Labels", {}).get("com.docker.compose.project")
                            == item["Config"]["Labels"].get("com.docker.compose.project")
                            and other["Config"]["Labels"].get("com.docker.compose.service") == role
                            for other in items.values()), "duplicate_worker")
            output[role] = item
        return output

    def _drain(self, role, item, source, journal):
        self.recovery_configuration(item, source, journal.read())
        cid = item["Id"]
        journal.record(role + "_stop_intent", cid)
        self.run("update", "--restart=no", cid)
        self.run("kill", "--signal=SIGTERM", cid)
        deadline = time.monotonic() + 120
        while self.inspect(cid)["State"]["Running"]:
            require(time.monotonic() < deadline, "worker_drain_timeout")
            time.sleep(1)
        require(self.inspect(cid)["State"]["ExitCode"] in {0, 143}, "worker_exit_invalid")
        journal.record(role + "_stopped", cid)

    def drain_writers(self, plan, journal):
        for role, item in self._worker_states(plan, self.items()).items():
            require(item["State"]["Running"], "worker_stopped_before_drain")
            self._drain(role, item, plan["workers"][role], journal)
        api = self.inspect(plan["roles"]["api"]["id"])
        require(api["Name"] == "/" + NAMES["api"] and api["Image"] == plan["roles"]["api"]["image"]
                and api["State"]["Running"], "api_identity_changed_before_drain")
        self._drain("api", api, plan["roles"]["api"], journal)

    def assert_drained(self, plan):
        items = self.items()
        self._worker_states(plan, items)
        original = items.get(plan["roles"]["api"]["id"])
        require(original and original["Name"] == "/" + NAMES["api"], "api_identity_changed")
        require(not any(item["State"]["Running"] and
                        PROJECT.fullmatch(item["Config"]["Labels"].get("com.docker.compose.project", "")) and
                        item["Config"]["Labels"].get("com.docker.compose.service") in {"api", *WORKERS}
                        for item in items.values()), "writers_still_active")

    def stop(self, role, identity, plan, journal, *, candidate=False):
        if role == "api" and not candidate and not self.inspect(identity)["State"]["Running"]:
            source = plan["roles"][role]
            item = self.inspect(identity)
            require(identity == source["id"] and item["Name"] == "/" + NAMES[role]
                    and item["Image"] == source["image"] and any(row["event"] == "api_stopped" and row["detail"] == identity for row in journal.read()),
                    "api_stop_unverified")
            self.recovery_configuration(item, source, journal.read())
            if item["HostConfig"]["RestartPolicy"] != source["restart"]:
                journal.record("api_restore_policy_intent", identity)
                self.run("update", "--restart=" + source["restart"]["Name"], identity)
            require(not self.inspect(identity)["State"]["Running"], "api_restarted_before_swap")
            return
        super().stop(role, identity, plan, journal, candidate=candidate)

    def resume_workers(self, plan, journal):
        rows = journal.read()
        for role, item in self._worker_states(plan, self.items()).items():
            source = plan["workers"][role]
            self.recovery_configuration(item, source, rows)
            identity = item["Id"]
            if item["HostConfig"]["RestartPolicy"] != source["restart"]:
                self.run("update", "--restart=" + source["restart"]["Name"], identity)
            if not item["State"]["Running"]:
                require(any(row["event"] == role + "_stop_intent" and row["detail"] == identity for row in rows),
                        "worker_stop_untracked")
                journal.record(role + "_start_intent", identity)
                self.run("start", identity)
            self.healthy(identity)
            require(configuration(self.inspect(identity)) == source["configuration"], "worker_configuration_changed")

    def _oneoff(self, kind, image_id, plan, selected, journal):
        name = f"pyp-tenant-signup-0138-{kind}-{journal.fingerprint[:16]}"
        body = _oneoff_body(kind, image_id, plan, journal.fingerprint)
        journal.record(kind + "_create_intent", {"name": name, "image": image_id})
        cid = self.create(name, body)
        journal.record(kind + "_identified", cid)
        require(owned(self.inspect, cid, name, body)["Status"] == "created", "oneoff_state_invalid")
        private = database_input(selected["api"], selected["db"])
        journal.record(kind + "_start_intent", cid)
        output = self.run("start", "--attach", "--interactive", cid, data=private,
                          timeout=1800 if kind == "backup" else 60)
        state = owned(self.inspect, cid, name, body)
        require(state["Status"] == "exited" and state["ExitCode"] == 0 and not state["Running"], "oneoff_failed")
        result = json.loads(output)
        if kind == "backup":
            require(valid_backup(result) and self.schema() == plan["schema"], "backup_unverified")
        else:
            require(result == {"schema": FINAL} and self.schema() == FINAL, "migration_unverified")
        journal.record(kind + "_verified", result)
        journal.record(kind + "_cleanup_intent", cid)
        owned(self.inspect, cid, name, body)
        self.run("rm", cid)
        return result

    def backup(self, selected, plan, journal):
        require(backup_source(self.items()) == plan["backup"], "backup_source_changed")
        return self._oneoff("backup", plan["backup"]["image"], plan, selected, journal)

    def migrate(self, selected, manifest, journal):
        # Capture original API/DB network identity before stopping the API, as recorded in the plan.
        return self._oneoff("migration", manifest["images"]["api"]["image"], journal.read()[0]["detail"],
                            selected, journal)

    def require_exact_image_evidence(self, manifest):
        proof = json.loads(git("show", self.support + ":" + PROOF))
        require(proof.get("product") == PRODUCT and proof.get("manifest") == digest(manifest)
                and proof.get("architecture") == "arm64" and isinstance(proof.get("receipt"), str)
                and HEX.fullmatch(proof["receipt"]) and proof.get("checks") == dict.fromkeys(CHECKS, True)
                and all(value is True for value in proof["checks"].values()), "exact_image_proof_missing")

    def original_images_match(self, plan):
        return {role: plan["roles"][role]["image"] for role in ROLES} == BASE_IMAGES

    def recovery_prerequisites(self, journal, rows, plan, items, revision):
        observations, transient = {}, []
        ddl_confirmed = any(row["event"] == "migration_verified" and row["detail"] == {"schema": FINAL}
                            for row in rows)
        for role, item in self._worker_states(plan, items).items():
            self.recovery_configuration(item, plan["workers"][role], rows)
            observations[role] = state_fingerprint(item)
        for kind in ("backup", "migration"):
            intents = [row["detail"] for row in rows if row["event"] == kind + "_create_intent"]
            ids = [row["detail"] for row in rows if row["event"] == kind + "_identified"]
            require(len(intents) <= 1 and len(ids) <= 1, "oneoff_identity_ambiguous")
            if not intents:
                continue
            intent = intents[0]
            found = [item for item in items.values() if item["Name"] == "/" + intent["name"]]
            if not found:
                require(ids and ids[0] not in items and
                        any(row["event"] == kind + "_cleanup_intent" and row["detail"] == ids[0] for row in rows),
                        "oneoff_identity_unknown")
                continue
            require(len(found) == 1 and (not ids or found[0]["Id"] == ids[0]), "oneoff_identity_changed")
            identity = found[0]["Id"]
            state = owned(self.inspect, identity, intent["name"],
                          _oneoff_body(kind, intent["image"], plan, journal.fingerprint))
            require(not state["Running"] and state["Status"] in {"created", "exited"}, "oneoff_still_running")
            if kind == "migration" and state["Status"] == "exited" and state["ExitCode"] == 0:
                ddl_confirmed = True
            transient.append(identity)
            observations[kind] = state_fingerprint(found[0])
        if revision == FINAL:
            self.assert_signup_closed()
        if "resume" in plan:
            original, previous = self.verified_expansion(plan["resume"]["release"])
            require(revision == FINAL and original == plan["resume"]
                    and previous["database"] == plan["database"], "expansion_provenance_missing")
        elif revision == FINAL:
            require(any(row["event"] == "backup_verified" and valid_backup(row["detail"]) for row in rows)
                    and ddl_confirmed, "expansion_provenance_missing")
        return observations, transient, {}

    def verify_live(self, plan, revision):
        require(self.schema() == revision, "final_schema_changed")
        if revision == FINAL:
            self.assert_signup_closed()
        reload_existing_proxy(plan["proxy"], run=self.run)
        deadline = time.monotonic() + 45
        for base, label in (("http://127.0.0.1:8080", "local"), ("https://" + HOST, "public")):
            for path, endpoint in (("/", "web"), ("/api/health", "api")):
                verify_http(base + path, 200, deadline, label + "_" + endpoint)
        verify_http("https://" + HOST + "/api/auth/photographer-signup/config", 404,
                    deadline, "signup", exact=True)

    def binding_inventory(self, manifest):
        http_health()
        selected = selected_runtime(self.items())
        self.database = selected["db"]
        _flags_closed(selected["api"])
        self.assert_signup_closed()
        require({role: selected[role]["Image"] for role in ROLES}
                == {role: manifest["images"][role]["image"] for role in ROLES}, "published_artifacts_changed")
        plan = {"support": self.support, "product": PRODUCT, "schema": FINAL, "manifest": digest(manifest),
                "api": binding(selected["api"]), "database": binding(selected["db"]),
                "proxy": binding(selected["nginx"])}
        return plan

    def binding_data(self, plan, private):
        item = self.inspect(plan["api"]["id"])
        require(binding(item) == plan["api"], "binding_api_changed")
        return json.loads(self.run("exec", "-i", "-w", "/app", item["Id"], "python", "-B", "-c", _BIND,
                                   data=json.dumps(private).encode(), timeout=12))
