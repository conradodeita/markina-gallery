"""Par privado Nginx B1 em memória; sem instalação, CLI ou aplicação."""
from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_maintenance import MaintenanceCandidate

ROOT_TARGET = "/etc/nginx/nginx.conf"
TARGETS = {ROOT_TARGET, "/etc/nginx/mime.types", "/etc/nginx/conf.d/default.conf"}
PORT = [{"target": 80, "published": "8080", "host_ip": "127.0.0.1", "protocol": "tcp"}]
RUNTIME_PORT = {"80/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]}
NETWORKS = {"markina-gallery_internal", "npm-network"}


class MaintenanceModelError(ValueError):
    pass


@dataclass(frozen=True, repr=False)
class MaintenanceModels:
    _original_bytes: bytes = field(repr=False)
    _original: dict = field(repr=False)
    _candidate: dict = field(repr=False)
    _summary: dict = field(repr=False)

    def __repr__(self):
        return "MaintenanceModels(private_payload=True, applied=False)"

    @property
    def original_document(self):
        return deepcopy(self._original)

    @property
    def original_payload(self):
        return self._original_bytes

    @property
    def candidate_document(self):
        return deepcopy(self._candidate)

    @property
    def candidate_payload(self):
        return json.dumps(self._candidate, sort_keys=True, separators=(",", ":")).encode()

    @property
    def summary(self):
        return deepcopy(self._summary)


def _require(condition, code):
    if not condition:
        raise MaintenanceModelError(code)


def _pairs(entries):
    result = {}
    for key, value in entries:
        _require(key not in result, "b1_maintenance_model_duplicate_key")
        result[key] = value
    return result


def _service(document, image_id):
    _require(isinstance(document, dict) and set(document) == {"name", "services", "networks"}
             and document["name"] == "markina-gallery"
             and set(document["services"]) == {"nginx"}, "b1_maintenance_model_scope_invalid")
    service = document["services"]["nginx"]
    _require(service["image"] == image_id and not any(service.get(key) for key in
             ("build", "depends_on", "profiles", "pull_policy", "network_mode")),
             "b1_maintenance_model_scope_invalid")
    ports = deepcopy(service.get("ports"))
    # Compose config may add its explicit default ingress mode.
    if isinstance(ports, list):
        for port in ports:
            if isinstance(port, dict) and port.get("mode") == "ingress":
                port.pop("mode")
    _require(ports == PORT, "b1_maintenance_model_port_invalid")
    networks = document["networks"]
    _require(isinstance(networks, dict) and set(networks) == set(service["networks"])
             and {value.get("name") for value in networks.values()} <= NETWORKS
             and "markina-gallery_internal" in {value.get("name") for value in networks.values()}
             and all({"name", "external"} <= set(value) <= {"name", "external", "ipam"}
                     and value.get("ipam") in (None, {}) and value["external"] is True
                     for value in networks.values()), "b1_maintenance_model_network_invalid")
    mounts = service.get("volumes")
    _require(isinstance(mounts, list) and len(mounts) == 3
             and {mount.get("target") for mount in mounts} == TARGETS,
             "b1_maintenance_model_mount_invalid")
    for mount in mounts:
        source = mount.get("source")
        _require(mount.get("type") == "bind" and mount.get("read_only") is True
                 and (mount.get("bind") or {}).get("create_host_path") is False
                 and isinstance(source, str) and source.startswith("/")
                 and str(PurePosixPath(source)) == source
                 and ".." not in PurePosixPath(source).parts and "\x00" not in source,
                 "b1_maintenance_model_mount_invalid")
    return service


def _replace_source(document, source):
    result = deepcopy(document)
    for mount in result["services"]["nginx"]["volumes"]:
        if mount["target"] == ROOT_TARGET:
            _require(mount["source"] != source, "b1_maintenance_model_already_applied")
            mount["source"] = source
    return result


def prove_nginx_model(document, item, image):
    """Nginx-only semantic proof; never broadens public API/web guards."""
    service = _service(document, image["Id"])
    labels, state = item["Config"]["Labels"], item["State"]
    _require(item["Image"] == image["Id"]
             and labels.get("com.docker.compose.project") == "markina-gallery"
             and labels.get("com.docker.compose.service") == "nginx"
             and state.get("Running") is True and not state.get("Paused")
             and not state.get("Restarting") and state.get("Health", {}).get("Status") == "healthy"
             and item["Config"].get("StopSignal") == "SIGQUIT"
             and item["HostConfig"].get("PortBindings") == RUNTIME_PORT
             and item["NetworkSettings"].get("Ports") == RUNTIME_PORT,
             "b1_maintenance_model_runtime_invalid")
    _require(service.get("container_name") == item["Name"].lstrip("/"),
             "b1_maintenance_model_container_name_invalid")
    model_copy, item_copy = deepcopy(service), deepcopy(item)
    model_copy.pop("ports")
    item_copy["HostConfig"]["PortBindings"] = {}
    return bridge._prove_service_model_fields("nginx", model_copy, document, item_copy, image)


def prepare_maintenance_models(source_model, candidate, image, *, expected_container_id,
                               expected_image_id, expected_runtime_sha256,
                               expected_model_sha256, observe, resolve_compose, execution_sha=None):
    """Trusted callbacks must observe the pinned host and resolve Compose read-only.

    Caller retains source-file hash/provenance approval and verifies original
    bytes when installing. This function cannot attest remote paths or content.
    """
    try:
        _require(execution_sha is None or (isinstance(execution_sha, str)
                 and re.fullmatch(r"[a-f0-9]{40}", execution_sha)), "b1_maintenance_model_sha_invalid")
        _require(all(isinstance(value, str) and re.fullmatch(pattern, value) for value, pattern in (
            (expected_container_id, r"[a-f0-9]{64}"), (expected_image_id, r"sha256:[a-f0-9]{64}"),
            (expected_runtime_sha256, r"[a-f0-9]{64}"), (expected_model_sha256, r"[a-f0-9]{64}"))),
            "b1_maintenance_model_identity_invalid")
        _require(isinstance(source_model, bytes) and 0 < len(source_model) <= 1024 * 1024
                 and hashlib.sha256(source_model).hexdigest() == expected_model_sha256
                 and isinstance(candidate, MaintenanceCandidate), "b1_maintenance_model_source_invalid")
        original = json.loads(source_model, object_pairs_hook=_pairs)
        _service(original, expected_image_id)
        expected = {"container_id": expected_container_id, "image_id": expected_image_id,
                    "configuration": expected_runtime_sha256}

        def checked_observe():
            item = deepcopy(observe())
            _require(bridge.adoption_runtime_binding({"nginx": item})["nginx"] == expected
                     and image["Id"] == expected_image_id,
                     "b1_maintenance_model_runtime_changed")
            labels, state = item["Config"]["Labels"], item["State"]
            _require(labels.get("com.docker.compose.project") == "markina-gallery"
                     and labels.get("com.docker.compose.service") == "nginx"
                     and state.get("Running") is True and not state.get("Paused")
                     and not state.get("Restarting") and state.get("Health", {}).get("Status") == "healthy"
                     and item["Config"].get("StopSignal") == "SIGQUIT"
                     and item["HostConfig"].get("PortBindings") == RUNTIME_PORT
                     and item["NetworkSettings"].get("Ports") == RUNTIME_PORT,
                     "b1_maintenance_model_runtime_invalid")
            return item

        item = checked_observe()
        resolved = deepcopy(resolve_compose(source_model.decode("utf-8")))
        prove_nginx_model(resolved, item, image)
        checked_observe()
        candidate_hash = candidate.summary["candidate_sha256"]
        namespace = candidate_hash + ("-" + execution_sha if execution_sha is not None else "")
        destination = f"/var/lib/markina-gallery/b1-maintenance/{namespace}/nginx.conf"
        proposed = _replace_source(original, destination)
        resolved_candidate = deepcopy(resolve_compose(json.dumps(proposed)))
        _service(resolved_candidate, expected_image_id)
        _require(resolved_candidate == _replace_source(resolved, destination),
                 "b1_maintenance_model_resolution_changed")
        checked_observe()
        return MaintenanceModels(source_model, original, proposed, {
            **candidate.summary, **({"execution_sha": execution_sha} if execution_sha is not None else {}),
            "source_model_sha256": expected_model_sha256,
            "original_resolved_sha256": bridge.digest(resolved),
            "candidate_model_sha256": bridge.digest(proposed),
            "candidate_resolved_sha256": bridge.digest(resolved_candidate),
            "runtime_sha256": expected_runtime_sha256,
            "installation": "not_performed", "deployment_authorized": False,
        })
    except MaintenanceModelError:
        raise
    except Exception:  # noqa: BLE001 - callbacks/model errors can contain private configuration
        raise MaintenanceModelError("b1_maintenance_model_preparation_failed") from None
