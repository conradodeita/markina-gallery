"""Contratos sintéticos do preparador puro B1; nenhum host ou segredo real."""
import json
from copy import deepcopy

import pytest

from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_backup_runtime import (
    WRITERS,
    prepare_writer_model_adoption,
    prove_writer_model,
)
from scripts.test_global_postgresql_backup_runtime import writer_fixture
from scripts.test_production_app_compose_bridge import CONTAINER_ID, IMAGE_ID

SECRET = "synthetic-private-totp-value-never-real"


def fixture(service="worker", project="markina-gallery"):
    _, item, image = writer_fixture(service)
    item["State"] = {"Running": True, "Health": {"Status": "healthy"}}
    item["Config"]["Labels"].update({
        "com.docker.compose.project": project,
        "io.pickyourpic.release": "synthetic-release", "io.pickyourpic.stage": "synthetic-stage",
    })
    item["Config"]["Env"].extend([
        "ADMIN_TOTP_KEYS=" + SECRET, "ADMIN_TOTP_ACTIVE_KEY_ID=synthetic",
        "ADMIN_TOTP_SECRET_ENV=production", "ADMIN_TOTP_LEGACY_DUAL_WRITE=false",
    ])
    item["Config"]["Hostname"] = "previous-instance-name"
    item["HostConfig"].update(CgroupnsMode="host", RestartPolicy={"Name": "unless-stopped", "MaximumRetryCount": 0})
    context = {
        "expected_container_id": CONTAINER_ID, "expected_image_id": IMAGE_ID,
        "expected_project": project,
        "expected_runtime_sha256": bridge.adoption_runtime_binding({service: item})[service]["configuration"],
    }
    return item, image, context


@pytest.mark.parametrize("service", sorted(WRITERS))
def test_preserves_private_runtime_and_requires_separate_compose_review(service, monkeypatch):
    item, image, context = fixture(service)
    original = deepcopy((item, image))
    monkeypatch.setattr(bridge.subprocess, "run", lambda *_a, **_kw: pytest.fail("Preparador puro não executa I/O"))
    prepared = prepare_writer_model_adoption(service, item, image, **context)
    document = prepared.private_document
    model = document["services"][service]
    assert document["name"] == context["expected_project"]
    assert model["image"] == IMAGE_ID
    assert model["environment"]["ADMIN_TOTP_KEYS"] == SECRET
    assert model["environment"]["APP_VERSION"] == dict(v.split("=", 1) for v in item["Config"]["Env"])["APP_VERSION"]
    assert model["labels"]["io.pickyourpic.release"] == "synthetic-release"
    assert model["labels"]["io.pickyourpic.stage"] == "synthetic-stage"
    assert model["hostname"] == "previous-instance-name"
    assert model["cgroup"] == "host"
    assert model["restart"] == "unless-stopped"
    assert model["volumes"][0]["target"] == "/media"
    assert all(value["external"] for value in document["networks"].values())
    assert all(value["external"] for value in document["volumes"].values())
    assert prepared.summary["semantic_sha256"] == prove_writer_model(
        service, document, item, image,
        **{key: value for key, value in context.items() if key != "expected_runtime_sha256"},
    )
    assert prepared.summary["status"] == "review_required"
    assert prepared.summary["compose_resolution"] == "pending"
    assert prepared.summary["installation"] == "not_performed"
    assert SECRET not in repr(prepared) and SECRET not in json.dumps(prepared.summary)
    assert "environment" not in prepared.summary and "document" not in prepared.summary
    assert (item, image) == original


def test_derived_project_is_explicit_and_copies_do_not_mutate_prepared_evidence():
    item, image, context = fixture(project="markina-gallery-app-reviewed")
    prepared = prepare_writer_model_adoption("worker", item, image, **context)
    document = prepared.private_document
    document["services"]["worker"]["environment"]["ADMIN_TOTP_KEYS"] = "changed-copy"
    summary = prepared.summary
    summary["status"] = "approved"
    item["Config"]["Env"].append("AFTER_PREPARATION=ignored")
    assert prepared.private_document["services"]["worker"]["environment"]["ADMIN_TOTP_KEYS"] == SECRET
    assert "AFTER_PREPARATION" not in prepared.private_document["services"]["worker"]["environment"]
    assert prepared.summary["status"] == "review_required"


@pytest.mark.parametrize("field,value", [
    ("expected_container_id", "e" * 64), ("expected_image_id", "sha256:" + "e" * 64),
    ("expected_project", "markina-gallery-other"), ("expected_project", "other-project"),
    ("expected_runtime_sha256", "0" * 64), ("expected_runtime_sha256", "not-a-fingerprint"),
])
def test_identity_and_configuration_pins_refuse_drift_without_leaking_secrets(field, value):
    item, image, context = fixture()
    context[field] = value
    with pytest.raises(bridge.BridgeError) as error:
        prepare_writer_model_adoption("worker", item, image, **context)
    assert SECRET not in str(error.value)


@pytest.mark.parametrize("field", ["Config", "HostConfig", "Mounts", "NetworkSettings"])
def test_original_fingerprint_rejects_configuration_changed_after_inventory(field):
    item, image, context = fixture()
    if field == "Config":
        item[field]["Env"].append("DRIFT=" + SECRET)
    elif field == "HostConfig":
        item[field]["CgroupnsMode"] = "private"
    elif field == "Mounts":
        item[field][0]["RW"] = False
    else:
        next(iter(item[field]["Networks"].values()))["Aliases"].append("unexpected-alias")
    with pytest.raises(bridge.BridgeError, match="b1_writer_adoption_runtime_changed"):
        prepare_writer_model_adoption("worker", item, image, **context)


@pytest.mark.parametrize("state", [None, {}, {"Running": False, "Health": {"Status": "healthy"}},
                                  {"Running": True, "Health": {"Status": "unhealthy"}},
                                  {"Running": True}])
def test_unhealthy_or_unproved_running_state_is_refused(state):
    item, image, context = fixture()
    item["State"] = state
    with pytest.raises(bridge.BridgeError, match="b1_writer_adoption_runtime_unhealthy"):
        prepare_writer_model_adoption("worker", item, image, **context)


@pytest.mark.parametrize("mutation", [
    lambda item, image: item["HostConfig"].update(UnknownSafetyOption=SECRET),
    lambda item, image: item["HostConfig"].update(CgroupnsMode="unsupported"),
    lambda item, image: item["HostConfig"].update(Devices=[{"PathOnHost": "/synthetic-device"}]),
    lambda item, image: item["Config"].update(UnknownConfig=SECRET),
    lambda item, image: item["Config"]["Env"].append("ADMIN_TOTP_KEYS=" + SECRET),
])
def test_matching_fingerprint_does_not_bless_unsupported_runtime(mutation):
    item, image, context = fixture()
    mutation(item, image)
    context["expected_runtime_sha256"] = bridge.adoption_runtime_binding({"worker": item})["worker"]["configuration"]
    with pytest.raises(bridge.BridgeError) as error:
        prepare_writer_model_adoption("worker", item, image, **context)
    assert SECRET not in str(error.value)


def test_preparer_does_not_expand_api_web_or_mutating_bridge_scope():
    item, image, context = fixture()
    for service in ("db", "redis", "nginx", "unrelated-worker"):
        with pytest.raises(bridge.BridgeError, match="b1_writer_identity_invalid"):
            prepare_writer_model_adoption(service, item, image, **context)
    with pytest.raises(bridge.BridgeError, match="adoption_identity_invalid"):
        bridge.adoption_document("worker", item, image)
    with pytest.raises(bridge.BridgeError):
        bridge._classify_compose_args(["build", "worker"], "release")


@pytest.mark.parametrize("mutation", [
    lambda item: item["NetworkSettings"].update(Networks=SECRET),
    lambda item: item.update(Mounts=[SECRET]),
    lambda item: item["HostConfig"].update(NanoCpus=SECRET),
])
def test_malformed_private_fields_are_refused_with_constant_error(mutation):
    item, image, context = fixture()
    mutation(item)
    context["expected_runtime_sha256"] = bridge.adoption_runtime_binding({"worker": item})["worker"]["configuration"]
    with pytest.raises(bridge.BridgeError, match="b1_writer_adoption_runtime_unsupported") as error:
        prepare_writer_model_adoption("worker", item, image, **context)
    assert SECRET not in str(error.value)
