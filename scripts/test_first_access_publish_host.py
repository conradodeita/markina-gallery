from copy import deepcopy

import pytest

from scripts.first_access_publish_host import (
    RouteRecoveryRequired,
    switch_routes,
    switch_worker_and_routes,
)
from scripts.selective_api_managed_proxy_host import HOST_PATH, ManagedMarkinaHost


@pytest.mark.parametrize("failure", [None, "portal", "host", "verification"])
def test_first_access_promotes_or_restores_all_three_routes(failure):
    current = {"wildcard": b"old wildcard", "portal": b"old portal"}
    replacement = {"wildcard": b"new wildcard", "portal": b"new portal"}
    files = {name: (value, replacement[name]) for name, value in current.items()}
    original_host = {
        "id": 3, "domain_names": ["markina.pickyourpic.com.br"], "enabled": True,
        "forward_scheme": "http", "forward_port": 80, "forward_host": "old-proxy",
    }
    host = deepcopy(original_host)
    events = []
    reloaded = []

    def record(event, detail=None):
        events.append(event)

    def get(path):
        assert path == HOST_PATH
        return host

    def put(path, payload):
        assert path == HOST_PATH
        if payload["forward_host"] == "new-proxy":
            assert current == replacement
        host.update(payload)
        if failure == "host" and host["forward_host"] == "new-proxy":
            raise RuntimeError("response lost")

    def write(name, expected, desired):
        assert current[name] == expected
        current[name] = desired
        if failure == "portal" and name == "portal" and desired == replacement[name]:
            raise RuntimeError("write response lost")

    def verify():
        assert current == replacement
        assert host["forward_host"] == "new-proxy"
        if failure == "verification":
            raise RuntimeError("probe failed")

    def verify_restored():
        assert current == {name: values[0] for name, values in files.items()}
        assert host == original_host

    managed = ManagedMarkinaHost(get, put, lambda: None, record, targets=("old-proxy", "new-proxy"))
    arguments = {"read": current.__getitem__, "write": write, "check": lambda reload=False: reloaded.append(reload),
                     "verify": verify, "verify_restored": verify_restored, "record": record}

    if failure is None:
        switch_routes(managed, files, **arguments)
        assert events[-1] == "first_access_published_verified"
        assert reloaded == [False]
        verify()
    else:
        with pytest.raises(RuntimeError):
            switch_routes(managed, files, **arguments)
        assert events[-1] == "first_access_routes_restored"
        assert reloaded[-1] is True
        verify_restored()

@pytest.mark.parametrize("route_error, restore", [
    (None, False), (ValueError, True), (RouteRecoveryRequired, False),
])
def test_worker_precedes_routes_and_restores_only_after_safe_route_failure(route_error, restore):
    events = []

    class Worker:
        def replace(self, body):
            events.append(("worker", body))

        def restore(self):
            events.append("restore-worker")

    def change_routes():
        events.append("routes")
        if route_error:
            raise route_error("route error")

    def switch():
        switch_worker_and_routes(
            Worker(), {"Image": "candidate"}, verify_worker=lambda: events.append("healthy"),
            change_routes=change_routes,
        )

    if route_error:
        with pytest.raises(route_error):
            switch()
    else:
        switch()
    assert events == [("worker", {"Image": "candidate"}), "healthy", "routes"] + (
        ["restore-worker"] if restore else []
    )
