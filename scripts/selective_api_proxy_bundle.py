"""Prepare versioned Nginx inputs without changing the installed proxy."""

import hashlib
import json
from pathlib import Path

from scripts.selective_api_proxy_config import candidate_config
from scripts.selective_recovery_0138_inventory import canonical_hash

PROXY_ALIAS = "markina-0138-15f4024c"
FILES = {
    "nginx.conf": "4dee6b0c7c8278f6a9b827261c25d3215c9ea8955e41ff7fe3eabdd5297edce7",
    "mime.types": "6f95d1d7d75e3c072907d845622a69d23110d1266c16ff122b3109b8b21f3ae9",
    "default.conf": "0ab727b84f86e6a0d2b637ef7079ab1202296de4a53b9a6c9185a971a5be6c01",
}
EDGE = {
    "custom/http_top.conf": (
        "8ceb0cc4279c939ad92abadf4afaa0a4c5c913f4df871802847454637ff1c26a",
        b"proxy_pass http://markina-homolog-nginx:80", b"proxy_pass http://markina-0138-15f4024c:80", 2,
    ),
    "proxy_host/3.conf": (
        "8b436ce64af9ce1c96a5bcb491740fe0f453e3598467a3c7a699c0d524ff31e5",
        b'set $server         "markina-homolog-nginx";', b'set $server         "markina-0138-15f4024c";', 1,
    ),
}
MAX_FILE_BYTES = 65536


class BundleError(RuntimeError):
    pass


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def render_edge(name: str, source: bytes) -> bytes:
    if name not in EDGE:
        raise BundleError("edge_file_outside_scope")
    expected, old, new, count = EDGE[name]
    if len(source) > MAX_FILE_BYTES or digest(source) != expected or source.count(old) != count:
        raise BundleError("edge_source_drift")
    return source.replace(old, new)


def prepare_proxy_bundle(parent: Path, source: dict[str, bytes]) -> Path:
    """Write only to a newly created content-addressed directory."""
    if parent.resolve() != parent or not parent.is_dir() or set(source) != set(FILES):
        raise BundleError("proxy_bundle_scope_invalid")
    if any(len(source[name]) > MAX_FILE_BYTES or digest(source[name]) != expected
           for name, expected in FILES.items()):
        raise BundleError("proxy_source_drift")
    contents = {**source, "default.conf": candidate_config(source["default.conf"])}
    manifest = {
        "schema": "pyp-selective-api-proxy-bundle-v1",
        "network_alias": PROXY_ALIAS,
        "source": FILES,
        "output": {name: digest(content) for name, content in sorted(contents.items())},
    }
    target = parent / canonical_hash(manifest)
    target.mkdir(mode=0o700)
    for name, content in contents.items():
        with (target / name).open("xb") as stream:
            stream.write(content)
    with (target / "manifest.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2, sort_keys=True)
        stream.write("\n")
    return target

class EdgeHandoff:
    """Change only the reviewed edge files and reload after both are verified."""

    def __init__(self, read, replace, reload, guard, journal):
        self._read = read
        self._replace = replace
        self._reload = reload
        self._guard = guard
        self._journal = journal
        self._originals = {}
        self._candidates = {}
        self._attempted = []

    def prepare(self):
        self._guard()
        self._originals = {name: self._read(name) for name in EDGE}
        self._candidates = {name: render_edge(name, data) for name, data in self._originals.items()}

    def switch(self):
        self._guard()
        if not self._candidates or self._attempted:
            raise BundleError("edge_switch_not_prepared")
        if any(self._read(name) != original for name, original in self._originals.items()):
            raise BundleError("edge_source_drift")
        for name in EDGE:
            self._guard()
            self._journal("edge_switch_intent", name)
            self._attempted.append(name)
            self._replace(name, self._originals[name], self._candidates[name])
        if any(self._read(name) != candidate for name, candidate in self._candidates.items()):
            raise BundleError("edge_switch_unverified")
        self._reload()
        self._journal("edge_reloaded", PROXY_ALIAS)

    def restore(self):
        self._guard()
        observed = {name: self._read(name) for name in self._attempted}
        if any(value not in (self._originals[name], self._candidates[name])
               for name, value in observed.items()):
            raise BundleError("edge_restore_conflict")
        for name in reversed(self._attempted):
            self._guard()
            if observed[name] == self._candidates[name]:
                self._journal("edge_restore_intent", name)
                self._replace(name, observed[name], self._originals[name])
        if any(self._read(name) != original for name, original in self._originals.items()):
            raise BundleError("edge_restore_unverified")
        if self._attempted:
            self._reload()
            self._journal("edge_restored", "markina-homolog-nginx")
        self._attempted.clear()
