"""Reversible update of the Markina-owned proxy-host record in NPM 2.15.1."""

import json
import urllib.request
from copy import deepcopy

from scripts.selective_api_proxy_bundle import PROXY_ALIAS, render_edge

HOST_PATH = "/api/nginx/proxy-hosts/3"
ORIGINAL_ALIAS = "markina-homolog-nginx"
VOLATILE_FIELDS = frozenset({"modified_on", "updated_at", "meta"})


class ManagedHostError(RuntimeError):
    pass


def snapshot(raw, targets=(ORIGINAL_ALIAS, PROXY_ALIAS)):
    if (
        not isinstance(raw, dict)
        or type(raw.get("id")) is not int
        or raw["id"] != 3
        or raw.get("domain_names") != ["markina.pickyourpic.com.br"]
        or raw.get("enabled") not in (True, 1)
        or raw.get("forward_scheme") != "http"
        or raw.get("forward_port") != 80
        or raw.get("forward_host") not in targets
    ):
        raise ManagedHostError("npm_host_identity_changed")
    return deepcopy({key: value for key, value in raw.items() if key not in VOLATILE_FIELDS})


class ManagedMarkinaHost:
    """Update the persisted record; never write the generated proxy-host file."""

    def __init__(self, get, put, guard, journal, *, targets=(ORIGINAL_ALIAS, PROXY_ALIAS)):
        self._source, self._target = targets
        self._get = get
        self._put = put
        self._guard = guard
        self._journal = journal
        self._original = None
        self._candidate = None
        self._attempted = False

    def prepare(self):
        self._guard()
        if self._original is not None:
            raise ManagedHostError("npm_host_already_prepared")
        original = snapshot(self._get(HOST_PATH), (self._source, self._target))
        if original["forward_host"] != self._source:
            raise ManagedHostError("npm_host_baseline_changed")
        self._original = original
        self._candidate = {**original, "forward_host": self._target}

    def switch(self):
        self._guard()
        if self._original is None or self._attempted:
            raise ManagedHostError("npm_switch_not_prepared")
        if snapshot(self._get(HOST_PATH), (self._source, self._target)) != self._original:
            raise ManagedHostError("npm_host_baseline_changed")
        self._journal("npm_host_switch_intent", self._target)
        self._attempted = True
        self._put(HOST_PATH, {"forward_host": self._target})
        if snapshot(self._get(HOST_PATH), (self._source, self._target)) != self._candidate:
            raise ManagedHostError("npm_host_switch_unverified")
        self._journal("npm_host_switched", self._target)

    def restore(self):
        if not self._attempted:
            return
        self._guard()
        observed = snapshot(self._get(HOST_PATH), (self._source, self._target))
        if observed == self._candidate:
            self._journal("npm_host_restore_intent", self._source)
            try:
                self._put(HOST_PATH, {"forward_host": self._source})
            except Exception:  # noqa: BLE001 - a failed response can follow a committed update.
                self._journal("npm_host_restore_response_uncertain", self._source)
            observed = snapshot(self._get(HOST_PATH), (self._source, self._target))
        if observed != self._original:
            raise ManagedHostError("npm_host_restore_conflict")
        self._journal("npm_host_restored", self._source)
        self._attempted = False

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class NpmHostTransport:
    """Use an ephemeral administrative token supplied by the protected caller."""

    def __init__(self, token, *, targets=(ORIGINAL_ALIAS, PROXY_ALIAS)):
        if not isinstance(token, str) or not token or any(character.isspace() for character in token):
            raise ManagedHostError("npm_token_unavailable")
        self._targets = targets
        self._token = token
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def _request(self, method, path, payload=None):
        if path != HOST_PATH:
            raise ManagedHostError("npm_request_scope_invalid")
        data = None if payload is None else json.dumps(payload).encode()
        request = urllib.request.Request(
            "http://127.0.0.1:81" + HOST_PATH, data=data, method=method,
            headers={"Authorization": "Bearer " + self._token, "Content-Type": "application/json"},
        )
        try:
            with self._opener.open(request, timeout=15) as response:
                raw = response.read(65537)
            if len(raw) > 65536:
                raise ManagedHostError("npm_response_invalid")
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise ManagedHostError("npm_response_invalid")
            return result
        except urllib.error.HTTPError as exc:
            if method == "GET" and exc.code in {401, 403}:
                raise ManagedHostError("npm_authentication_refused") from None
            raise ManagedHostError("npm_request_unavailable") from None
        except (OSError, ValueError):
            raise ManagedHostError("npm_request_unavailable") from None

    def get(self, path):
        return self._request("GET", path)

    def put(self, path, payload):
        if (not isinstance(payload, dict) or set(payload) != {"forward_host"}
                or payload["forward_host"] not in self._targets):
            raise ManagedHostError("npm_request_scope_invalid")
        self._request("PUT", path, payload)

class PersistedEdgeHandoff:
    """Prepare the custom wildcard file and update Markina via the NPM record."""

    WILDCARD = "custom/http_top.conf"

    def __init__(self, host, read, replace, check_proxy, reload_proxy, guard, journal, *, render=render_edge):
        self._render = render
        self._host = host
        self._read = read
        self._replace = replace
        self._check_proxy = check_proxy
        self._reload_proxy = reload_proxy
        self._guard = guard
        self._journal = journal
        self._original = None
        self._candidate = None
        self._attempted = False

    def prepare(self):
        self._guard()
        if self._original is not None:
            raise ManagedHostError("npm_edge_already_prepared")
        source = self._read(self.WILDCARD)
        candidate = self._render(self.WILDCARD, source)
        self._host.prepare()
        self._original = source
        self._candidate = candidate

    def switch(self):
        self._guard()
        if self._original is None or self._attempted:
            raise ManagedHostError("npm_edge_not_prepared")
        self._journal("wildcard_switch_intent", self.WILDCARD)
        self._attempted = True
        self._replace(self.WILDCARD, self._original, self._candidate)
        if self._read(self.WILDCARD) != self._candidate:
            raise ManagedHostError("wildcard_switch_unverified")
        self._check_proxy()
        # The managed NPM update persists the hostname and reloads the edge.
        self._host.switch()
        self._journal("wildcard_switch_verified", self.WILDCARD)

    def restore(self):
        if not self._attempted:
            return
        self._guard()
        observed = self._read(self.WILDCARD)
        if observed == self._candidate:
            self._journal("wildcard_restore_intent", self.WILDCARD)
            self._replace(self.WILDCARD, self._candidate, self._original)
        if self._read(self.WILDCARD) != self._original:
            raise ManagedHostError("wildcard_restore_conflict")
        self._host.restore()
        self._check_proxy()
        # A failed NPM switch may never have triggered its own reload.
        self._reload_proxy()
        self._journal("wildcard_restored", self.WILDCARD)
        self._attempted = False
