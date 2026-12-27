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


def test_wildcard_preserves_other_routes(monkeypatch):
    old = f"proxy_pass http://{proxy.PROXY_ALIAS}:80".encode()
    new = f"proxy_pass http://{proxy.SIGNUP_PROXY_ALIAS}:80".encode()
    unrelated = b"proxy_pass http://control:80"
    source = b"\n".join([old, unrelated, old])
    monkeypatch.setattr(proxy, "WILDCARD_SOURCE_HASH", proxy.digest(source))
    assert proxy.signup_wildcard(source) == b"\n".join([new, unrelated, new])
    with pytest.raises(StageError, match="signup_wildcard_source_changed"):
        proxy.signup_wildcard(source + b"\n")


def test_signup_npm_route_returns_to_the_published_proxy():
    from scripts.selective_api_managed_proxy_host import ManagedMarkinaHost
    from scripts.test_selective_api_managed_proxy_host import Fixture

    npm = Fixture()
    npm.current["forward_host"] = proxy.PROXY_ALIAS
    host = ManagedMarkinaHost(lambda _: dict(npm.current), lambda _, data: npm.current.update(data),
                              lambda: None, lambda *_: None,
                              targets=(proxy.PROXY_ALIAS, proxy.SIGNUP_PROXY_ALIAS))
    host.prepare()
    host.switch()
    assert npm.current["forward_host"] == proxy.SIGNUP_PROXY_ALIAS
    host.restore()
    assert npm.current["forward_host"] == proxy.PROXY_ALIAS
