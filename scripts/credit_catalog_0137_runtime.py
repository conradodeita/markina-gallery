"""Oracle adapter. Every effect requires the shared lock and an owner-approved run."""

from __future__ import annotations

import copy
import json
import shutil
import time
from pathlib import Path

from scripts.credit_catalog_0137_artifacts import validate_manifest
from scripts.credit_catalog_0137_contract import (
    API_IMAGE,
    FINAL,
    HEX,
    MARKER,
    PRODUCT,
    ROLES,
    WEB_IMAGE,
    digest,
    require,
)
from scripts.credit_catalog_0137_inventory import (
    NAMES,
    PROJECT,
    assert_inventory_same,
    collect,
    configuration,
    peers_digest,
    schema,
)

STATE = Path("/var/lib/markina-gallery/deploy-state/credit-catalog-0137")
SHAPE_SQL = b"""BEGIN READ ONLY;
SET LOCAL statement_timeout='5s';
SELECT coalesce(json_agg(json_build_array(column_name,data_type,is_nullable,column_default)
 ORDER BY column_name),'[]'::json) FROM information_schema.columns
 WHERE table_schema='public' AND table_name='photographer_credit_package'
 AND column_name IN ('benefits','badge_label','purchase_button_label');
ROLLBACK;
"""


def name(role, release, phase):
    require(role in ROLES and isinstance(release, str) and HEX.fullmatch(release)
            and phase in {"staged", "retained", "abandoned"}, "release_name_invalid")
    return f"pyp-credit-catalog-0137-{phase}-{role}-{release[:12]}"


def networks(item):
    return {key: {"id": value["NetworkID"], "aliases": sorted(alias for alias in value.get("Aliases") or []
                   if alias not in {item["Id"], item["Id"][:12]}),
                  "priority": value.get("GwPriority", 0)}
            for key, value in item["NetworkSettings"]["Networks"].items()}


def clone_body(original, candidate, release):
    require(original["Config"]["Labels"].get("com.docker.compose.service") in ROLES
            and not original["HostConfig"].get("PortBindings"), "clone_scope_invalid")
    require(all(not value.get(key) for value in original["NetworkSettings"]["Networks"].values()
                for key in ("IPAMConfig", "Links", "DriverOpts")), "custom_network_unsupported")
    body = copy.deepcopy(original["Config"])
    body["Image"] = candidate
    body.setdefault("Labels", {})[MARKER] = release
    body["HostConfig"] = copy.deepcopy(original["HostConfig"])
    body["NetworkingConfig"] = {"EndpointsConfig": {key: {
        "NetworkID": value["id"], "Aliases": value["aliases"],
        **({"GwPriority": value["priority"]} if value["priority"] else {}),
    } for key, value in networks(original).items()}}
    return body


class Runtime:
    product = PRODUCT
    validate_manifest = staticmethod(validate_manifest)

    def __init__(self, approval, support, directory=STATE):
        from scripts.owner_wallet_release_docker import WalletDockerHost

        self.approval, self.support, self.directory = approval, support, directory
        self.lock_host = WalletDockerHost(approval, directory)
        self.manifest = None
        self.recovery_transient = []

    def check(self):
        self.lock_host._assert_locked()
        self.approval.check()

    def run(self, *args, **kwargs):
        from scripts.owner_wallet_release_stage import docker

        self.check()
        return docker(*args, **kwargs)

    def inspect(self, identity):
        rows = json.loads(self.run("inspect", identity))
        require(len(rows) == 1 and rows[0]["Id"] == identity, "inspect_identity_changed")
        return rows[0]

    def items(self):
        from scripts.web_only_release_host import containers

        self.check()
        return containers()

    def create(self, candidate_name, body):
        from scripts.owner_wallet_release_docker import create_container

        self.check()
        require(not any(item["Name"] == "/" + candidate_name for item in self.items().values()), "name_occupied")
        return create_container(candidate_name, body)

    def collect(self, manifest=None, exclude=()):
        from scripts.login_photo_release_oneoff import backup_source

        self.check()
        if manifest is not None:
            require(manifest["support"] == self.support, "manifest_support_changed")
        plan, selected, activity = collect(manifest, exclude=exclude)
        plan["backup"] = backup_source(self.items())
        plan["networks"] = {role: networks(selected[role]) for role in ROLES}
        plan["support"] = self.support
        self.database = selected["db"]
        activity["disk_free_bytes"] = shutil.disk_usage(self.directory.parent).free
        return plan, selected, activity

    def schema(self):
        return schema(self.run, self.database)

    def assert_expanded(self):
        output = self.run("exec", "-i", self.database["Id"], "sh", "-c",
                          'exec psql -XqAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
                          data=SHAPE_SQL, timeout=10)
        require(self.schema() == FINAL and json.loads(output) == [
            ["badge_label", "character varying", "YES", None],
            ["benefits", "json", "YES", None],
            ["purchase_button_label", "character varying", "YES", None]], "expanded_schema_invalid")

    def proven_expansion(self):
        from scripts.owner_wallet_release_journal import ReleaseJournal

        for path in self.directory.glob("*.jsonl"):
            rows = ReleaseJournal(self.directory, path.stem).read()
            if (rows[0]["detail"].get("product") == PRODUCT
                    and rows[0]["detail"].get("manifest") == digest(self.manifest)
                    and any(row["event"] == "backup_verified" for row in rows)
                    and any(row["event"] == "migration_verified" for row in rows)):
                return True
        return False

    def assert_originals(self, plan):
        for role in ROLES:
            item = self.inspect(plan["roles"][role]["id"])
            require(item["Name"] == "/" + NAMES[role] and item["Image"] == plan["roles"][role]["image"]
                    and configuration(item) == plan["roles"][role]["configuration"]
                    and item["State"]["Running"] and networks(item) == plan["networks"][role], "original_changed")

    def assert_peers(self, plan, candidates=()):
        excluded = {plan["roles"][role]["id"] for role in ROLES} | set(candidates) | set(self.recovery_transient)
        require(peers_digest(self.items(), excluded) == plan["peers"], "peers_changed")

    def revalidate(self, plan, candidates=()):
        candidates = tuple(candidates)
        if candidates:
            require(len(candidates) == len(ROLES) and len(set(candidates)) == len(ROLES),
                    "candidate_scope_invalid")
            release = self.approval.selection["release"]
            for role, identity in zip(ROLES, candidates):
                self.verify_candidate(role, identity, plan, release,
                                      {name(role, release, "staged")}, created=True)
        actual, _, _ = self.collect(self.manifest, candidates)
        assert_inventory_same(plan, actual, "revalidation")

    def assert_no_pending_journal(self):
        from scripts.owner_wallet_release_journal import ReleaseJournal

        for path in self.directory.glob("*.jsonl"):
            rows = ReleaseJournal(self.directory, path.stem).read()
            require(rows[-1]["event"] in {"published_verified", "recovered_verified"}, "earlier_attempt_pending")

    def backup(self, selected, plan, journal):
        from scripts.credit_catalog_0137_oneoff import oneoff
        from scripts.login_photo_release_oneoff import backup_source, database_input

        require(backup_source(self.items()) == plan["backup"], "backup_configuration_changed")
        return oneoff(self, journal, "backup", plan["backup"]["image"],
                      database_input(selected["api"], selected["db"]), selected["db"])

    def migrate(self, selected, manifest, journal):
        from scripts.credit_catalog_0137_oneoff import oneoff
        from scripts.login_photo_release_oneoff import database_input

        return oneoff(self, journal, "migration", manifest["images"]["api"]["image"],
                      database_input(selected["api"], selected["db"]), selected["db"])

    def verify_candidate(self, role, identity, plan, release, allowed_names, *, created=False):
        item = self.inspect(identity)
        require(item["Name"].lstrip("/") in allowed_names
                and item["Image"] == self.manifest["images"][role]["image"]
                and item["Config"].get("Labels", {}).get(MARKER) == release
                and configuration(item) == plan["roles"][role]["configuration"]
                and networks(item) == plan["networks"][role]
                and not item["State"].get("OOMKilled") and item["RestartCount"] == 0,
                "candidate_changed")
        if created:
            require(item["State"]["Status"] == "created" and not item["State"]["Running"], "candidate_started_early")
        return item

    def prepare_candidate(self, role, plan, original, manifest, journal):
        self.check()
        self.validate_manifest(manifest)
        require(role in ROLES and original["Id"] == plan["roles"][role]["id"], "candidate_scope_invalid")
        for phase in ("staged", "retained", "abandoned"):
            require(not any(item["Name"] == "/" + name(role, journal.fingerprint, phase)
                            for item in self.items().values()), "name_occupied")
        candidate_name = name(role, journal.fingerprint, "staged")
        for network, endpoint in original["NetworkSettings"]["Networks"].items():
            observed, = json.loads(self.run("network", "inspect", network))
            require(observed["Id"] == endpoint["NetworkID"], "network_changed")
        command = clone_body(original, manifest["images"][role]["image"], journal.fingerprint)
        journal.record(role + "_create_intent", candidate_name)
        cid = self.create(candidate_name, command)
        journal.record(role + "_candidate", cid)
        self.verify_candidate(role, cid, plan, journal.fingerprint, {candidate_name}, created=True)
        return cid

    def stop(self, role, identity, plan, journal, *, candidate=False):
        require(role in ROLES, "stop_scope_invalid")
        if candidate:
            item = self.verify_candidate(role, identity, plan, journal.fingerprint,
                                         {NAMES[role], name(role, journal.fingerprint, "staged"),
                                          name(role, journal.fingerprint, "abandoned")})
        else:
            require(identity == plan["roles"][role]["id"], "stop_scope_invalid")
            item = self.inspect(identity)
            require(item["Name"] == "/" + NAMES[role] and item["State"]["Running"]
                    and item["Image"] == plan["roles"][role]["image"]
                    and configuration(item) == plan["roles"][role]["configuration"], "original_changed")
        if not item["State"]["Running"]:
            return
        restart = item["HostConfig"]["RestartPolicy"]
        require(restart.get("MaximumRetryCount", 0) == 0, "restart_policy_unsupported")
        journal.record(role + "_stop_intent", identity)
        self.run("update", "--restart=no", identity)
        try:
            self.run("kill", "--signal=SIGTERM", identity)
            deadline = time.monotonic() + 120
            while self.inspect(identity)["State"]["Running"]:
                require(time.monotonic() < deadline, "graceful_stop_timeout")
                time.sleep(1)
            require(self.inspect(identity)["State"]["ExitCode"] in {0, 143}, "graceful_exit_invalid")
        finally:
            self.run("update", "--restart=" + restart["Name"], identity)
        journal.record(role + "_stopped", identity)

    def healthy(self, identity):
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            item = self.inspect(identity)
            require(item["State"]["Running"] and item["RestartCount"] == 0, "candidate_not_running")
            if item["State"].get("Health", {}).get("Status") == "healthy":
                return
            time.sleep(1)
        require(False, "health_timeout")

    def activate(self, role, plan, candidate, journal):
        staged = name(role, journal.fingerprint, "staged")
        self.verify_candidate(role, candidate, plan, journal.fingerprint, {staged}, created=True)
        original = plan["roles"][role]["id"]
        self.stop(role, original, plan, journal)
        journal.record(role + "_retain_intent", original)
        self.run("rename", original, name(role, journal.fingerprint, "retained"))
        journal.record(role + "_activate_intent", candidate)
        self.run("rename", candidate, NAMES[role])
        self.verify_candidate(role, candidate, plan, journal.fingerprint, {NAMES[role]}, created=True)
        self.run("start", candidate)
        self.healthy(candidate)
        self.verify_candidate(role, candidate, plan, journal.fingerprint, {NAMES[role]})
        journal.record(role + "_activated", candidate)

    def finish(self, plan, *, expected_schema=FINAL):
        from scripts.owner_wallet_release_docker import reload_existing_proxy
        from scripts.web_only_release_host import http_health

        self.check()
        require(self.schema() == expected_schema, "final_schema_changed")
        if expected_schema == FINAL:
            self.assert_expanded()
        reload_existing_proxy(plan["proxy"], run=self.run)
        http_health()

    def stop_candidate(self, role, candidate, plan, journal):
        item = self.inspect(candidate)
        expected = plan["roles"][role]["restart"]
        if item["HostConfig"]["RestartPolicy"] != expected:
            self.recovery_configuration(item, plan["roles"][role], journal.read())
            journal.record(role + "_restore_candidate_policy_intent", candidate)
            self.run("update", "--restart=" + expected["Name"], candidate)
        self.stop(role, candidate, plan, journal, candidate=True)

    def original_images_match(self, plan):
        return all(plan["roles"][role]["image"] == baseline for role, baseline
                   in (("api", API_IMAGE), ("web", WEB_IMAGE)))

    def recovery_inventory(self, journal):
        from scripts.facial_concurrency_0135_runtime import state_fingerprint

        self.check()
        rows = journal.read()
        plan = rows[0]["detail"]
        require(digest(plan) == journal.fingerprint and plan["product"] == self.product
                and plan["support"] == self.support and plan["manifest"] == digest(self.manifest)
                and set(plan["roles"]) == set(ROLES), "recovery_plan_invalid")
        items = self.items()
        require(plan["database"] in items, "database_missing")
        self.database = items[plan["database"]]
        revision = self.schema()
        if revision == FINAL:
            self.assert_expanded()
        candidates = {}
        observations, transient, prerequisites = self.recovery_prerequisites(journal, rows, plan, items, revision)
        for role in ROLES:
            source = plan["roles"][role]
            require(source["id"] in items, "original_missing")
            old = items[source["id"]]
            require(old["Image"] == source["image"] and old["Name"] in {
                "/" + NAMES[role], "/" + name(role, journal.fingerprint, "retained")}, "original_identity_changed")
            require(not (old["Name"] != "/" + NAMES[role] and old["State"]["Running"]), "retained_original_running")
            self.recovery_configuration(old, source, rows)
            require(networks(old) == plan["networks"][role], "original_network_changed")
            recorded = [row["detail"] for row in rows if row["event"] == role + "_candidate"]
            require(len(recorded) <= 1, "candidate_journal_ambiguous")
            found = [item for item in items.values() if item["Id"] != source["id"]
                     and item["Config"].get("Labels", {}).get(MARKER) == journal.fingerprint
                     and item["Name"].lstrip("/") in {NAMES[role], name(role, journal.fingerprint, "staged"),
                                                             name(role, journal.fingerprint, "abandoned")}]
            require(len(found) <= 1 and (not recorded or found and found[0]["Id"] == recorded[0]),
                    "candidate_identity_unknown")
            if found:
                item = found[0]
                require(any(row["event"] == role + "_create_intent" for row in rows)
                        and item["Image"] == self.manifest["images"][role]["image"]
                        and networks(item) == plan["networks"][role], "candidate_changed")
                self.recovery_configuration(item, source, rows)
                require(item["Name"] == "/" + NAMES[role] or not item["State"]["Running"], "unexpected_candidate_running")
                candidates[role] = item["Id"]
                observations[role + "_candidate"] = {"id": item["Id"], "name": item["Name"],
                                                    "running": item["State"]["Running"],
                                                    "state": state_fingerprint(item),
                                                    "configuration": configuration(item)}
            elif any(row["event"] == role + "_create_intent" for row in rows):
                require(False, "candidate_creation_unknown")
            observations[role] = {"id": old["Id"], "name": old["Name"], "state": state_fingerprint(old),
                                  "configuration": configuration(old)}
            allowed = {source["id"]} | ({candidates[role]} if role in candidates else set())
            require(not any(item["Id"] not in allowed and item["State"]["Running"]
                            and PROJECT.fullmatch(item["Config"].get("Labels", {}).get("com.docker.compose.project", ""))
                            and item["Config"].get("Labels", {}).get("com.docker.compose.service") == role
                            for item in items.values()), "untracked_active_writer")
            reserved = {"/" + NAMES[role]} | {"/" + name(role, journal.fingerprint, phase)
                                            for phase in ("staged", "retained", "abandoned")}
            require(not any(item["Name"] in reserved and item["Id"] not in allowed for item in items.values()),
                    "recovery_name_occupied")
        excluded = list(candidates.values()) + transient
        self.recovery_transient = transient
        self.assert_peers(plan, excluded)
        proof = {"release": journal.fingerprint, "schema": revision, "observed": observations,
                 "journal_digest": digest(rows), "transient": transient, **prerequisites}
        return proof, plan, candidates

    def recovery_prerequisites(self, journal, rows, plan, items, revision):
        from scripts.credit_catalog_0137_oneoff import body
        from scripts.facial_concurrency_0135_runtime import state_fingerprint
        from scripts.login_photo_release_oneoff import owned

        observations, transient = {}, []
        migration_success = any(row["event"] == "migration_verified" for row in rows)
        for kind in ("backup", "migration"):
            intents = [row["detail"] for row in rows if row["event"] == kind + "_create_intent"]
            identities = [row["detail"] for row in rows if row["event"] == kind + "_identified"]
            require(len(intents) <= 1 and len(identities) <= 1, "oneoff_journal_ambiguous")
            if not intents:
                continue
            intent = intents[0]
            found = [item for item in items.values() if item["Name"] == "/" + intent["name"]]
            if not found:
                require(identities and any(row["event"] == kind + "_cleanup_intent" for row in rows),
                        "oneoff_creation_unknown")
                require(identities[0] not in items, "oneoff_identity_moved")
                continue
            require(len(found) == 1 and (not identities or found[0]["Id"] == identities[0]), "oneoff_identity_changed")
            item = found[0]
            command = body(kind, intent["image"], plan["database"], journal.fingerprint)
            state = owned(self.inspect, item["Id"], intent["name"], command)
            require(not state["Running"] and state["Status"] in {"created", "exited"}, "oneoff_still_active")
            if kind == "migration" and state["Status"] == "exited" and state["ExitCode"] == 0:
                migration_success = True
            transient.append(item["Id"])
            observations[kind] = {"id": item["Id"], "state": state_fingerprint(item)}
        if revision == FINAL:
            require(migration_success and any(row["event"] == "backup_verified" for row in rows),
                    "expansion_provenance_missing")
        return observations, transient, {"migration_success": migration_success}

    def recovery_configuration(self, item, source, rows):
        expected, actual = source["restart"], item["HostConfig"]["RestartPolicy"]
        temporary = actual == {"Name": "no", "MaximumRetryCount": 0} and any(
            row["event"].endswith("_stop_intent") and row["detail"] == item["Id"] for row in rows)
        require(actual == expected or temporary, "restart_policy_changed")
        normalized = copy.deepcopy(item)
        normalized["HostConfig"]["RestartPolicy"] = expected
        require(configuration(normalized) == source["configuration"], "recovery_configuration_changed")

    def restore(self, role, plan, candidate, journal):
        source = plan["roles"][role]
        original = source["id"]
        if candidate:
            self.stop_candidate(role, candidate, plan, journal)
            item = self.inspect(candidate)
            abandoned = name(role, journal.fingerprint, "abandoned")
            if item["Name"] != "/" + abandoned:
                journal.record(role + "_abandon_intent", candidate)
                self.run("rename", candidate, abandoned)
        old = self.inspect(original)
        if old["Name"] != "/" + NAMES[role]:
            require(old["Name"] == "/" + name(role, journal.fingerprint, "retained")
                    and not old["State"]["Running"], "original_restore_state_invalid")
            journal.record(role + "_restore_name_intent", original)
            self.run("rename", original, NAMES[role])
        if old["HostConfig"]["RestartPolicy"] != source["restart"]:
            journal.record(role + "_restore_policy_intent", original)
            self.run("update", "--restart=" + source["restart"]["Name"], original)
        if not old["State"]["Running"]:
            journal.record(role + "_restore_start_intent", original)
            self.run("start", original)
        self.healthy(original)
        require(configuration(self.inspect(original)) == source["configuration"], "restored_configuration_changed")
        journal.record(role + "_restored", original)

    def resume_candidate(self, role, candidate, plan, journal):
        self.verify_candidate(role, candidate, plan, journal.fingerprint, {NAMES[role]})
        journal.record(role + "_resume_candidate_intent", candidate)
        self.run("start", candidate)
        self.healthy(candidate)
