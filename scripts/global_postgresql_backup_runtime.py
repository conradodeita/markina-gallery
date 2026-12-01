"""Provas puras de identidade/modelo dos escritores B1; sem comandos mutáveis."""

from __future__ import annotations

import re

from scripts import production_app_compose_bridge as bridge

WRITERS = frozenset({
    "api", "worker", "preview-adjustment-worker", "face-search-worker",
    "face-index-worker", "face-maintenance-worker",
})


def prove_writer_model(
    service: str, document: dict, item: dict, image: dict, *,
    expected_container_id: str, expected_image_id: str, expected_project: str,
) -> str:
    """Confere o plano explícito antes de comparar campos sensíveis em memória."""
    if (service not in WRITERS
            or not isinstance(expected_container_id, str)
            or not re.fullmatch(r"[0-9a-f]{64}", expected_container_id)
            or not isinstance(expected_image_id, str)
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", expected_image_id)
            or not isinstance(expected_project, str)
            or not re.fullmatch(r"markina-gallery(?:-[a-z0-9-]+)?", expected_project)
            or not isinstance(document, dict) or not isinstance(item, dict) or not isinstance(image, dict)):
        raise bridge.BridgeError("b1_writer_identity_invalid")
    config = item.get("Config")
    labels = config.get("Labels") if isinstance(config, dict) else None
    services = document.get("services")
    if (item.get("Id") != expected_container_id or item.get("Image") != expected_image_id
            or image.get("Id") != expected_image_id or not isinstance(labels, dict)
            or labels.get("com.docker.compose.service") != service
            or labels.get("com.docker.compose.project") != expected_project
            or document.get("name") != expected_project
            or not isinstance(services, dict) or service not in services):
        raise bridge.BridgeError("b1_writer_identity_mismatch")
    return bridge._prove_service_model_fields(service, services[service], document, item, image)
