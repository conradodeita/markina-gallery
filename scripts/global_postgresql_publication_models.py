"""Candidatos privados B1; preparação pura não declara compatibilidade/deploy."""
from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass, field

from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_backup_release import verify_imported_bundle_images
from scripts.global_postgresql_backup_runtime import (
    _require_writer_identity,
    normalize_writer_lang,
    writer_model_runtime,
)

TARGETS = {"api": "api", "web": "web", "worker": "backup-worker",
           "preview-adjustment-worker": "backup-worker"}
MANAGED_LABELS = {"org.opencontainers.image.revision", "com.markina-gallery.build-target"}


class PublicationModelError(ValueError):
    pass


def require(condition):
    if not condition:
        raise PublicationModelError("b1_publication_model_evidence_invalid")


def publication_environment(role, model, original):
    """Only preserve an originally absent LANG on the two B1 workers."""
    values = model["environment"]
    require(isinstance(values, dict))
    unset = frozenset(key for key, value in values.items() if value is None)
    effective, inherited_unset = normalize_writer_lang(role, original)
    original_env = bridge.environment_map(effective["Config"].get("Env") or [])
    require(not unset or (role in {"worker", "preview-adjustment-worker"}
                         and unset == {"LANG"} and "LANG" not in original_env))
    require(not inherited_unset or values.get("LANG") is None)
    return bridge.environment_map({key: value for key, value in values.items() if key not in unset}), unset


@dataclass(frozen=True, repr=False)
class PublicationModels:
    _documents: dict = field(repr=False)
    _summary: dict = field(repr=False)

    def __repr__(self):
        return "PublicationModels(private_payload=True, status='review_required')"

    @property
    def documents(self):
        return deepcopy(self._documents)

    @property
    def summary(self):
        return deepcopy(self._summary)


def prepare_publication_models(receipt, imported_images, originals, expected):
    """Originals: role->{item,image,document}; all payloads stay in trusted memory.

    The caller authenticates original source provenance and receipt, resolves
    candidate Compose, and later proves runtime/schema compatibility separately.
    """
    try:
        images = dict(verify_imported_bundle_images(receipt, imported_images))
        require(isinstance(originals, dict) and set(originals) == set(TARGETS)
                and isinstance(expected, dict) and set(expected) == set(TARGETS))
        documents, bindings = {}, {}
        for role, target in TARGETS.items():
            pair, binding = originals[role], expected[role]
            require(isinstance(pair, dict) and set(pair) == {"item", "image", "document"}
                    and isinstance(binding, dict)
                    and set(binding) == {"container_id", "image_id", "configuration", "project"})
            require(all(isinstance(binding[key], str) and re.fullmatch(pattern, binding[key])
                        for key, pattern in (("container_id", r"[a-f0-9]{64}"),
                                             ("image_id", r"sha256:[a-f0-9]{64}"),
                                             ("configuration", r"[a-f0-9]{64}"),
                                             ("project", r"markina-gallery(?:-[a-z0-9-]+)?"))))
            item, image, source = pair["item"], pair["image"], pair["document"]
            actual = bridge.adoption_runtime_binding({role: item})[role]
            require(actual == {key: binding[key] for key in actual}
                    and item["State"].get("Running") is True
                    and item["State"].get("Health", {}).get("Status") == "healthy"
                    and source.get("name") == binding["project"] and set(source["services"]) == {role})
            if role == "web":
                labels = item["Config"]["Labels"]
                require(re.fullmatch(r"markina-gallery(?:-[a-z0-9-]+)?", binding["project"])
                        and image["Id"] == item["Image"] and labels.get("com.docker.compose.service") == role
                        and labels.get("com.docker.compose.project") == binding["project"])
            else:
                _require_writer_identity(role, item, image, expected_container_id=binding["container_id"],
                    expected_image_id=binding["image_id"], expected_project=binding["project"])
            source_model = source["services"][role]
            effective, source_unset = writer_model_runtime(role, source_model, item)
            bridge._prove_service_model_fields(role, source_model, source, effective, image,
                                               unset_environment=source_unset)
            # Use the effective environment for proofs and the replacement;
            # the original binding above still includes the raw Docker entry.
            canonical = bridge._adoption_document_fields(
                role, effective, image, project=binding["project"], unset_environment=source_unset,
            )
            canonical["name"] = binding["project"]
            bridge._prove_service_model_fields(role, canonical["services"][role], canonical, effective, image,
                                               unset_environment=source_unset)
            replacement = bridge.replacement_document(role, canonical, effective, images[target], receipt.target_sha)
            model = replacement["services"][role]
            old_env = bridge.environment_map(effective["Config"].get("Env") or [])
            new_image = imported_images[target][0]["Config"]
            added_env = set(bridge.environment_map(new_image.get("Env") or [])) - set(old_env)
            require(not added_env or (role in {"worker", "preview-adjustment-worker"} and added_env == {"LANG"}))
            if added_env:
                model["environment"]["LANG"] = None
            require(set(new_image.get("ExposedPorts") or {}) <= set(item["Config"].get("ExposedPorts") or {})
                    and not new_image.get("Volumes")
                    and not (set(new_image["Labels"]) - set(item["Config"].get("Labels") or {}) - MANAGED_LABELS)
                    and (bool(item["Config"].get("User")) or not new_image.get("User"))
                    and (bool(item["Config"].get("WorkingDir")) or not new_image.get("WorkingDir")))
            old_health = item["Config"].get("Healthcheck") or {}
            require(all(bool(old_health.get(key)) or not value
                        for key, value in (new_image.get("Healthcheck") or {}).items()))
            # Docker treats an omitted stop signal as SIGTERM. Pin the effective
            # old default explicitly so a new image cannot introduce SIGQUIT.
            model["stop_signal"] = item["Config"].get("StopSignal") or "SIGTERM"
            if role in {"worker", "preview-adjustment-worker"} and "APP_VERSION" in old_env:
                model["environment"]["APP_VERSION"] = receipt.target_sha
            for label in MANAGED_LABELS:
                require(label in new_image["Labels"])
                model["labels"][label] = new_image["Labels"][label]
            documents[role] = bridge._escape_compose(replacement)
            bindings[role] = actual
        require(len({binding["container_id"] for binding in bindings.values()}) == len(TARGETS))
        return PublicationModels(documents, {
            "status": "review_required", "sha": receipt.target_sha, "run_id": receipt.run_id,
            "bundle_sha256": receipt.bundle_sha256, "bindings": bindings,
            "models": {role: bridge.digest(document) for role, document in documents.items()},
            "candidate_images": {role: images[target] for role, target in TARGETS.items()},
            "compose_resolution": "pending", "schema_compatibility": "pending",
            "services_modified": False, "deployment_authorized": False,
        })
    except PublicationModelError:
        raise
    except Exception:  # noqa: BLE001 - private source/image metadata must not escape in errors
        raise PublicationModelError("b1_publication_model_preparation_failed") from None
