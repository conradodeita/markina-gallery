from pathlib import Path

import pytest

from scripts import first_access_release_models as release
from scripts.selective_api_proxy_config import candidate_config
from scripts.selective_api_stage_models import StageError
from scripts.signup_operational_proxy import SIGNUP_UPSTREAM


def test_first_access_bundle_changes_only_four_upstreams(monkeypatch):
    from scripts.selective_api_proxy_config import CANDIDATE_UPSTREAM

    config = candidate_config(Path("docker/nginx/nginx.conf").read_bytes().replace(b"\r\n", b"\n"))
    source = {"default.conf": config.replace(CANDIDATE_UPSTREAM, SIGNUP_UPSTREAM),
              "nginx.conf": b"main", "mime.types": b"mime"}
    monkeypatch.setattr(release, "PROXY_FILES", {name: release.digest(data) for name, data in source.items()})
    output = release.proxy_inputs(source)
    assert output["default.conf"].count(release.API_ALIAS.encode()) == 2
    assert output["default.conf"].count(release.WEB_ALIAS.encode()) == 2
    assert output["default.conf"].replace(release.API_ALIAS.encode(), release.SERVICES["api"].encode()).replace(
        release.WEB_ALIAS.encode(), b"web",
    ) == source["default.conf"]
    for name in ("nginx.conf", "mime.types"):
        assert output[name] == source[name]


@pytest.mark.parametrize("name", list(release.EDGE_FILES))
def test_edge_refuses_drift_and_preserves_other_hosts(monkeypatch, name):
    _, prefix, count = release.EDGE_FILES[name]
    old = f"{prefix}{release.SIGNUP_PROXY_ALIAS}:80".encode()
    source = b"\n".join([old] * count + [b"proxy_pass http://unrelated:80;"])
    monkeypatch.setitem(release.EDGE_FILES, name, (release.digest(source), prefix, count))
    rendered = release.edge_inputs(name, source)
    assert rendered.replace(release.PROXY_ALIAS.encode(), release.SIGNUP_PROXY_ALIAS.encode()) == source
    with pytest.raises(StageError, match="first_access_edge_source_changed"):
        release.edge_inputs(name, source + b"\n")
