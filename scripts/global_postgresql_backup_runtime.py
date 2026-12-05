"""Provas puras de identidade/modelo dos escritores B1; sem comandos mutáveis."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from decimal import InvalidOperation

from scripts import production_app_compose_bridge as bridge

WRITERS = frozenset({
    "api", "worker", "preview-adjustment-worker", "face-search-worker",
    "face-index-worker", "face-maintenance-worker",
})


def _require_writer_identity(
    service: str, item: dict, image: dict, *,
    expected_container_id: str, expected_image_id: str, expected_project: str,
) -> None:
    """Validate an explicit B1 identity before handling private configuration."""
    if (service not in WRITERS
            or not isinstance(expected_container_id, str)
            or not re.fullmatch(r"[0-9a-f]{64}", expected_container_id)
            or not isinstance(expected_image_id, str)
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", expected_image_id)
            or not isinstance(expected_project, str)
            or not re.fullmatch(r"markina-gallery(?:-[a-z0-9-]+)?", expected_project)
            or not isinstance(item, dict) or not isinstance(image, dict)):
        raise bridge.BridgeError("b1_writer_identity_invalid")
    config = item.get("Config")
    labels = config.get("Labels") if isinstance(config, dict) else None
    if (item.get("Id") != expected_container_id or item.get("Image") != expected_image_id
            or image.get("Id") != expected_image_id or not isinstance(labels, dict)
            or labels.get("com.docker.compose.service") != service
            or labels.get("com.docker.compose.project") != expected_project):
        raise bridge.BridgeError("b1_writer_identity_mismatch")


def normalize_writer_lang(service: str, item: dict) -> tuple[dict, frozenset[str]]:
    """Project the only bare Env entry a published B1 writer can carry."""
    entries = item["Config"].get("Env") or []
    if not isinstance(entries, list) or "LANG" not in entries:
        return item, frozenset()
    if service not in {"worker", "preview-adjustment-worker"} or entries.count("LANG") != 1:
        raise bridge.BridgeError("environment_contract_invalid")
    effective = [entry for entry in entries if entry != "LANG"]
    if "LANG" in bridge.environment_map(effective):
        raise bridge.BridgeError("environment_contract_ambiguous")
    return item | {"Config": item["Config"] | {"Env": effective}}, frozenset({"LANG"})


def writer_model_runtime(service: str, model: dict, item: dict) -> tuple[dict, frozenset[str]]:
    """A bare LANG must agree with the reviewed model before semantic proof."""
    effective, unset = normalize_writer_lang(service, item)
    if unset:
        environment = model.get("environment")
        if not isinstance(environment, dict) or "LANG" not in environment or environment["LANG"] is not None:
            raise bridge.BridgeError("environment_contract_invalid")
    return effective, unset


def prove_writer_model(
    service: str, document: dict, item: dict, image: dict, *,
    expected_container_id: str, expected_image_id: str, expected_project: str,
) -> str:
    """Confere o plano explícito antes de comparar campos sensíveis em memória."""
    if not isinstance(document, dict):
        raise bridge.BridgeError("b1_writer_identity_invalid")
    _require_writer_identity(service, item, image,
                             expected_container_id=expected_container_id,
                             expected_image_id=expected_image_id, expected_project=expected_project)
    services = document.get("services")
    if (document.get("name") != expected_project
            or not isinstance(services, dict) or service not in services):
        raise bridge.BridgeError("b1_writer_identity_mismatch")
    model = services[service]
    effective, unset = writer_model_runtime(service, model, item)
    return bridge._prove_service_model_fields(service, model, document, effective, image, unset_environment=unset)


@dataclass(frozen=True, repr=False)
class PreparedWriterModel:
    """Host-only private payload; default output never includes configuration."""

    _document: dict = field(repr=False)
    _summary: dict = field(repr=False)

    def __repr__(self) -> str:
        return "PreparedWriterModel(status='review_required')"

    @property
    def private_document(self) -> dict:
        """Copy for future protected host-side resolution, never GitHub/logs."""
        return deepcopy(self._document)

    @property
    def summary(self) -> dict:
        return deepcopy(self._summary)


def prepare_writer_model_adoption(
    service: str, item: dict, image: dict, *, expected_container_id: str,
    expected_image_id: str, expected_project: str, expected_runtime_sha256: str,
) -> PreparedWriterModel:
    """Prepare a proposal without I/O; installation/Compose proof remain separate."""
    _require_writer_identity(service, item, image,
                             expected_container_id=expected_container_id,
                             expected_image_id=expected_image_id, expected_project=expected_project)
    if (not isinstance(expected_runtime_sha256, str)
            or not re.fullmatch(r"[0-9a-f]{64}", expected_runtime_sha256)
            or any(not isinstance(item.get(key), dict) for key in ("Config", "HostConfig", "NetworkSettings"))
            or not isinstance(item.get("Mounts"), list) or not isinstance(image.get("Config"), dict)):
        raise bridge.BridgeError("b1_writer_adoption_context_invalid")
    state = item.get("State")
    health = state.get("Health") if isinstance(state, dict) else None
    if (not isinstance(state, dict) or state.get("Running") is not True
            or not isinstance(health, dict) or health.get("Status") != "healthy"):
        raise bridge.BridgeError("b1_writer_adoption_runtime_unhealthy")
    try:
        runtime_hash = bridge.adoption_runtime_binding({service: item})[service]["configuration"]
    except (TypeError, ValueError):
        raise bridge.BridgeError("b1_writer_adoption_context_invalid") from None
    if runtime_hash != expected_runtime_sha256:
        raise bridge.BridgeError("b1_writer_adoption_runtime_changed")
    try:
        document = bridge._adoption_document_fields(service, item, image, project=expected_project)
        document["name"] = expected_project
        semantic_hash = prove_writer_model(
            service, document, item, image, expected_container_id=expected_container_id,
            expected_image_id=expected_image_id, expected_project=expected_project,
        )
    except (KeyError, TypeError, ValueError, AttributeError, InvalidOperation):
        raise bridge.BridgeError("b1_writer_adoption_runtime_unsupported") from None
    return PreparedWriterModel(deepcopy(document), {
        "status": "review_required", "service": service, "project": expected_project,
        "container_id": expected_container_id, "image_id": expected_image_id,
        "runtime_sha256": runtime_hash, "model_sha256": bridge.digest(document),
        "semantic_sha256": semantic_hash, "compose_resolution": "pending", "installation": "not_performed",
    })


def resolve_writer_model_adoption(
    prepared: PreparedWriterModel, item: dict, image: dict, *,
    resolve_compose: Callable[[str], dict],
) -> PreparedWriterModel:
    """Verify an independent resolver result, never install or approve it."""
    if not isinstance(prepared, PreparedWriterModel) or not callable(resolve_compose):
        raise bridge.BridgeError("b1_writer_resolution_context_invalid")
    summary = prepared.summary

    def revalidate():
        try:
            current = prepare_writer_model_adoption(
                summary["service"], item, image, expected_container_id=summary["container_id"],
                expected_image_id=summary["image_id"], expected_project=summary["project"],
                expected_runtime_sha256=summary["runtime_sha256"],
            )
            if (current.private_document != prepared.private_document
                    or current.summary != summary):
                raise bridge.BridgeError("b1_writer_resolution_proposal_changed")
        except (KeyError, TypeError, ValueError, AttributeError):
            raise bridge.BridgeError("b1_writer_resolution_context_invalid") from None

    revalidate()
    try:
        resolved = resolve_compose(json.dumps(bridge._escape_compose(prepared.private_document), sort_keys=True))
    except Exception:  # noqa: BLE001 - external resolver errors may contain private stderr/configuration
        raise bridge.BridgeError("b1_writer_compose_resolution_failed") from None
    resolved = bridge._decode_compose_literals(resolved)
    revalidate()
    service = summary["service"]
    if (not isinstance(resolved, dict) or set(resolved) - {"name", "services", "networks", "volumes"}
            or not isinstance(resolved.get("services"), dict)
            or set(resolved["services"]) != {service}
            or not isinstance(resolved["services"][service], dict)
            or resolved["services"][service].get("image") != summary["image_id"]):
        raise bridge.BridgeError("b1_writer_resolved_scope_invalid")
    source = prepared.private_document
    networks = deepcopy(resolved.get("networks", {}))
    if isinstance(networks, dict):
        for network in networks.values():
            if isinstance(network, dict) and network.get("ipam") == {}:
                network.pop("ipam")  # Compose emits an empty allocation block for external networks.
    if networks != source.get("networks", {}) or resolved.get("volumes", {}) != source.get("volumes", {}):
        raise bridge.BridgeError("b1_writer_resolved_resources_changed")
    try:
        semantic = prove_writer_model(
            service, resolved, item, image, expected_container_id=summary["container_id"],
            expected_image_id=summary["image_id"], expected_project=summary["project"],
        )
        resolved_hash = bridge.digest(resolved)
    except (KeyError, TypeError, ValueError, AttributeError, InvalidOperation):
        raise bridge.BridgeError("b1_writer_resolved_model_invalid") from None
    return PreparedWriterModel(deepcopy(resolved), {
        **summary, "compose_resolution": "verified", "resolved_model_sha256": resolved_hash,
        "semantic_sha256": semantic,
    })
