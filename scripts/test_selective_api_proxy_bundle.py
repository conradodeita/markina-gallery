import json
from pathlib import Path

import pytest

from scripts import selective_api_proxy_bundle as bundle


def test_prepare_bundle_is_content_addressed_and_never_rewrites(tmp_path, monkeypatch):
    default = (Path(__file__).resolve().parents[1] / "docker/nginx/nginx.conf").read_bytes().replace(b"\r\n", b"\n")
    source = {"nginx.conf": b"nginx", "mime.types": b"mime", "default.conf": default}
    monkeypatch.setattr(bundle, "FILES", {name: bundle.digest(data) for name, data in source.items()})
    parent = tmp_path.resolve()
    first = bundle.prepare_proxy_bundle(parent, source)
    manifest = json.loads((first / "manifest.json").read_text())
    assert first.name == bundle.canonical_hash(manifest)
    assert (first / "nginx.conf").read_bytes() == source["nginx.conf"]
    assert (first / "mime.types").read_bytes() == source["mime.types"]
    assert (first / "default.conf").read_bytes().count(b"proxy_pass http://api-31b8396d:8000;") == 2
    with pytest.raises(FileExistsError):
        bundle.prepare_proxy_bundle(parent, source)
    with pytest.raises(bundle.BundleError, match="proxy_source_drift"):
        bundle.prepare_proxy_bundle(parent, {**source, "mime.types": b"drift"})


def test_edge_render_fails_closed_and_limits_edits(monkeypatch):
    name = "proxy_host/3.conf"
    _, old, new, count = bundle.EDGE[name]
    source = b"server {\n  " + old + b"\n  server_name markina.pickyourpic.com.br;\n}\n"
    monkeypatch.setitem(bundle.EDGE, name, (bundle.digest(source), old, new, count))
    assert bundle.render_edge(name, source) == source.replace(old, new)
    with pytest.raises(bundle.BundleError, match="edge_source_drift"):
        bundle.render_edge(name, source + b"\n")
    with pytest.raises(bundle.BundleError, match="edge_file_outside_scope"):
        bundle.render_edge("proxy_host/4.conf", source)


def test_edge_handoff_recovers_when_second_write_is_uncertain(monkeypatch):
    sources = {}
    for name, (_, old, new, count) in bundle.EDGE.items():
        source = b"\n".join([old] * count)
        sources[name] = source
        monkeypatch.setitem(bundle.EDGE, name, (bundle.digest(source), old, new, count))
    current = dict(sources)
    reloads = []
    journal = []

    def replace(name, expected, desired):
        assert current[name] == expected
        current[name] = desired
        if name == "proxy_host/3.conf" and desired != sources[name]:
            raise OSError("synthetic lost write response")

    edge = bundle.EdgeHandoff(current.__getitem__, replace, lambda: reloads.append(dict(current)),
                              lambda: None, lambda event, detail: journal.append((event, detail)))
    edge.prepare()
    with pytest.raises(OSError):
        edge.switch()
    assert not reloads
    edge.restore()
    assert current == sources
    assert reloads == [sources]
    assert [detail for event, detail in journal if event == "edge_restore_intent"] == [
        "proxy_host/3.conf", "custom/http_top.conf",
    ]


def test_edge_refuses_external_drift_before_writes(monkeypatch):
    current = {}
    for name, (_, old, new, count) in bundle.EDGE.items():
        data = b"\n".join([old] * count)
        current[name] = data
        monkeypatch.setitem(bundle.EDGE, name, (bundle.digest(data), old, new, count))
    writes = []
    edge = bundle.EdgeHandoff(current.__getitem__, lambda *args: writes.append(args),
                              lambda: None, lambda: None, lambda *_args: None)
    edge.prepare()
    current["proxy_host/3.conf"] += b"\nexternal modification"
    with pytest.raises(bundle.BundleError, match="edge_source_drift"):
        edge.switch()
    assert not writes
