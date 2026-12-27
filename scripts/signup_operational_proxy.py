"""Render the signup proxy from the verified, currently published bundle."""

from scripts.selective_api_proxy_bundle import FILES, PROXY_ALIAS, digest
from scripts.selective_api_proxy_config import CANDIDATE_UPSTREAM, ORIGINAL_UPSTREAM, ORIGINAL_SHA256
from scripts.selective_api_stage_models import require
from scripts.signup_operational_inventory import SIGNUP_API_ALIAS

SIGNUP_PROXY_ALIAS = PROXY_ALIAS + "-signup"
PORTAL_SOURCE_HASH = "196744f2d2d96e6f39b3a0ba3de76760bd9987246b431ee5a6817f5eb63f77dd"
WILDCARD_SOURCE_HASH = "23f311d1a680df716977f5fc107f87a953510a28a38af8f3b111b7230c510802"
SIGNUP_UPSTREAM = f"proxy_pass http://{SIGNUP_API_ALIAS}:8000;".encode()


def signup_proxy_inputs(source):
    require(set(source) == set(FILES), "signup_proxy_scope_changed")
    current = source["default.conf"]
    require(current.count(CANDIDATE_UPSTREAM) == 2
            and digest(current.replace(CANDIDATE_UPSTREAM, ORIGINAL_UPSTREAM)) == ORIGINAL_SHA256
            and all(digest(source[name]) == FILES[name] for name in ("nginx.conf", "mime.types")),
            "signup_proxy_source_changed")
    return {**source, "default.conf": current.replace(CANDIDATE_UPSTREAM, SIGNUP_UPSTREAM)}


def signup_wildcard(source):
    """Render only the reviewed wildcard routes for the new proxy."""
    original = f"proxy_pass http://{PROXY_ALIAS}:80".encode()
    candidate = f"proxy_pass http://{SIGNUP_PROXY_ALIAS}:80".encode()
    require(digest(source) == WILDCARD_SOURCE_HASH and source.count(original) == 2,
            "signup_wildcard_source_changed")
    return source.replace(original, candidate)


def signup_edge(identity, **kwargs):
    from scripts.selective_api_oracle_edge import oracle_edge

    return oracle_edge(identity, targets=(PROXY_ALIAS, SIGNUP_PROXY_ALIAS),
                       render=lambda _name, source: signup_wildcard(source), **kwargs)


def prepare_signup_proxy(original, directory, fingerprint, *, guard, journal, docker, create, inspect):
    """Stage the proxy on private aliases using exclusively created configuration files."""
    from scripts.selective_api_stage_models import API_NETWORK, EDGE_NETWORK, PROXY_IMAGE, PROXY_MOUNTS, model

    guard()
    require(original["Name"] == "/" + PROXY_ALIAS and original["Image"] == PROXY_IMAGE
            and directory.resolve() == directory, "signup_proxy_original_changed")
    body = model(original, image=PROXY_IMAGE, alias=SIGNUP_PROXY_ALIAS,
                 networks={API_NETWORK, EDGE_NETWORK}, fingerprint=fingerprint)
    source = {name: docker("exec", original["Id"], "cat", path) for name, path in PROXY_MOUNTS.items()}
    config = signup_proxy_inputs(source)
    guard()
    journal("signup_proxy_bundle_intent", fingerprint)
    directory.mkdir(mode=0o700)
    for name, data in config.items():
        with (directory / name).open("xb") as stream:
            stream.write(data)
    binds = [f"{directory / name}:{path}:ro" for name, path in PROXY_MOUNTS.items()]
    body["HostConfig"].pop("Mounts", None)
    body["HostConfig"]["Binds"] = binds
    guard()
    journal("signup_proxy_create_intent", SIGNUP_PROXY_ALIAS)
    identity = create(SIGNUP_PROXY_ALIAS, body)
    journal("signup_proxy_candidate_identified", identity)
    guard()
    staged = inspect(identity)
    require(staged["Id"] == identity and staged["Name"] == "/" + SIGNUP_PROXY_ALIAS
            and staged["Image"] == PROXY_IMAGE and staged["State"]["Status"] == "created"
            and not staged["HostConfig"].get("PortBindings")
            and staged["HostConfig"].get("Binds") == binds, "signup_proxy_candidate_changed")
    journal("signup_proxy_start_intent", identity)
    docker("start", identity)
    guard()
    docker("exec", identity, "nginx", "-t")
    return identity


class SignupOracleRoute:
    """Prepare and verify the isolated proxy before the managed edge update."""

    def __init__(self, original, directory, fingerprint, *, edge, guard, journal, docker, create, inspect):
        self.original = original
        self.directory = directory
        self.fingerprint = fingerprint
        self.edge = edge
        self.guard = guard
        self.journal = journal
        self.docker = docker
        self.create = create
        self.inspect = inspect
        self.identity = None

    def _probe(self, api):
        self.guard()
        item = self.inspect(self.identity)
        require(item["Id"] == self.identity and item["Name"] == "/" + SIGNUP_PROXY_ALIAS
                and item["State"]["Running"], "signup_proxy_unavailable")
        for path, expected in (("/api/health", b"200"), ("/api/auth/photographer-signup/config", b"404")):
            observed = self.docker(
                "exec", api, "curl", "--silent", "--show-error", "--noproxy", "*",
                "--max-time", "8", "--output", "/dev/null", "--write-out", "%{http_code}",
                "--header", "Host: pickyourpic.com.br",
                f"http://{SIGNUP_PROXY_ALIAS}:80" + path, timeout=12,
            )
            require(observed == expected, "signup_proxy_private_contract_changed")

    def prepare(self, api):
        self.identity = prepare_signup_proxy(
            self.original, self.directory, self.fingerprint, guard=self.guard, journal=self.journal,
            docker=self.docker, create=self.create, inspect=self.inspect,
        )
        self._probe(api)

    def switch(self, api):
        self._probe(api)
        self.edge.switch()

    def restore(self):
        self.edge.restore()


def signup_portal_inputs(source):
    """Change only the reviewed upstream of the root-domain signup portal."""
    old = b"set $pyp_signup_upstream markina-homolog-nginx:80;"
    new = f"set $pyp_signup_upstream {SIGNUP_PROXY_ALIAS}:80;".encode()
    require(digest(source) == PORTAL_SOURCE_HASH and source.count(old) == 1,
            "signup_portal_source_changed")
    return source.replace(old, new)


def verify_signup_portal_closed(url, identity, *, status, docker, guard, timeout=25):
    """Wait for the new Nginx workers while proving the exact backend by access log."""
    import time
    from uuid import uuid4

    deadline = time.monotonic() + timeout
    while True:
        guard()
        marker = uuid4().hex
        require(status(url + "?route_check=" + marker) == 404, "portal_signup_closed_unverified")
        access = docker("logs", "--since", "2m", "--tail", "2500", identity)
        if f"GET /auth/photographer-signup/config?route_check={marker} HTTP/".encode() in access:
            return
        require(time.monotonic() < deadline, "portal_candidate_route_unverified")
        time.sleep(1)
