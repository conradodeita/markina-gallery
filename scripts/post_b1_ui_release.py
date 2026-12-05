"""Adaptador fixo 0133 → 0134 sobre a engine protegida, sem CLI mutável."""
from __future__ import annotations

import json
import re
from copy import deepcopy

from scripts import global_postgresql_maintenance_executor as maintenance_module
from scripts import global_postgresql_writer_models as private_files
from scripts import production_app_compose_bridge as bridge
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

    def preflight(self, **arguments):
        if self._load()[1]["phase"] != "schema_expanded":
            return super().preflight(**arguments)
        with self._maintenance._guard("preflight-publication", arguments["approval"],
                                      authorization_fingerprint=self._program.fingerprint):
            self._validate_evidence(arguments["compatibility_evidence"], arguments["restore_evidence"], arguments["authenticate"])
            self._validate_resume_state()
            return {"phase": "preflight_verified", "sha": self._program.payload["sha"],
                    "fingerprint": self._program.fingerprint, "read_only": True}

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


def load_prepared_post_b1(*, target_sha, candidate_sha256, program_fingerprint, authorize):
    return _load_publication(target_sha=target_sha, candidate_sha256=candidate_sha256,
        program_fingerprint=program_fingerprint, authorize=authorize,
        program_type=PostB1Program, executor_type=PostB1Executor, resume_schema=SCHEMA_FINAL)
