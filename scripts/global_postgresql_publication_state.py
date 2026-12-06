"""Reconstituição root de estado B1; sem CLI, instalação ou mutação Docker."""
from __future__ import annotations

import json
import os
import re
import sys

from scripts import global_postgresql_maintenance_executor as maintenance_module
from scripts import global_postgresql_writer_models as private_files
from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_backup_release import (
    verify_imported_bundle_images,
    verify_release_bundle,
)
from scripts.global_postgresql_host_drain import HostDrain
from scripts.global_postgresql_host_observation import HostObservation
from scripts.global_postgresql_publication_executor import PublicationExecutor
from scripts.global_postgresql_publication_program import (
    SCHEMA_FINAL,
    SCHEMA_START,
    PublicationProgram,
    require,
    validate_expansion_source,
)
from scripts.nginx_compose_provenance import private_read


class PublicationStateError(ValueError):
    pass


def _same_original_proxy(old_plan, restored, current):
    prior = restored["binding"]
    binding = current["binding"]
    model_keys = ("source_model_sha256", "original_resolved_sha256")
    return (prior["image_id"] == old_plan["binding"]["image_id"] == binding["image_id"]
            and (prior["container_id"] != binding["container_id"] or prior == binding)
            and all(old_plan[key] == current[key] for key in ("files", "networks"))
            and maintenance_module._canonical_projection(old_plan["projection"])
                == maintenance_module._canonical_projection(current["projection"])
            and all(old_plan["models"][key] == current["models"][key] for key in model_keys))


def verify_prior_expansion(executor, source):
    """Read only protected historical files under the existing release lock."""
    validate_expansion_source(source)
    maintenance = executor._maintenance
    maintenance._check_lock()
    root = maintenance_module.ROOT
    directory = root / (source["candidate"] + "-" + source["sha"])
    publication = directory / ("publication-" + source["program"])
    for item in (root, directory, publication):
        private_files._private_directory(item)
    old_plan = json.loads(maintenance._read(directory / "plan.json"))
    old_maintenance = json.loads(maintenance._read(directory / "journal.json"))
    old_program = json.loads(maintenance._read(publication / "program.json"))
    old_journal = json.loads(maintenance._read(publication / "journal.json"))
    old_drain = json.loads(maintenance._read(publication / "drain.json"))
    require(bridge.digest(old_program) == source["program"] and old_program["sha"] == source["sha"]
            and old_program["schema_start"] == SCHEMA_START and old_program["schema_final"] == SCHEMA_FINAL
            and bridge.digest(old_plan) == old_program["maintenance"]
            and old_plan["sha"] == source["sha"] and old_plan["models"]["candidate_sha256"] == source["candidate"]
            and old_maintenance["sha"] == source["sha"]
            and old_maintenance["fingerprint"] == old_program["maintenance"]
            and old_maintenance["phase"] == "restored_verified" and old_maintenance["maintenance_verified"] is False
            and _same_original_proxy(old_plan, old_maintenance, maintenance._plan)
            and bridge.digest(old_drain) == old_program["drain"] and old_drain["maintenance"] == old_program["maintenance"]
            and old_drain["observer"]["db"] == executor._drain.private_context["observer"]["db"]
            and old_program["backup_config_fingerprint"] == executor._program.payload["backup_config_fingerprint"])
    for key in ("sources", "facials"):
        current = executor._program.payload[key]
        require(old_program[key].keys() == current.keys()
                and all(old_program[key][role]["item"]["Id"] == actual["item"]["Id"]
                        and old_program[key][role]["lifecycle"] == actual["lifecycle"] for role, actual in current.items()))
    require(old_journal["fingerprint"] == source["program"] and old_journal["sha"] == source["sha"]
            and old_journal["phase"] == "refused" and old_journal["error_code"] == "b1_publication_services_refused"
            and old_journal["schema_revision"] == SCHEMA_FINAL and not old_journal.get("services")
            and not old_journal.get("retained") and not old_journal.get("facials_resumed")
            and [attempt["phase"] for attempt in old_journal["attempts"]] == [
                "maintenance_attempted", "drain_attempted", "backup_create_attempted", "backup_start_attempted",
                "backup_cleanup_attempted", "migrate_create_attempted", "migrate_start_attempted", "migrate_cleanup_attempted",
            ])
    backup = old_journal["backup"]
    require(isinstance(backup, dict) and set(backup) == {"snapshot_id", "archive_sha256", "archive_size_bytes", "validated_at"}
            and all(isinstance(backup[key], str) and re.fullmatch(r"[a-f0-9]{64}", backup[key])
                    for key in ("snapshot_id", "archive_sha256"))
            and type(backup["archive_size_bytes"]) is int and backup["archive_size_bytes"] > 0
            and bridge.digest(backup) == source["backup_digest"])
    return backup


def load_prepared_publication(*, target_sha, candidate_sha256, program_fingerprint, authorize):
    """The protected caller owns CI/main/environment authentication.

    All selectors are full digests, never paths. The receipt is recreated from
    the actual cached bundle; caller JSON cannot manufacture its provenance.
    Returning a private executor does not authorize or run its data phase.
    """
    return _load_publication(target_sha=target_sha, candidate_sha256=candidate_sha256,
        program_fingerprint=program_fingerprint, authorize=authorize,
        program_type=PublicationProgram, executor_type=PublicationExecutor)


def _load_publication(*, target_sha, candidate_sha256, program_fingerprint, authorize,
                      program_type, executor_type, resume_schema=None, recovery=False):
    """Shared protected cache loader; public adapters select fixed types."""
    try:
        require(sys.platform == "linux" and os.geteuid() == os.getegid() == 0 and callable(authorize)
                and isinstance(target_sha, str) and re.fullmatch(r"[a-f0-9]{40}", target_sha)
                and all(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value)
                        for value in (candidate_sha256, program_fingerprint)))
        root = maintenance_module.ROOT
        private_files._private_directory(root)
        versioned = root / (candidate_sha256 + "-" + target_sha)
        directory = versioned if versioned.exists() else root / candidate_sha256
        private_files._private_directory(directory)
        maintenance = maintenance_module.MaintenanceExecutor(json.loads(private_read(directory / "plan.json")),
                                                             authorize=authorize)
        require(maintenance.directory == directory and maintenance._plan["sha"] == target_sha)
        with maintenance._guard("load-publication", program_fingerprint,
                                authorization_fingerprint=program_fingerprint):
            maintenance._load()
            prepared = maintenance.phase == "prepared"
            require((not recovery and prepared) or (resume_schema is not None
                    and maintenance.phase == "maintenance_verified"))
            if prepared:
                maintenance._collect()
            publication_directory = directory / (executor_type.directory_prefix + program_fingerprint)
            private_files._private_directory(publication_directory)
            payload = json.loads(maintenance._read(publication_directory / "program.json"))
            require(bridge.digest(payload) == program_fingerprint and payload["sha"] == target_sha
                    and payload["maintenance"] == maintenance.fingerprint)
            context = json.loads(maintenance._read(publication_directory / "drain.json"))
            context_keys = {"maintenance", "observer", "networks", "handlers", "models", "mode"}
            require(bridge.digest(context) == payload["drain"]
                    and set(context) in (context_keys, context_keys | {"retained_peers"})
                    and context["maintenance"] == maintenance.fingerprint)
            observer = HostObservation(context["observer"], context["networks"], context["handlers"],
                                       retained_peers=context.get("retained_peers"))
            drain = HostDrain(maintenance, observer, context["models"], mode=context["mode"])
            cache = root / "bundles"
            private_files._private_directory(cache)
            digest = payload["bundle_sha256"]
            require(isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest))
            bundle = cache / (digest + ".bundle")
            bridge._validate_tree_no_symlink(bundle)
            bridge._root_metadata(bundle, mode=0o600)
            receipt = verify_release_bundle(bundle, expected_sha=target_sha, run_id=payload["run_id"],
                source_manifest_sha256=payload["source_manifest_sha256"], expected_bundle_sha256=digest)
            executor = executor_type(program_type(payload), maintenance, drain, receipt)
            require(executor.directory == publication_directory)
            _, journal = executor._load()
            require((prepared and journal["phase"] == "prepared" and journal["attempts"] == [])
                    or (not prepared and journal["phase"] == "schema_expanded"
                        and journal["schema_revision"] == resume_schema and not recovery)
                    or (recovery and not prepared and journal["phase"] == "refused"
                        and journal["schema_revision"] == resume_schema))
            inspections = {target: json.loads(maintenance._docker(["image", "inspect", image]))
                           for target, image in payload["images"].items()}
            verify_imported_bundle_images(receipt, inspections)
            if prepared:
                executor._initial_sources()
                require(executor._schema() == payload["schema_start"]
                        and executor._config_fingerprint() == payload["backup_config_fingerprint"])
            elif not recovery:
                executor._validate_resume_state()
            return executor
    except (Exception, KeyboardInterrupt, SystemExit):  # noqa: BLE001 - private state/errors never enter public output
        raise PublicationStateError("b1_publication_state_refused") from None
