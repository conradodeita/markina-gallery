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
from scripts.global_postgresql_publication_program import PublicationProgram, require
from scripts.nginx_compose_provenance import private_read


class PublicationStateError(ValueError):
    pass


def load_prepared_publication(*, target_sha, candidate_sha256, program_fingerprint, authorize):
    """The protected caller owns CI/main/environment authentication.

    All selectors are full digests, never paths. The receipt is recreated from
    the actual cached bundle; caller JSON cannot manufacture its provenance.
    Returning a private executor does not authorize or run its data phase.
    """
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
            require(maintenance.phase == "prepared")
            maintenance._collect()
            publication_directory = directory / ("publication-" + program_fingerprint)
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
            executor = PublicationExecutor(PublicationProgram(payload), maintenance, drain, receipt)
            require(executor.directory == publication_directory)
            _, journal = executor._load()
            require(journal["phase"] == "prepared" and journal["attempts"] == [])
            inspections = {target: json.loads(maintenance._docker(["image", "inspect", image]))
                           for target, image in payload["images"].items()}
            verify_imported_bundle_images(receipt, inspections)
            executor._initial_sources()
            require(executor._schema() == payload["schema_start"]
                    and executor._config_fingerprint() == payload["backup_config_fingerprint"])
            return executor
    except (Exception, KeyboardInterrupt, SystemExit):  # noqa: BLE001 - private state/errors never enter public output
        raise PublicationStateError("b1_publication_state_refused") from None
