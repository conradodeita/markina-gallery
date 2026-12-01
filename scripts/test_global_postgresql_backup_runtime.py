"""Provas sintéticas de modelos B1; nenhuma conexão com host/Docker."""

import hashlib
from copy import deepcopy
from pathlib import Path

import pytest

from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_backup_runtime import WRITERS, prove_writer_model
from scripts.test_production_app_compose_bridge import (
    CONTAINER_ID,
    IMAGE_ID,
    semantic_fixture,
)


def writer_fixture(service):
    model, document, item, image = semantic_fixture()
    document["services"] = {service: model}
    document["name"] = "markina-gallery"
    item["Config"]["Labels"]["com.docker.compose.service"] = service
    item["NetworkSettings"]["Networks"]["markina-gallery_internal"]["Aliases"] = [service]
    return document, item, image


def prove(service, document, item, image, **overrides):
    context = {"expected_container_id": CONTAINER_ID, "expected_image_id": IMAGE_ID,
               "expected_project": "markina-gallery"} | overrides
    return prove_writer_model(service, document, item, image, **context)


@pytest.mark.parametrize("service", sorted(WRITERS))
def test_each_explicit_writer_can_be_proven_without_mutating_inputs(service):
    values = writer_fixture(service)
    original = deepcopy(values)
    assert len(prove(service, *values)) == 64
    assert values == original


@pytest.mark.parametrize("field,value", [
    ("expected_container_id", "e" * 64), ("expected_image_id", "sha256:" + "e" * 64),
    ("expected_project", "markina-gallery-other"),
])
def test_runtime_drift_does_not_inherit_approval_from_a_service_name(field, value):
    with pytest.raises(bridge.BridgeError, match="b1_writer_identity_mismatch"):
        prove("worker", *writer_fixture("worker"), **{field: value})


@pytest.mark.parametrize("field", ["environment", "restart", "volumes", "networks", "command"])
def test_changed_model_is_rejected_without_printing_sensitive_values(field, capsys):
    document, item, image = writer_fixture("worker")
    model = document["services"]["worker"]
    if field == "environment":
        model[field] = dict(model[field]) | {"DATABASE_URL": "SYNTHETIC_SECRET_CHANGED"}
    elif field == "restart":
        model[field] = "always"
    elif field == "command":
        model[field] = ["different"]
    else:
        model[field] = [] if field == "volumes" else {}
    with pytest.raises(bridge.BridgeError) as exc:
        prove("worker", document, item, image)
    assert "SYNTHETIC_SECRET" not in str(exc.value)
    assert capsys.readouterr() == ("", "")


def test_writer_proof_does_not_expand_api_web_mutating_or_model_guards():
    document, item, image = writer_fixture("worker")
    with pytest.raises(bridge.BridgeError, match="semantic_service_field_unsupported"):
        bridge.prove_service_model("worker", document["services"]["worker"], document, item, image)
    with pytest.raises(bridge.BridgeError):
        bridge._classify_compose_args(["build", "worker"], "release")
    with pytest.raises(bridge.BridgeError, match="b1_writer_identity_invalid"):
        prove("db", document, item, image)


def test_provenance_pins_cover_bridge_executor_and_preflight_wrapper():
    root = Path(__file__).resolve().parents[1]
    def blob(name):
        content = (root / "scripts" / name).read_bytes().replace(b"\r\n", b"\n")
        return hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
    executor = (root / "scripts/deploy-prod-app-services.sh").read_text(encoding="utf-8")
    wrapper = (root / "scripts/production-preflight-ssh-wrapper.sh").read_text(encoding="utf-8")
    assert 'APP_COMPOSE_BRIDGE_BLOB="' + blob("production_app_compose_bridge.py") + '"' in executor
    assert 'APP_SCRIPT_BLOB_SHA="' + blob("deploy-prod-app-services.sh") + '"' in wrapper
