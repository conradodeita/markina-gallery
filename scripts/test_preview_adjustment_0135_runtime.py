"""Exercise the dedicated worker publication without contacting a Docker daemon."""

import json
from contextlib import nullcontext
from copy import deepcopy
from unittest.mock import Mock

import pytest

pytest.importorskip("fcntl")

from scripts import preview_adjustment_0135_runtime as release
from scripts.preview_adjustment_0135_contract import PRODUCT_SHA, PROFILE, TAG

NEW = "d" * 64
CANDIDATE_IMAGE = "sha256:" + "a" * 64


def manifest():
    return {
        "profile": PROFILE,
        "product_sha": PRODUCT_SHA,
        "support_sha": "c" * 40,
        "build_run_id": 12,
        "tag": TAG,
        "image_id": CANDIDATE_IMAGE,
        "archive_sha256": "b" * 64,
        "archive_size": 64,
    }


def items():
    env = [
        "PATH=/usr/bin",
        "LANG",
        "OMP_NUM_THREADS=1",
        "APP_ENV=production",
        "MEDIA_DERIVATIVES_ROOT=/var/lib/markina/derivatives",
    ]
    old = {
        "Id": release.ORIGINAL_ID,
        "Image": release.ORIGINAL_IMAGE,
        "Name": "/" + release.NAME,
        "State": {
            "Running": True,
            "Health": {"Status": "healthy"},
            "StartedAt": "start",
        },
        "Config": {
            "Cmd": release.COMMAND,
            "Entrypoint": None,
            "User": "",
            "WorkingDir": "/app",
            "Hostname": release.ORIGINAL_ID[:12],
            "StopSignal": "SIGTERM",
            "Env": env,
            "Healthcheck": {"Test": ["CMD", "probe"]},
            "Labels": {
                "com.docker.compose.project": release.PROJECT,
                "com.docker.compose.service": release.ROLE,
            },
        },
        "HostConfig": {
            "RestartPolicy": deepcopy(release.RESTART),
            "NetworkMode": "markina-gallery_internal",
            "LogConfig": {"Type": "json-file", "Config": {}},
        },
        "Mounts": [
            {
                "Type": "volume",
                "Name": "markina-gallery_media-derivatives",
                "Destination": "/var/lib/markina/derivatives",
                "RW": True,
                "Propagation": "",
            }
        ],
        "NetworkSettings": {
            "Networks": {
                "markina-gallery_internal": {
                    "Aliases": [release.ROLE],
                    "NetworkID": "internal",
                }
            }
        },
    }
    generic = {
        "Id": release.ORIGINAL_IMAGE,
        "Config": {
            "Cmd": ["worker"],
            "Entrypoint": None,
            "User": "",
            "WorkingDir": "/app",
            "Env": ["PATH=/usr/bin", "LANG=C.UTF-8"],
            "Labels": {},
        },
    }
    candidate = deepcopy(generic)
    candidate.update(Id=CANDIDATE_IMAGE, Os="linux", Architecture="arm64")
    candidate["Config"].update(
        Cmd=release.COMMAND,
        Labels={release.REVISION: PRODUCT_SHA, release.TARGET: release.ROLE},
    )
    candidate["Config"]["Env"].append("RAWTHERAPEE_APPDIR=/opt/rawtherapee")
    return old, generic, candidate


def fake_compose_and_network(monkeypatch):
    def docker(*args, data=None):
        if args[:2] == ("network", "inspect"):
            return b'[{"Id":"internal","Name":"markina-gallery_internal","Driver":"bridge"}]'
        raise AssertionError(args)

    monkeypatch.setattr(release, "resolve", deepcopy)
    monkeypatch.setattr(release, "docker", docker)


def test_compose_resolution_excludes_host_locale_before_resolving_bare_lang(monkeypatch):
    monkeypatch.setenv("LANG", "C.UTF-8")
    service = {"environment": {"LANG": None, "APP_ENV": "production"}}
    document = {"name": release.PROJECT, "services": {release.ROLE: service}}

    def command(*args, data):
        assert args[:3] == ("/usr/bin/env", "-u", "LANG")
        assert args[3:3 + len(release.DOCKER)] == release.DOCKER
        assert json.loads(data)["services"][release.ROLE]["environment"]["LANG"] is None
        return json.dumps(document).encode()

    monkeypatch.setattr(release, "command", command)
    assert release.resolve(document) == document


def test_model_keeps_original_configuration_and_unset_lang(monkeypatch):
    fake_compose_and_network(monkeypatch)
    original, generic, candidate = items()
    initial = deepcopy(original)
    evidence, replacement = release.prepare(original, generic, candidate, PRODUCT_SHA)
    assert original == initial
    expected = set(original["Config"]["Env"]) | {"RAWTHERAPEE_APPDIR=/opt/rawtherapee"}
    body = replacement["body"]
    assert set(body["Env"]) == expected
    assert body["HostConfig"] == original["HostConfig"]
    assert evidence["original"]["container_id"] == original["Id"]
    assert evidence["candidate_image"] == candidate["Id"]
    assert set(replacement["document"]["services"]) == {release.ROLE}
    assert set(body["NetworkingConfig"]["EndpointsConfig"]) == {
        "markina-gallery_internal"
    }


@pytest.mark.parametrize(
    "drift", ["unexpected_env", "no_rawtherapee", "candidate_volume", "original_port"]
)
def test_model_refuses_unapproved_runtime_drift(monkeypatch, drift):
    fake_compose_and_network(monkeypatch)
    original, generic, candidate = items()
    if drift == "unexpected_env":
        candidate["Config"]["Env"].append("UNREVIEWED_DEFAULT=1")
    elif drift == "no_rawtherapee":
        candidate["Config"]["Env"].remove("RAWTHERAPEE_APPDIR=/opt/rawtherapee")
    elif drift == "candidate_volume":
        candidate["Config"]["Volumes"] = {"/foreign": {}}
    else:
        original["HostConfig"]["PortBindings"] = {"80/tcp": [{"HostPort": "80"}]}
    with pytest.raises(ValueError, match="preview_adjustment_0135_"):
        release.prepare(original, generic, candidate, PRODUCT_SHA)


def test_publication_requires_approval_and_verifies_rawtherapee_before_closing_journal(
    monkeypatch,
    tmp_path,
):
    plan = {"replace": {}, "database": "db", "revision": PRODUCT_SHA, "peers_count": 75}
    journal = Mock()
    monkeypatch.setattr(release, "ReleaseJournal", lambda *_: journal)
    monkeypatch.setattr(release, "ensure_root", lambda *_: None)
    monkeypatch.setattr(release, "collect", lambda *_: (plan, {}))
    monkeypatch.setattr(release, "check_handler", Mock())
    monkeypatch.setattr(release, "check_peers", Mock())
    monkeypatch.setattr(release, "verify_http", Mock())
    docker = Mock(return_value=b"wrong rawtherapee banner")
    monkeypatch.setattr(release, "docker", docker)
    effects = Mock()
    effects.replace_preview.return_value = NEW
    monkeypatch.setattr(release, "PreviewEffects", lambda *_, **__: effects)
    host = Mock()
    host.lock.side_effect = nullcontext

    with pytest.raises(ValueError, match="publication_inventory_changed"):
        release.publish(manifest(), "f" * 64, Mock(), host, tmp_path)
    journal.begin.assert_not_called()
    effects.replace_preview.assert_not_called()

    approved = release.digest(plan)
    with pytest.raises(ValueError, match="rawtherapee_probe_failed"):
        release.publish(manifest(), approved, Mock(), host, tmp_path)
    effects.replace_preview.assert_called_once_with({}, {}, "db")
    journal.record.assert_not_called()

    docker.return_value = (release.VERSION + "\n").encode()
    result = release.publish(manifest(), approved, Mock(), host, tmp_path)
    assert result["status"] == "published_verified"
    assert result["candidate"] == NEW
    assert result["schema"] == "20261207_0135"
    journal.record.assert_called_once_with("published_verified", result)


def test_worker_drain_uses_only_cooperative_signal_and_restores_policy():
    inspect = Mock(
        side_effect=[
            {"HostConfig": {"RestartPolicy": release.RESTART}},
            {"State": {"Running": False}},
            {"State": {"ExitCode": 0}},
        ]
    )
    runner = Mock()
    effects = release.PreviewEffects(Mock(), Mock(), run=runner)
    effects.inspect = inspect
    effects.drain(release.ORIGINAL_ID)
    assert [call.args for call in runner.call_args_list] == [
        ("update", "--restart=no", release.ORIGINAL_ID),
        ("kill", "--signal=SIGTERM", release.ORIGINAL_ID),
        ("update", "--restart=unless-stopped", release.ORIGINAL_ID),
    ]


def test_recovery_from_temporary_restart_drift_needs_exact_journaled_identity(
    monkeypatch, tmp_path
):
    old, _, _ = items()
    plan = {
        "manifest_digest": release.digest(manifest()),
        "replace": {
            "original_lifecycle": release.lifecycle_configuration(old),
            "candidate_image": CANDIDATE_IMAGE,
        },
    }
    fp = release.digest(plan)
    rows = [
        {"event": "prepared", "detail": plan},
        {
            "event": release.ROLE + "_disable_restart_attempted",
            "detail": release.ORIGINAL_ID,
        },
    ]
    old["HostConfig"]["RestartPolicy"] = {"Name": "no", "MaximumRetryCount": 0}
    monkeypatch.setattr(release, "containers", lambda: {release.ORIGINAL_ID: old})
    monkeypatch.setattr(release, "check_peers", Mock())
    journal = Mock()
    journal.read.return_value = rows
    monkeypatch.setattr(release, "ReleaseJournal", lambda *_: journal)

    evidence, _, _, candidate = release.recovery_inventory(manifest(), fp, tmp_path)
    assert candidate is None
    assert evidence["restart_resets"] == [release.ORIGINAL_ID]
    assert evidence["actions"] == []

    rows.pop()
    with pytest.raises(ValueError, match="unattributed_restart_change"):
        release.recovery_inventory(manifest(), fp, tmp_path)
