"""Programa privado da publicação inicial B1; preparação sem I/O ou deploy."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field

from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_backup_release import verify_imported_bundle_images
from scripts.global_postgresql_host_observation import lifecycle_configuration
from scripts.global_postgresql_publication_models import (
    TARGETS,
    PublicationModels,
    publication_environment,
)

SCHEMA_START = "20261113_0126"
SCHEMA_FINAL = "20261201_0133"
FACIALS = frozenset({"face-search-worker", "face-index-worker", "face-maintenance-worker"})
FLAGS = ("GLOBAL_POSTGRESQL_BACKUP_ENABLED", "GLOBAL_POSTGRESQL_SELECTIVE_RESTORE_DISPATCH_ENABLED")


class PublicationProgramError(ValueError):
    pass


def require(condition):
    if not condition:
        raise PublicationProgramError("b1_publication_program_invalid")


@dataclass(frozen=True, repr=False)
class PublicationProgram:
    _payload: dict = field(repr=False)

    def __repr__(self):
        return "PublicationProgram(private_payload=True, deployment_authorized=False)"

    @property
    def payload(self):
        return deepcopy(self._payload)

    @property
    def fingerprint(self):
        return bridge.digest(self._payload)

    @property
    def summary(self):
        return {"fingerprint": self.fingerprint, "sha": self._payload["sha"],
                "bundle_sha256": self._payload["bundle_sha256"], "status": "review_required",
                "services": list(TARGETS), "retained_originals": True,
                "migration_authorized": False, "deployment_authorized": False}


def prepare_publication_program(receipt, imported, models, *, maintenance_fingerprint,
                                 drain_fingerprint, originals, facial_originals,
                                 compatibility_digest, restore_evidence_digest, backup_config_fingerprint):
    """Caller must authenticate compatibility/restore evidence, not just hashes.

    Root execution later checks those protected evidences against this program;
    this pure result alone never authorizes publication or claims compatibility.
    """
    try:
        import re
        verified = dict(verify_imported_bundle_images(receipt, imported))
        require(isinstance(models, PublicationModels) and set(originals) == set(TARGETS)
                and set(facial_originals) == FACIALS)
        require(all(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) for value in
                    (maintenance_fingerprint, drain_fingerprint, compatibility_digest, restore_evidence_digest,
                     backup_config_fingerprint)))
        summary, documents = models.summary, models.documents
        require(summary["sha"] == receipt.target_sha and summary["bundle_sha256"] == receipt.bundle_sha256
                and summary["run_id"] == receipt.run_id)
        sources, facial_sources = {}, {}
        for role in TARGETS:
            item = originals[role]
            binding = bridge.adoption_runtime_binding({role: item})[role]
            require(binding == summary["bindings"][role]
                    and item["State"].get("Running") is True
                    and item["State"].get("Health", {}).get("Status") == "healthy")
            document = bridge._decode_compose_literals(documents[role])
            model = document["services"][role]
            env, _unset = publication_environment(role, model, item)
            require(all(env.get(flag, "false").lower() in {"false", "0", "off", ""} for flag in FLAGS)
                    and model["image"] == verified[TARGETS[role]]
                    and not item["HostConfig"].get("AutoRemove"))
            name = item["Name"].lstrip("/")
            require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", name))
            if role == "web":
                require(item["Config"].get("StopSignal", "SIGTERM") == "SIGTERM")
            sources[role] = {"item": deepcopy(item), "binding": binding,
                             "lifecycle": lifecycle_configuration(item), "name": name,
                             "retained_name": "pyp-b1-retained-" + role + "-" + item["Id"][:12],
                             "model": documents[role]}
        for role in FACIALS:
            item = facial_originals[role]
            labels = item["Config"]["Labels"]
            require(isinstance(item["Id"], str) and re.fullmatch(r"[a-f0-9]{64}", item["Id"])
                    and isinstance(item["Image"], str) and re.fullmatch(r"sha256:[a-f0-9]{64}", item["Image"])
                    and labels.get("com.docker.compose.service") == role
                    and re.fullmatch(r"markina-gallery(?:-[a-z0-9-]+)?", labels.get("com.docker.compose.project", ""))
                    and item["State"].get("Running") is True
                    and item["State"].get("Health", {}).get("Status") == "healthy")
            facial_sources[role] = {"item": deepcopy(item), "lifecycle": lifecycle_configuration(item)}
        require(len({source["item"]["Id"] for source in [*sources.values(), *facial_sources.values()]}) == 7)
        return PublicationProgram({"version": 1, "sha": receipt.target_sha, "run_id": receipt.run_id,
            "bundle_sha256": receipt.bundle_sha256, "source_manifest_sha256": receipt.source_manifest_sha256,
            "images": verified, "maintenance": maintenance_fingerprint, "drain": drain_fingerprint,
            "compatibility_digest": compatibility_digest, "restore_evidence_digest": restore_evidence_digest,
            "backup_config_fingerprint": backup_config_fingerprint,
            "schema_start": SCHEMA_START, "schema_final": SCHEMA_FINAL,
            "sources": sources, "facials": facial_sources})
    except PublicationProgramError:
        raise
    except Exception:  # noqa: BLE001 - private source metadata never enters errors
        raise PublicationProgramError("b1_publication_program_preparation_failed") from None
