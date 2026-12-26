from copy import deepcopy

import pytest

from scripts import selective_api_oracle_edge as oracle
from scripts.selective_api_stage_models import StageError


def test_edge_refuses_drift_before_accessing_the_wildcard():
    identity = "a" * 64
    baseline = {
        "Id": identity, "Name": "/nginx-proxy-manager", "Image": oracle.NPM_IMAGE,
        "State": {"Running": True},
        "Mounts": [{"Destination": "/data", "Source": str(oracle.NPM_DATA), "Type": "bind", "RW": True}],
    }

    def no_effect(*_args, **_kwargs):
        pytest.fail("unexpected access beyond the inspected container")

    for field, value in (("Id", "b" * 64), ("Image", "different"), ("Mounts", [])):
        observed = {**deepcopy(baseline), field: value}

        def inspect(*args):
            assert args == ("container", "inspect", identity)
            return [observed]

        edge = oracle.oracle_edge(identity, inspect=inspect, docker=no_effect,
                                  approval=lambda: None, journal=no_effect, token="synthetic")
        with pytest.raises(StageError, match="selective_edge_identity_changed"):
            edge.prepare()


def test_edge_binds_only_the_reviewed_file_and_nginx_commands(monkeypatch):
    captured = {}
    identity = "a" * 64
    observed = {
        "Id": identity, "Name": "/nginx-proxy-manager", "Image": oracle.NPM_IMAGE,
        "State": {"Running": True},
        "Mounts": [{"Destination": "/data", "Source": str(oracle.NPM_DATA), "Type": "bind", "RW": True}],
    }
    actions = []

    def capture(_host, read, replace, check, reload, _guard, _journal):
        captured.update(read=read, replace=replace, check=check, reload=reload)

    actual = oracle.PersistedEdgeHandoff
    monkeypatch.setattr(oracle, "PersistedEdgeHandoff", capture)
    monkeypatch.setattr(oracle, "replace_config", lambda path, **kw: actions.append((path, kw)))
    oracle.oracle_edge(identity, inspect=lambda *_args: [observed],
                       docker=lambda *args: actions.append(args), approval=lambda: None,
                       journal=lambda *_args: None, token="synthetic")
    wildcard = actual.WILDCARD
    with pytest.raises(StageError, match="selective_edge_file_outside_scope"):
        captured["replace"]("proxy_host/3.conf", b"old", b"new")
    captured["read"](wildcard)
    captured["replace"](wildcard, b"old", b"new")
    captured["check"]()
    captured["reload"]()
    assert actions == [
        ("exec", identity, "cat", "/data/nginx/custom/http_top.conf"),
        (oracle.NPM_DATA / "nginx" / wildcard, {"expected": b"old", "replacement": b"new"}),
        ("exec", identity, "nginx", "-t"),
        ("exec", identity, "nginx", "-s", "reload"),
    ]

