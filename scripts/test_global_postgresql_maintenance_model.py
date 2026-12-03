"""Preservação de configuração e fronteiras privadas do modelo Nginx B1."""
import hashlib
import json
from copy import deepcopy

import pytest

from scripts import global_postgresql_maintenance_model as models
from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_maintenance import prepare_maintenance
from scripts.test_global_postgresql_maintenance import ROOT, SERVER
from scripts.test_production_app_compose_bridge import semantic_fixture

SECRET = "synthetic-private-${VALUE}-$-end"


def fixture():
    service, document, item, image = semantic_fixture()
    service.update(container_name="markina-gallery-nginx-1", ports=deepcopy(models.PORT),
                   stop_signal="SIGQUIT", expose=["80"])
    service["environment"]["DATABASE_URL"] = SECRET.replace("$", "$$")
    service["volumes"] = [{"type": "bind", "target": target, "source": f"/synthetic/config-{index}",
                           "read_only": True, "bind": {"create_host_path": False}}
                          for index, target in enumerate(sorted(models.TARGETS))]
    document = {"name": "markina-gallery", "services": {"nginx": service},
                "networks": {"internal": {"name": "markina-gallery_internal", "external": True}}}
    item.update(Name="/markina-gallery-nginx-1", State={"Running": True, "Health": {"Status": "healthy"}})
    item["Config"]["Labels"]["com.docker.compose.service"] = "nginx"
    item["Config"].update(ExposedPorts={"80/tcp": {}}, StopSignal="SIGQUIT")
    item["Config"]["Env"] = ["DATABASE_URL=" + SECRET if value.startswith("DATABASE_URL=") else value
                              for value in item["Config"]["Env"]]
    item["HostConfig"]["PortBindings"] = deepcopy(models.RUNTIME_PORT)
    item["Mounts"] = [{"Type": "bind", "Destination": mount["target"], "Source": mount["source"],
                       "RW": False, "Propagation": "rprivate"} for mount in service["volumes"]]
    item["NetworkSettings"]["Ports"] = deepcopy(models.RUNTIME_PORT)
    item["NetworkSettings"]["Networks"]["markina-gallery_internal"]["Aliases"] = ["nginx"]
    image["Config"].update(ExposedPorts={"80/tcp": {}}, StopSignal="SIGQUIT")
    candidate = prepare_maintenance(ROOT, SERVER, root_sha256=hashlib.sha256(ROOT).hexdigest(),
                                    server_sha256=hashlib.sha256(SERVER).hexdigest())
    return document, item, image, candidate


def prepare(document=None, item=None, image=None, candidate=None, *, resolve=None, observe=None, **overrides):
    if document is None:
        document, item, image, candidate = fixture()
    source = json.dumps(document).encode()
    binding = bridge.adoption_runtime_binding({"nginx": item})["nginx"]
    args = {"expected_container_id": item["Id"], "expected_image_id": item["Image"],
            "expected_runtime_sha256": binding["configuration"],
            "expected_model_sha256": hashlib.sha256(source).hexdigest(),
            "observe": observe or (lambda: deepcopy(item)),
            "resolve_compose": resolve or (lambda text: bridge._decode_compose_literals(json.loads(text)))}
    return models.prepare_maintenance_models(source, candidate, image, **(args | overrides))


def test_only_root_bind_source_changes_and_private_original_stays_intact():
    values = fixture()
    before = deepcopy(values[:3])
    result = prepare(*values)
    candidate = result.candidate_document
    expected = deepcopy(values[0])
    root = next(mount for mount in expected["services"]["nginx"]["volumes"]
                if mount["target"] == "/etc/nginx/nginx.conf")
    root["source"] = ("/var/lib/markina-gallery/b1-maintenance/"
                      + values[3].summary["candidate_sha256"] + "/nginx.conf")
    assert candidate == expected and result.original_document == values[0]
    assert result.original_payload == json.dumps(values[0]).encode()
    assert hashlib.sha256(result.original_payload).hexdigest() == result.summary["source_model_sha256"]
    assert hashlib.sha256(result.candidate_payload).hexdigest() == result.summary["candidate_model_sha256"]
    assert values[:3] == before
    assert SECRET not in repr(result) and "synthetic-private" not in json.dumps(result.summary)
    assert result.summary["applied"] is result.summary["deployment_authorized"] is False
    candidate["services"]["nginx"]["image"] = "changed"
    assert result.candidate_document == expected


@pytest.mark.parametrize("change", [
    lambda doc: doc["services"]["nginx"]["ports"][0].update(host_ip="0.0.0.0"),
    lambda doc: doc["services"]["nginx"]["ports"][0].update(published="9090"),
    lambda doc: doc["services"]["nginx"].update(depends_on={"api": {}}),
    lambda doc: doc["services"].update(api={}),
    lambda doc: doc["services"]["nginx"]["volumes"][0].update(read_only=False),
    lambda doc: doc["services"]["nginx"]["volumes"][0]["bind"].update(create_host_path=True),
    lambda doc: doc["networks"]["internal"].update(name="third-party"),
    lambda doc: doc["services"]["nginx"]["environment"].update(APP_ENV="unexpected"),
    lambda doc: doc["services"]["nginx"].update(container_name="third-party"),
])
def test_unapproved_model_cannot_change_scope_or_runtime(change):
    values = fixture()
    change(values[0])
    with pytest.raises(models.MaintenanceModelError):
        prepare(*values)


@pytest.mark.parametrize("phase", [1, 2, 3])
def test_runtime_drift_before_or_after_resolution_is_refused(phase):
    values = fixture()
    calls = 0

    def observe():
        nonlocal calls
        calls += 1
        result = deepcopy(values[1])
        if calls == phase:
            result["Config"]["Env"].append("PRIVATE=" + SECRET)
        return result

    with pytest.raises(models.MaintenanceModelError, match="runtime_changed"):
        prepare(*values, observe=observe)


def test_candidate_resolver_cannot_add_another_change():
    calls = 0

    def resolve(text):
        nonlocal calls
        calls += 1
        result = bridge._decode_compose_literals(json.loads(text))
        if calls == 2:
            result["services"]["nginx"]["environment"]["APP_ENV"] = "changed"
        return result

    with pytest.raises(models.MaintenanceModelError, match="resolution_changed"):
        prepare(resolve=resolve)


def test_compose_explicit_empty_ipam_and_ingress_defaults_are_preserved():
    def resolve(text):
        document = bridge._decode_compose_literals(json.loads(text))
        document["networks"]["internal"]["ipam"] = {}
        document["services"]["nginx"]["ports"][0]["mode"] = "ingress"
        return document
    assert prepare(resolve=resolve).summary["applied"] is False


def test_nonempty_ipam_cannot_change_shared_network_configuration():
    def resolve(text):
        document = bridge._decode_compose_literals(json.loads(text))
        document["networks"]["internal"]["ipam"] = {"config": [{"subnet": "192.0.2.0/24"}]}
        return document
    with pytest.raises(models.MaintenanceModelError, match="network_invalid"):
        prepare(resolve=resolve)


def test_hash_mismatch_refused_before_callbacks():
    def forbidden(*_args):
        pytest.fail("callbacks must not run on invalid input")
    with pytest.raises(models.MaintenanceModelError, match="source_invalid"):
        prepare(expected_model_sha256="a" * 64, observe=forbidden, resolve=forbidden)


def test_private_callback_errors_are_sanitized():
    def failure(*_args):
        raise ValueError(SECRET)
    with pytest.raises(models.MaintenanceModelError) as error:
        prepare(resolve=failure)
    assert str(error.value) == "b1_maintenance_model_preparation_failed"


def test_public_api_web_guard_still_rejects_nginx():
    document, item, image, _ = fixture()
    with pytest.raises(bridge.BridgeError, match="service_field_unsupported"):
        bridge.prove_service_model("nginx", document["services"]["nginx"], document, item, image)


def test_execution_versions_have_distinct_plans_and_bind_their_own_config():
    from scripts.global_postgresql_maintenance_executor import MaintenanceExecutor
    results = []
    for sha in ("a" * 40, "b" * 40):
        result = prepare(execution_sha=sha)
        executor = MaintenanceExecutor({"sha": sha, "models": result.summary}, authorize=lambda *_: False)
        config = next(mount for mount in result.candidate_document["services"]["nginx"]["volumes"]
                      if mount["target"] == "/etc/nginx/nginx.conf")
        assert config["source"] == (executor.directory / "nginx.conf").as_posix()
        results.append(executor.directory)
    assert results[0] != results[1]
    legacy = prepare()
    assert "execution_sha" not in legacy.summary
    old = MaintenanceExecutor({"sha": "a" * 40, "models": legacy.summary}, authorize=lambda *_: False)
    assert old.directory not in results
    with pytest.raises(ValueError):
        MaintenanceExecutor({"sha": "b" * 40, "models": prepare(execution_sha="a" * 40).summary},
                            authorize=lambda *_: False)


def test_execution_namespace_refuses_path_instead_of_sha():
    with pytest.raises(models.MaintenanceModelError, match="sha_invalid"):
        prepare(execution_sha="../other")
