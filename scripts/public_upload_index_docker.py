"""Identity-bound Docker operations for the upload indexer only."""

from __future__ import annotations

import json
import re
import time
from copy import deepcopy

from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_backup_runtime import (
    prepare_writer_model_adoption,
    resolve_writer_model_adoption,
)
from scripts.global_postgresql_host_observation import lifecycle_configuration
from scripts.owner_wallet_release_docker import WalletDockerEffects
from scripts.owner_wallet_release_stage import docker
from scripts.public_upload_index_stage import (
    REVISION_LABEL,
    ROLE,
    TARGET_LABEL,
    require,
)
from scripts.web_only_release_contract import HEX

PROJECT = "markina-gallery"
INDEX_NAME = "markina-gallery-face-index-worker-1"
INDEX_ID = "21b815eb4c7403c21ed861ce583703bd4f21776fb871ae2fecd2460ce3e9bbcf"
RUNTIME_DIGEST = "c66a506de89f4caa8aa591c66f585a49f5d4f606a32aeae01c5dd70a56236dff"
MARKER = "io.pickyourpic.public-upload-0135"


def compose_resolution(content: str) -> dict:
    return json.loads(docker(
        "compose", "--env-file", "/dev/null", "-p", PROJECT, "--project-directory",
        "/opt/markina-gallery/docker", "-f", "-", "config", "--format", "json",
        data=content.encode(),
    ))


def prepare(original: dict, old_image: dict, candidate: dict, revision: str) -> tuple[dict, dict]:
    require(original.get("Name") == "/" + INDEX_NAME, "original_name_changed")
    model = prepare_writer_model_adoption(
        ROLE, original, old_image, expected_container_id=INDEX_ID,
        expected_image_id=old_image["Id"], expected_project=PROJECT,
        expected_runtime_sha256=RUNTIME_DIGEST,
    )
    model = resolve_writer_model_adoption(model, original, old_image, resolve_compose=compose_resolution)
    document = bridge.replacement_document(ROLE, model.private_document, original, candidate["Id"], revision)
    service = document["services"][ROLE]
    service["stop_signal"] = original["Config"].get("StopSignal") or "SIGTERM"
    for label in (TARGET_LABEL, REVISION_LABEL):
        service["labels"][label] = candidate["Config"]["Labels"][label]

    projected = deepcopy(original)
    projected["Image"] = candidate["Id"]
    projected["Config"]["Labels"].update(service["labels"])
    projected["Config"]["StopSignal"] = service["stop_signal"]
    bridge._prove_service_model_fields(ROLE, service, document, projected, candidate)
    normalized = bridge._decode_compose_literals(compose_resolution(json.dumps(bridge._escape_compose(document))))
    require(set(normalized["services"]) == {ROLE}, "replacement_compose_scope_changed")
    bridge._prove_service_model_fields(ROLE, normalized["services"][ROLE], normalized, projected, candidate)
    body = deepcopy(projected["Config"])
    body.update(Image=candidate["Id"], HostConfig=deepcopy(original["HostConfig"]))
    endpoints = {}
    for key, options in service["networks"].items():
        name = document["networks"][key]["name"]
        require(len(original["NetworkSettings"]["Networks"]) == 1, "original_network_scope_changed")
        network_id = original["NetworkSettings"]["Networks"][name]["NetworkID"]
        network, = json.loads(docker("network", "inspect", name))
        require(network["Name"] == name and network["Id"] == network_id, "network_changed")
        endpoints[name] = {"NetworkID": network_id, "Aliases": options.get("aliases", [])}
        if options.get("gw_priority"):
            endpoints[name]["GwPriority"] = options["gw_priority"]
    body["NetworkingConfig"] = {"EndpointsConfig": endpoints}
    source = {
        "original": bridge.adoption_runtime_binding({ROLE: original})[ROLE],
        "original_lifecycle": lifecycle_configuration(original),
        "candidate_image": candidate["Id"],
        "model_digest": bridge.digest(document),
        "runtime": model.summary,
    }
    return source, {"name": INDEX_NAME, "body": body, "document": document, "image": candidate}


class IndexEffects(WalletDockerEffects):
    def replace_index(self, source, prepared, verify_no_processing):
        """Stop claiming jobs via the verified cooperative handler and retain the original."""
        self._assert_locked()
        index = self._original(source, INDEX_NAME, True)
        require(index["Id"] == INDEX_ID and prepared["name"] == INDEX_NAME
                and prepared["body"]["Image"] == source["candidate_image"]
                and set(prepared["document"]["services"]) == {ROLE}
                and self._release_label == MARKER, "replacement_scope_invalid")
        require(not index["HostConfig"].get("PortBindings"), "unexpected_port_binding")
        restart = index["HostConfig"]["RestartPolicy"]["Name"]
        require(restart == "unless-stopped", "restart_policy_changed")
        retained = "pyp-public-upload-retained-index-" + self._journal.fingerprint[:12]
        require(bool(re.fullmatch(r"[a-z0-9-]+", retained)), "retained_name_invalid")
        self._no_container(retained)
        self._journal.record("face-index-worker_identities", {
            "original": INDEX_ID, "name": INDEX_NAME, "retained": retained,
            "image": source["candidate_image"], "restart": restart,
        })
        self._intent(ROLE, "disable_restart", INDEX_ID,
                     lambda: self._run("update", "--restart=no", INDEX_ID))
        try:
            self._intent(ROLE, "drain", INDEX_ID,
                         lambda: self._run("kill", "--signal=SIGTERM", INDEX_ID))
            deadline = time.monotonic() + 120
            while self.inspect(INDEX_ID)["State"]["Running"]:
                require(time.monotonic() < deadline, "index_drain_timeout")
                time.sleep(1)
            require(self.inspect(INDEX_ID)["State"]["ExitCode"] == 0, "index_drain_exit_invalid")
        finally:
            self._intent(ROLE, "restore_restart", INDEX_ID,
                         lambda: self._run("update", "--restart=unless-stopped", INDEX_ID))

        self._original(source, INDEX_NAME, False)
        verify_no_processing()
        self._intent(ROLE, "retain", INDEX_ID, lambda: self._run("rename", INDEX_ID, retained))
        self._original(source, retained, False)
        self._no_container(INDEX_NAME)
        body = deepcopy(prepared["body"])
        require(bool(HEX.fullmatch(self._journal.fingerprint)), "fingerprint_invalid")
        body["Labels"][MARKER] = self._journal.fingerprint
        candidate = self._intent(ROLE, "create", INDEX_NAME, lambda: self._create(INDEX_NAME, body))
        self._journal.record("face-index-worker_candidate_identified", candidate)
        self._candidate(ROLE, candidate, prepared, running=False)
        self._intent(ROLE, "start", candidate, lambda: self._run("start", candidate))
        return candidate
