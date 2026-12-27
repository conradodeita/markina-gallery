"""Bind the selective edge handoff to the reviewed Oracle NPM instance."""

from pathlib import Path

from scripts.selective_api_managed_proxy_host import ManagedMarkinaHost, NpmHostTransport, PersistedEdgeHandoff
from scripts.selective_api_proxy_config import replace_config
from scripts.selective_api_stage_models import require

NPM_NAME = "nginx-proxy-manager"
NPM_IMAGE = "sha256:bd94715ff0d6f11047446b2c149d4adb45deaa8e18152b34befb13945b3dbd7b"
NPM_DATA = Path("/home/ubuntu/docker/npm/data")
WILDCARD = PersistedEdgeHandoff.WILDCARD


def oracle_edge(identity, *, inspect, docker, approval, journal, token, targets=None, render=None):
    """Construct the edge handoff without causing any effects."""
    target_options = {} if targets is None else {"targets": targets}
    transport = NpmHostTransport(token, **target_options)

    def guard():
        approval()
        item, = inspect("container", "inspect", identity)
        mounts = [mount for mount in item["Mounts"] if mount["Destination"] == "/data"]
        require(item["Id"] == identity and item["Name"] == "/" + NPM_NAME
                and item["Image"] == NPM_IMAGE and item["State"]["Running"]
                and len(mounts) == 1 and mounts[0]["Type"] == "bind"
                and mounts[0]["Source"] == str(NPM_DATA) and mounts[0]["RW"] is True,
                "selective_edge_identity_changed")

    def read(name):
        require(name == WILDCARD, "selective_edge_file_outside_scope")
        guard()
        return docker("exec", identity, "cat", f"/data/nginx/{WILDCARD}")

    def replace(name, expected, replacement):
        require(name == WILDCARD, "selective_edge_file_outside_scope")
        guard()
        replace_config(NPM_DATA / "nginx" / WILDCARD, expected=expected, replacement=replacement)

    def check():
        guard()
        docker("exec", identity, "nginx", "-t")

    def reload():
        guard()
        docker("exec", identity, "nginx", "-s", "reload")

    host = ManagedMarkinaHost(transport.get, transport.put, guard, journal, **target_options)
    render_options = {} if render is None else {"render": render}
    return PersistedEdgeHandoff(host, read, replace, check, reload, guard, journal, **render_options)
