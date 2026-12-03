"""Contratos dos modelos candidatos; sem Docker, host ou dados reais."""
import json
from copy import deepcopy

import pytest

from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_backup_release import (
    BUNDLE_TARGETS,
    ReleaseBundleReceipt,
)
from scripts.global_postgresql_publication_models import (
    TARGETS,
    PublicationModelError,
    prepare_publication_models,
)
from scripts.test_global_postgresql_backup_runtime import writer_fixture

SHA = "a" * 40
SECRET = "synthetic-private-$-value"


def fixture():
    originals, expected = {}, {}
    for index, role in enumerate(TARGETS, 1):
        document, item, image = writer_fixture(role)
        item["Id"] = f"{index + 100:064x}"
        item["Config"]["Hostname"] = item["Id"][:12]
        item["State"]["Running"] = True
        item["Config"]["Env"] = [value for value in item["Config"]["Env"] if not value.startswith("DATABASE_URL=")]
        item["Config"]["Env"].append("DATABASE_URL=" + SECRET)
        document["services"][role]["environment"]["DATABASE_URL"] = SECRET
        if role in {"api", "web"}:
            project = "markina-gallery-app-synthetic-hotfix"
            item["Config"]["Labels"]["com.docker.compose.project"] = project
            document["name"] = project
        binding = bridge.adoption_runtime_binding({role: item})[role]
        expected[role] = {**binding, "project": document["name"]}
        originals[role] = {"item": item, "image": image, "document": document}
    imported = {}
    for index, target in enumerate(BUNDLE_TARGETS, 1):
        imported[target] = [{"Id": "sha256:" + f"{index:064x}", "Os": "linux", "Architecture": "arm64",
                             "Config": {"Env": ["PATH=/usr/bin"], "Labels": {
                                 "org.opencontainers.image.revision": SHA,
                                 "com.markina-gallery.build-target": target}}}]
    receipt = ReleaseBundleReceipt(SHA, 7, "b" * 64,
        tuple((target, imported[target][0]["Id"]) for target in BUNDLE_TARGETS), "c" * 64, 10, "d" * 64)
    return receipt, imported, originals, expected


def test_model_candidates_keep_runtime_configuration_and_fix_image_and_version():
    values = fixture()
    before = deepcopy(values)
    result = prepare_publication_models(*values)
    documents = {role: bridge._decode_compose_literals(document) for role, document in result.documents.items()}
    for role, document in documents.items():
        original = values[2][role]
        model = document["services"][role]
        assert document["name"] == original["document"]["name"]
        assert model["image"] == values[1][TARGETS[role]][0]["Id"]
        assert model["command"] == original["item"]["Config"]["Cmd"]
        assert model["environment"]["DATABASE_URL"] == SECRET
        assert model["healthcheck"]["test"] == original["item"]["Config"]["Healthcheck"]["Test"]
        if role != "web": assert model["environment"]["APP_VERSION"] == SHA
        assert model["labels"]["org.opencontainers.image.revision"] == SHA
        volume_key = model["volumes"][0]["source"]
        assert document["volumes"][volume_key] == {"name": original["item"]["Mounts"][0]["Name"], "external": True}
    assert values == before
    assert result.summary["compose_resolution"] == result.summary["schema_compatibility"] == "pending"
    assert result.summary["services_modified"] is result.summary["deployment_authorized"] is False
    assert "synthetic-private" not in repr(result) + json.dumps(result.summary)


@pytest.mark.parametrize("kind", ["image", "revision", "target", "env", "port", "volume", "binding", "extra",
                                  "label", "user", "health_default"])
def test_candidate_refuses_unapproved_image_defaults_or_scope(kind):
    receipt, images, originals, expected = fixture()
    image = images["api"][0]
    if kind == "image": image["Id"] = "sha256:" + "f" * 64
    if kind == "revision": image["Config"]["Labels"]["org.opencontainers.image.revision"] = "f" * 40
    if kind == "target": image["Config"]["Labels"]["com.markina-gallery.build-target"] = "backup-worker"
    if kind == "env": image["Config"]["Env"].append("NEW_DEFAULT=synthetic-private")
    if kind == "port": image["Config"]["ExposedPorts"] = {"9999/tcp": {}}
    if kind == "volume": image["Config"]["Volumes"] = {"/new-volume": {}}
    if kind == "label": image["Config"]["Labels"]["unreviewed-default"] = "new"
    if kind == "user": image["Config"]["User"] = "new-user"
    if kind == "health_default": image["Config"]["Healthcheck"] = {"Timeout": 9000000000}
    if kind == "binding": expected["worker"]["configuration"] = "f" * 64
    if kind == "extra": originals["face-index-worker"] = deepcopy(originals["worker"])
    with pytest.raises(PublicationModelError) as error:
        prepare_publication_models(receipt, images, originals, expected)
    assert "synthetic-private" not in str(error.value)


def test_default_stop_signal_is_pinned_even_if_image_changes_it():
    values = fixture()
    values[1]["api"][0]["Config"]["StopSignal"] = "SIGQUIT"
    result = prepare_publication_models(*values)
    assert result.documents["api"]["services"]["api"]["stop_signal"] == "SIGTERM"
