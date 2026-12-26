from pathlib import Path

import pytest

from scripts import signup_operational_proxy as proxy
from scripts.selective_api_proxy_config import candidate_config
from scripts.selective_api_stage_models import StageError


def test_signup_proxy_changes_only_the_two_published_api_upstreams(monkeypatch):
    current = candidate_config(Path("docker/nginx/nginx.conf").read_bytes().replace(b"\r\n", b"\n"))
    source = {"default.conf": current, "nginx.conf": b"nginx", "mime.types": b"mime"}
    for name in ("nginx.conf", "mime.types"):
        monkeypatch.setitem(proxy.FILES, name, proxy.digest(source[name]))
    result = proxy.signup_proxy_inputs(source)
    assert result["default.conf"].count(proxy.SIGNUP_UPSTREAM) == 2
    assert result["default.conf"].replace(proxy.SIGNUP_UPSTREAM, proxy.CANDIDATE_UPSTREAM) == current
    assert result["nginx.conf"] == source["nginx.conf"] and result["mime.types"] == source["mime.types"]
    with pytest.raises(StageError, match="signup_proxy_source_changed"):
        proxy.signup_proxy_inputs({**source, "default.conf": current + b"# changed"})
