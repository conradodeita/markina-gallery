"""Adaptador fixo 0133 → 0134 sobre a engine protegida, sem CLI mutável."""
from __future__ import annotations

import json
import os
import re
import time
import uuid
from copy import deepcopy

from scripts import global_postgresql_maintenance_executor as maintenance_module
from scripts import global_postgresql_writer_models as private_files
from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_host_observation import lifecycle_configuration
from scripts.global_postgresql_publication_executor import PublicationExecutor
from scripts.global_postgresql_publication_models import TARGETS
from scripts.global_postgresql_publication_program import (
    FACIALS,
    PublicationProgram,
    _prepare_publication_payload,
    require,
)
from scripts.global_postgresql_publication_state import _load_publication

PROFILE = "post-b1-ui-v1"
SCHEMA_START = "20261201_0133"
SCHEMA_FINAL = "20261204_0134"
PUBLISHED_B1_SHA = "dc3806c2c62e12ae3a4b2d02754639d3ed501efc"
MIGRATION_SHA256 = "02b38db42048fbe92e586329bb0e43af24df7940c8172ce7fb6aae3595c1450d"


def validate_published_selector(source):
    require(isinstance(source, dict) and set(source) == {"sha", "candidate", "program", "run_id"}
            and source["sha"] == PUBLISHED_B1_SHA and type(source["run_id"]) is int and source["run_id"] > 0
            and all(isinstance(source[k], str) and re.fullmatch(r"[a-f0-9]{64}", source[k])
                    for k in ("candidate", "program")))


class PostB1Program(PublicationProgram):
    @property
    def expansion_source(self):
        plan = self.payload
        require(plan.get("profile") == PROFILE and "expansion_source" not in plan
                and plan["schema_start"] == SCHEMA_START and plan["schema_final"] == SCHEMA_FINAL
                and plan.get("migration_sha256") == MIGRATION_SHA256)
        validate_published_selector(plan["published_source"])
        require(plan["sha"] != plan["published_source"]["sha"])

    def __repr__(self):
        return "PostB1Program(private_payload=True, deployment_authorized=False)"


def prepare_post_b1_program(receipt, imported, models, *, published_source, **context):
    validate_published_selector(published_source)
    require("expansion_source" not in context and receipt.target_sha != published_source["sha"])
    payload = _prepare_publication_payload(receipt, imported, models, **context,
        schema_start=SCHEMA_START, schema_final=SCHEMA_FINAL, retained_prefix="pyp-post-b1-retained-")
    result = PostB1Program(payload | {"profile": PROFILE, "published_source": deepcopy(published_source),
                                     "migration_sha256": MIGRATION_SHA256})
    _ = result.expansion_source  # validate the fixed adapter, not arbitrary schema parameters
    return result


def verify_published_origin(executor):
    """Read the existing root-owned B1 journal, never edit or resume it."""
    maintenance = executor._maintenance
    maintenance._check_lock()
    source = executor._program.payload["published_source"]
    validate_published_selector(source)
    base = maintenance_module.ROOT / (source["candidate"] + "-" + source["sha"])
    directory = base / ("publication-" + source["program"])
    for path in (maintenance_module.ROOT, base, directory):
        private_files._private_directory(path)
    old = json.loads(maintenance._read(directory / "program.json"))
    journal = json.loads(maintenance._read(directory / "journal.json"))
    require(bridge.digest(old) == source["program"] and old["sha"] == source["sha"]
            and old["schema_final"] == SCHEMA_START
            and journal["sha"] == source["sha"] and journal["fingerprint"] == source["program"]
            and journal["phase"] == "published_verified" and journal["schema_revision"] == SCHEMA_START
            and set(journal["services"]) == set(TARGETS) and set(journal["facials_resumed"]) == FACIALS
            and journal["proxy"] == maintenance._plan["binding"])
    for role, current in executor._program.payload["sources"].items():
        observed = journal["services"][role]
        require(observed["phase"] == "healthy" and observed["id"] == current["item"]["Id"]
                and observed["binding"] == current["binding"])
    for role, current in executor._program.payload["facials"].items():
        require(old["facials"][role]["item"]["Id"] == current["item"]["Id"]
                and old["facials"][role]["item"]["Image"] == current["item"]["Image"])


class PostB1Executor(PublicationExecutor):
    schema_start = SCHEMA_START
    schema_final = SCHEMA_FINAL
    program_type = PostB1Program
    directory_prefix = "post-b1-ui-"
    resource_prefix = "pyp-post-b1-"
    label_prefix = "io.pickyourpic.post-b1"
    migration_command = ("-B", "-m", "app.post_b1_ui_migration", "apply-palette")

    def _initial_sources(self):
        super()._initial_sources()
        verify_published_origin(self)

    def __repr__(self):
        return "PostB1Executor(private_program=True)"

    def _validate_resume_state(self):
        self._maintenance._check_lock()
        plan, journal = self._load()
        expected_attempts = ["maintenance_attempted", "drain_attempted", "backup_create_attempted",
            "backup_start_attempted", "backup_cleanup_attempted", "migrate_create_attempted",
            "migrate_start_attempted", "migrate_cleanup_attempted"]
        require(journal["phase"] == "schema_expanded" and journal["schema_revision"] == SCHEMA_FINAL
                and [x["phase"] for x in journal["attempts"]] == expected_attempts
                and journal.get("backup") and journal.get("expansion_source") is None
                and not journal.get("services") and not journal.get("retained")
                and not journal.get("facials_resumed") and self._schema() == SCHEMA_FINAL
                and self._config_fingerprint() == plan["backup_config_fingerprint"])
        backup = journal["backup"]
        require(isinstance(backup, dict)
                and set(backup) == {"snapshot_id", "archive_sha256", "archive_size_bytes", "validated_at"}
                and all(isinstance(backup[key], str) and re.fullmatch(r"[a-f0-9]{64}", backup[key])
                        for key in ("snapshot_id", "archive_sha256"))
                and type(backup["archive_size_bytes"]) is int and backup["archive_size_bytes"] > 0
                and isinstance(backup["validated_at"], str) and backup["validated_at"])
        verify_published_origin(self)
        counts = self._drain._observer.database_counts()
        require(all(type(counts[k]) is int and counts[k] == 0
                    for k in ("queued_or_processing", "open_transactions", "other_client_sessions")))
        self._barrier()  # actual retained proxy, original stopped writers, and all peers

    def _recovery_candidates(self, observed, journal):
        # Publication journals write the intent before Docker can create the container.
        # An unjournaled ID must match the exact name and the full service model.
        plan = self._program.payload
        sources = plan["sources"]
        records = journal.get("services", {})
        require(set(records) <= set(TARGETS))
        original_ids = set(self._maintenance._plan["peers"])
        extras = set(observed) - original_ids
        candidates = {}
        for role, source in sources.items():
            attempts = [entry for entry in journal["attempts"]
                        if entry["phase"] == f"{role}_create_attempted"]
            require(len(attempts) <= 1)
            record = records.get(role)
            if not attempts:
                require(record is None)
                continue
            require(attempts[0] == {"phase": f"{role}_create_attempted", "name": source["name"]})
            at_name = [cid for cid in extras if observed[cid]["Name"] == "/" + source["name"]]
            require(len(at_name) <= 1)
            if not at_name:
                require(record is None)
                continue
            cid = at_name[0]
            if record is not None:
                require(record["id"] == cid and record["phase"] in {"created", "healthy"})
            item = self._candidate(role, cid, healthy=False, allow_exited=True)
            require(item == observed[cid] or (
                item["State"]["Status"] == observed[cid]["State"]["Status"]
                and bridge.adoption_runtime_binding({role: item})
                == bridge.adoption_runtime_binding({role: observed[cid]})
                and item["Name"] == observed[cid]["Name"]
                and item["RestartCount"] == observed[cid]["RestartCount"]))
            candidates[role] = cid
        require(len(candidates) == len(extras) and set(candidates.values()) == extras)
        return candidates

    def recovery_inventory(self, *, approval):
        maintenance = self._maintenance
        with maintenance._guard("inventory-recovery", approval,
                                authorization_fingerprint=self._program.fingerprint):
            context = self._recovery_snapshot()
            return {"phase": "recovery_inventory_verified", "fingerprint": bridge.digest(context),
                    "sha": self._program.payload["sha"], "candidate_count": len(context["candidates"])}

    def _recovery_snapshot(self):
        maintenance = self._maintenance
        maintenance._check_lock()
        plan, journal = self._load()
        require(journal["phase"] == "refused"
                and journal.get("error_code") == "b1_publication_services_refused"
                and journal.get("schema_revision") == SCHEMA_FINAL
                and self._schema() == SCHEMA_FINAL
                and self._config_fingerprint() == plan["backup_config_fingerprint"]
                and not (self.directory / "recovery.json").exists())
        verify_published_origin(self)
        files, maintenance_journal = maintenance._load()
        require(maintenance.phase == "maintenance_verified")
        target, items = self._inspect_publication_containers()
        require(maintenance_module._binding(target) == maintenance_journal["binding"])
        observed = {item["Id"]: item for item in items if item["Id"] != target["Id"]}
        original_ids = {data["item"]["Id"] for data in
                        [*plan["sources"].values(), *plan["facials"].values()]}
        require(original_ids <= set(observed))
        for cid, expected in maintenance._plan["peers"].items():
            require(cid in observed)
            if cid not in original_ids:
                require(maintenance_module._binding(observed[cid]) == expected)
        for role, source in (plan["sources"] | plan["facials"]).items():
            item = observed[source["item"]["Id"]]
            name = item["Name"].lstrip("/")
            require(name == source["item"]["Name"].lstrip("/") or name == source.get("retained_name"))
            self._original(role, retained=name == source.get("retained_name"),
                           running=item["State"]["Running"])
        candidates = self._recovery_candidates(observed, journal)
        maintenance._verify(target, files["candidate.compose.json"], {
            **maintenance._plan["files"], maintenance_module.ROOT_TARGET:
            maintenance._plan["models"]["candidate_sha256"]}, check_syntax=False)
        maintenance._http(True)
        bindings = bridge.adoption_runtime_binding(observed)
        status = {cid: self._recovery_status(item) for cid, item in observed.items()}
        context = {"program": self._program.fingerprint, "journal": bridge.digest(journal),
                   "proxy": maintenance_journal["binding"], "bindings": bindings,
                   "status": status, "candidates": candidates, "schema": SCHEMA_FINAL}
        return context

    @staticmethod
    def _recovery_status(item):
        return {key: item["State"].get(key) for key in ("StartedAt", "FinishedAt", "Status", "ExitCode")} | {
            "name": item["Name"], "restarts": item.get("RestartCount")}

    def _recovered_peers(self, context, parked):
        plan = self._program.payload
        proxy, items = self._inspect_publication_containers()
        observed = {item["Id"]: item for item in items if item["Id"] != proxy["Id"]}
        require(set(observed) == set(context["bindings"]))
        originals = {source["item"]["Id"] for source in [*plan["sources"].values(), *plan["facials"].values()]}
        changes = set(parked) | originals
        for cid, item in observed.items():
            binding = maintenance_module._binding(item)
            if cid in parked:
                require(binding == parked[cid]["binding"] and item["Name"] == parked[cid]["name"]
                        and item["State"]["Status"] in {"created", "exited"} and item["State"]["Running"] is False)
            elif cid not in changes:
                require(binding == context["bindings"][cid]
                        and self._recovery_status(item) == context["status"][cid])
        for role in plan["sources"] | plan["facials"]:
            self._original(role, retained=False, running=True)
        require(self._schema() == SCHEMA_FINAL)
        return proxy, bridge.adoption_runtime_binding(observed)

    def recover(self, *, approval, timeout_seconds=120):
        maintenance = self._maintenance
        with maintenance._guard("apply-recovery", approval, authorization_fingerprint=approval):
            require(type(timeout_seconds) is int and 0 < timeout_seconds <= 300)
            context = self._recovery_snapshot()
            require(bridge.digest(context) == approval)
            journal_path = self.directory / "recovery.json"
            record = {"phase": "started", "fingerprint": approval, "program": context["program"],
                      "source_journal": context["journal"], "attempts": []}

            def save(first=False):
                value = json.dumps(record, sort_keys=True).encode()
                if first:
                    bridge._write_private_file(journal_path, value)
                else:
                    path = journal_path.with_name(".recovery-" + uuid.uuid4().hex)
                    bridge._write_private_file(path, value)
                    os.replace(path, journal_path)
                private_files._sync_directory(self.directory)

            def attempt(action, *args):
                maintenance._check_lock()
                require(bridge.digest(self._load()[1]) == context["journal"])
                record["attempts"].append({"action": action, "arguments": list(args)})
                save()
                maintenance._docker(list(args), timeout=timeout_seconds)

            save(first=True)
            try:
                parked = {}
                for role, cid in sorted(context["candidates"].items()):
                    item = self._candidate(role, cid, healthy=False, allow_exited=True)
                    require(maintenance_module._binding(item) == context["bindings"][cid]
                            and self._recovery_status(item) == context["status"][cid])
                    if item["State"]["Running"]:
                        attempt("stop-candidate", "stop", "--timeout", "-1", cid)
                        item = self._candidate(role, cid, healthy=False, allow_exited=True)
                        require(item["State"]["Status"] == "exited" and item["State"]["ExitCode"] in {0, 143})
                    name = "pyp-post-b1-failed-" + role + "-" + cid[:12]
                    attempt("park-candidate", "rename", cid, name)
                    current = self._inspect(cid)
                    require(current["Name"] == "/" + name and current["Image"] == item["Image"]
                            and not current["State"]["Running"]
                            and current["RestartCount"] == item["RestartCount"]
                            and lifecycle_configuration(current) == lifecycle_configuration(item))
                    parked[cid] = {"binding": maintenance_module._binding(current), "name": current["Name"]}

                plan = self._program.payload
                for role, source in (plan["sources"] | plan["facials"]).items():
                    cid = source["item"]["Id"]
                    item = self._inspect(cid)
                    renamed = item["Name"] != source["item"]["Name"]
                    self._original(role, retained=renamed, running=item["State"]["Running"])
                    if renamed:
                        require(not item["State"]["Running"])
                        attempt("restore-original-name", "rename", cid, source["name"])
                    if not item["State"]["Running"]:
                        self._original(role, retained=False, running=False)
                        attempt("start-original", "start", cid)
                        deadline = time.monotonic() + timeout_seconds
                        while True:
                            item = self._inspect(cid)
                            require(time.monotonic() < deadline and item["State"]["Running"]
                                    and not item["State"]["OOMKilled"] and not item["State"]["Restarting"]
                                    and item["RestartCount"] == source["item"]["RestartCount"])
                            if item["State"].get("Health", {}).get("Status") == "healthy":
                                break
                            time.sleep(1)
                    self._original(role, retained=False, running=True)

                target, peers = self._recovered_peers(context, parked)
                require(maintenance_module._binding(target) == context["proxy"])
                record["phase"] = "proxy_reverse_attempted"
                record["peer_digest"] = bridge.digest(peers)
                save()
                result = maintenance._reverse_for_recovery(self, context, parked, peers,
                                                           approval=approval, timeout_seconds=timeout_seconds)
                require(result["phase"] == "restored_verified" and self._recovered_peers(context, parked)[1] == peers)
                record["phase"] = "recovered_verified"
                save()
                return {"phase": record["phase"], "sha": plan["sha"], "fingerprint": approval}
            except (Exception, KeyboardInterrupt, SystemExit):  # noqa: BLE001 - preserve refused recovery evidence
                record["phase"] = "refused"
                save()
                raise ValueError("post_b1_recovery_refused") from None

    def preflight(self, **arguments):
        if self._load()[1]["phase"] != "schema_expanded":
            return super().preflight(**arguments)
        with self._maintenance._guard("preflight-publication", arguments["approval"],
                                      authorization_fingerprint=self._program.fingerprint):
            self._validate_evidence(arguments["compatibility_evidence"], arguments["restore_evidence"], arguments["authenticate"])
            self._validate_resume_state()
            return {"phase": "preflight_verified", "sha": self._program.payload["sha"],
                    "fingerprint": self._program.fingerprint, "read_only": True}

    def publish_services(self, *, approval, timeout_seconds=180):
        run_id = getattr(self, "_publication_run_id", None)
        if run_id is None:
            return super().publish_services(approval=approval, timeout_seconds=timeout_seconds)
        with self._maintenance._guard("publish-services", approval,
                                      authorization_fingerprint=self._program.fingerprint):
            journal = self._load()[1]
            require(journal["phase"] == "schema_expanded" and "publication_run_id" not in journal)
            self._record("schema_expanded", publication_run_id=run_id)
            return super().publish_services(approval=approval, timeout_seconds=timeout_seconds)

    def execute(self, *, approval, compatibility_evidence, restore_evidence, authenticate,
                data_timeout_seconds=1800, service_timeout_seconds=180, proxy_timeout_seconds=120):
        if self._load()[1]["phase"] != "schema_expanded":
            return super().execute(approval=approval, compatibility_evidence=compatibility_evidence,
                restore_evidence=restore_evidence, authenticate=authenticate, data_timeout_seconds=data_timeout_seconds,
                service_timeout_seconds=service_timeout_seconds, proxy_timeout_seconds=proxy_timeout_seconds)
        with self._maintenance._guard("execute-publication", approval,
                                      authorization_fingerprint=self._program.fingerprint):
            require(type(service_timeout_seconds) is int and 0 < service_timeout_seconds <= 600
                    and type(proxy_timeout_seconds) is int and 0 < proxy_timeout_seconds <= 300)
            self.preflight(approval=approval, compatibility_evidence=compatibility_evidence,
                           restore_evidence=restore_evidence, authenticate=authenticate)
            self.publish_services(approval=approval, timeout_seconds=service_timeout_seconds)
            return self.reopen(approval=approval, timeout_seconds=proxy_timeout_seconds)


def load_prepared_post_b1(*, target_sha, candidate_sha256, program_fingerprint, authorize, recovery=False):
    return _load_publication(target_sha=target_sha, candidate_sha256=candidate_sha256,
        program_fingerprint=program_fingerprint, authorize=authorize,
        program_type=PostB1Program, executor_type=PostB1Executor, resume_schema=SCHEMA_FINAL, recovery=recovery)
