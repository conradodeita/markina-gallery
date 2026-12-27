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


def test_proxy_preparation_uses_an_exclusive_read_only_bundle(monkeypatch, tmp_path):
    from scripts import selective_api_stage_models as models
    from scripts.test_selective_api_stage_models import make_original

    original = make_original("nginx")
    original.update(Name="/" + proxy.PROXY_ALIAS, Id="a" * 64)
    source = {"nginx.conf": b"nginx", "mime.types": b"mime", "default.conf": b"old"}
    monkeypatch.setattr(proxy, "signup_proxy_inputs", lambda value: {**value, "default.conf": b"new"})
    directory = tmp_path / "candidate"
    created = {}
    commands = []

    def run(*args):
        commands.append(args)
        if args[2:3] == ("cat",):
            return source[Path(args[3]).name]

    def create(name, body):
        created.update(body)
        assert name == proxy.SIGNUP_PROXY_ALIAS
        return "b" * 64

    def inspect(identity):
        return {"Id": identity, "Name": "/" + proxy.SIGNUP_PROXY_ALIAS, "Image": models.PROXY_IMAGE,
                "State": {"Status": "created"}, "HostConfig": created["HostConfig"]}

    assert proxy.prepare_signup_proxy(original, directory, "c" * 64, guard=lambda: None,
                                      journal=lambda *_: None, docker=run, create=create, inspect=inspect) == "b" * 64
    assert (directory / "default.conf").read_bytes() == b"new"
    assert len(created["HostConfig"]["Binds"]) == 3
    assert all(binding.endswith(":ro") for binding in created["HostConfig"]["Binds"])
    assert commands[-2:] == [("start", "b" * 64), ("exec", "b" * 64, "nginx", "-t")]


def test_route_refuses_to_switch_when_private_proxy_fails():
    from types import SimpleNamespace

    route = proxy.SignupOracleRoute(
        {}, None, "fixture", edge=SimpleNamespace(switch=lambda: pytest.fail("edge was changed")),
        guard=lambda: None, journal=lambda *_: None, docker=lambda *_args, **_kwargs: b"503",
        create=None, inspect=lambda identity: {"Id": identity, "Name": "/" + proxy.SIGNUP_PROXY_ALIAS,
                                              "State": {"Running": True}},
    )
    route.identity = "proxy"
    with pytest.raises(StageError, match="signup_proxy_private_contract_changed"):
        route.switch("api")


def test_portal_changes_only_the_reviewed_upstream(monkeypatch):
    source = b"if ($host != pickyourpic.com.br) { return 404; }\nset $pyp_signup_upstream markina-homolog-nginx:80;\n"
    monkeypatch.setattr(proxy, "PORTAL_SOURCE_HASH", proxy.digest(source))
    changed = proxy.signup_portal_inputs(source)
    assert changed.replace(proxy.SIGNUP_PROXY_ALIAS.encode(), b"markina-homolog-nginx") == source
    with pytest.raises(StageError, match="signup_portal_source_changed"):
        proxy.signup_portal_inputs(source + b"# changed")


def test_portal_waits_for_a_probe_in_the_new_backend(monkeypatch):
    import time

    urls = []
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)

    def status(url):
        urls.append(url)
        return 404

    def logs(*_args):
        if len(urls) == 1:
            return b""
        marker = urls[-1].split("=")[-1]
        return f'GET /auth/photographer-signup/config?route_check={marker} HTTP/1.1'.encode()

    proxy.verify_signup_portal_closed("https://fixture.invalid/config", "api", status=status, docker=logs,
                                      guard=lambda: None)
    assert len(urls) == 2 and urls[0] != urls[1]
