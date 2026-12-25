from copy import deepcopy

import pytest

from scripts import selective_api_stage as staging
from scripts import selective_api_stage_models as models
from scripts.test_selective_api_stage_models import make_original


class Engine:
    def __init__(self):
        self.records = {}
        self.actions = []
        self.journal = []

    def docker(self, *args):
        self.actions.append(args)
        if args[0] == "start":
            self.records[args[1]]["State"] = {
                "Status": "running", "Running": True, "Health": {"Status": "healthy"},
            }
        return ""

    def create(self, alias, body):
        identity = str(len(self.records) + 1) * 64
        config = deepcopy(body)
        endpoints = config.pop("NetworkingConfig")["EndpointsConfig"]
        host = config.pop("HostConfig")
        self.records[identity] = {
            "Id": identity, "Name": "/" + alias, "Image": body["Image"], "Config": config,
            "HostConfig": host, "RestartCount": 0, "NetworkSettings": {"Networks": endpoints},
            "State": {"Status": "created", "Running": False},
        }
        return identity

    def inspect(self, identity):
        return deepcopy(self.records[identity])

    def stage(self, directory):
        return staging.stage_candidates(
            make_original("api"), make_original("nginx"), directory, "f" * 64,
            docker=self.docker, create=self.create, inspect=self.inspect,
            guard=lambda: None, journal=lambda event, detail: self.journal.append((event, detail)),
        )


def test_stage_uses_only_owned_candidate_ids(monkeypatch, tmp_path):
    monkeypatch.setattr(models, "bundle_mounts", lambda _path: ["/fixture/nginx.conf:/etc/nginx/nginx.conf:ro"])
    engine = Engine()
    result = engine.stage(tmp_path)
    assert set(result) == {models.API_ALIAS, models.PROXY_ALIAS}
    assert [args for args in engine.actions if args[0] != "container"] == [
        ("start", result[models.API_ALIAS]), ("start", result[models.PROXY_ALIAS]),
    ]
    assert [event for event, _ in engine.journal] == ["stage_create_intent", "stage_created",
                                                     "stage_start_intent", "stage_healthy"] * 2


def test_stage_refuses_create_with_unexpected_published_port(monkeypatch, tmp_path):
    monkeypatch.setattr(models, "bundle_mounts", lambda _path: ["/fixture/nginx.conf:/etc/nginx/nginx.conf:ro"])
    engine = Engine()
    create = engine.create

    def wrong_create(alias, body):
        identity = create(alias, body)
        engine.records[identity]["HostConfig"]["PortBindings"] = {"8000/tcp": [{"HostPort": "8000"}]}
        return identity

    engine.create = wrong_create
    with pytest.raises(models.StageError, match="stage_create_unverified"):
        engine.stage(tmp_path)
    assert not any(args[0] == "start" for args in engine.actions)
