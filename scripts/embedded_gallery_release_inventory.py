"""Coleta somente-leitura para revisão local do operador de promoção."""

import hashlib
import json
import re
import subprocess
import sys

ORIGIN = "markina.pickyourpic.com.br"
INTERNAL = "markina-gallery_internal"
EDGE = "npm-network"
API = "api-automatic-subdomain-c2c6fe53"
WEB = "web-automatic-subdomain-c2c6fe53"
PROXY = "proxy-automatic-subdomain-c2c6fe53"
NPM = "nginx-proxy-manager"
WORKER = "markina-gallery-worker-1"
SERVICES = {API: (INTERNAL,), WEB: (INTERNAL,), PROXY: (INTERNAL, EDGE),
            NPM: (EDGE,), WORKER: (INTERNAL,)}
CONFIGS = {
    "public_route": (NPM, "/data/nginx/proxy_host/3.conf"),
    "wildcard_route": (NPM, "/data/nginx/custom/http_top.conf"),
    "signup_route": (NPM, "/data/nginx/custom/server_dead.conf"),
    "internal_route": (PROXY, "/etc/nginx/conf.d/default.conf"),
    "internal_main": (PROXY, "/etc/nginx/nginx.conf"),
}
PROXY_MOUNTS = {
    NPM: ("/data",),
    PROXY: ("/etc/nginx/nginx.conf", "/etc/nginx/conf.d/default.conf", "/etc/nginx/mime.types"),
}
SCHEMA_PROBE = """
import os
from sqlalchemy import create_engine
engine = create_engine(os.environ["DATABASE_URL"])
with engine.connect() as connection:
    connection.exec_driver_sql("SET TRANSACTION READ ONLY")
    connection.exec_driver_sql("SET LOCAL statement_timeout = '5s'")
    revisions = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalars().all()
    if len(revisions) != 1:
        raise ValueError("ambiguous revision")
    print(revisions[0])
    connection.rollback()
"""


class InventoryRefused(ValueError):
    """Falha sanitizada com uma categoria fixa."""


def require(condition, category="inventory_divergence"):
    if not condition:
        raise InventoryRefused(category)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def docker(*args, data=None):
    return subprocess.run(["docker", *args], input=data, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, timeout=15, check=True).stdout


def service_records(raw):
    containers = {item["Name"].removeprefix("/"): item for item in json.loads(raw)}
    require(set(containers) == set(SERVICES), "service_set")
    records = {}
    for name, networks in SERVICES.items():
        item = containers[name]
        state = item["State"]
        require(state["Running"] and re.fullmatch(r"sha256:[0-9a-f]{64}", item["Image"]), "service_state")
        require(re.fullmatch(r"[0-9a-f]{64}", item["Id"]), "service_identity")
        attached = item["NetworkSettings"]["Networks"]
        require(set(networks) <= set(attached), "service_network")
        if name in (API, WEB, PROXY):
            require(not item["HostConfig"].get("PortBindings"), "service_ports")
            require(all(name in (attached[network].get("Aliases") or []) for network in networks), "service_alias")
        mounts = []
        for destination in PROXY_MOUNTS.get(name, ()):
            selected = [mount for mount in item["Mounts"] if mount["Destination"] == destination]
            require(len(selected) == 1 and selected[0]["Type"] == "bind", "proxy_mount")
            mount = selected[0]
            require(type(mount["RW"]) is bool and mount["RW"] == (name == NPM), "proxy_mount_mode")
            require(isinstance(mount["Source"], str) and mount["Source"].startswith("/"), "proxy_mount")
            mounts.append({"destination": destination, "read_only": not mount["RW"],
                           "source_sha256": digest(mount["Source"].encode())})
        records[name] = {
            "id": item["Id"], "image": item["Image"], "started_at": state["StartedAt"],
            "health": (state.get("Health") or {}).get("Status", "none"),
            "networks": sorted(networks), "mounts": mounts,
        }
    return records


def route_records(configs):
    require(set(configs) == set(CONFIGS))
    require(all(0 < len(data) <= 65536 for data in configs.values()))
    public = configs["public_route"]
    require(re.search(rb"(?m)^\s*server_name\s+" + re.escape(ORIGIN.encode()) + rb"\s*;", public), "public_origin")
    require(re.findall(rb'(?m)^\s*set\s+\$server\s+"([^"]+)";', public) == [PROXY.encode()], "public_proxy")
    require(re.findall(rb'(?m)^\s*set\s+\$port\s+"?([0-9]+)"?;', public) == [b"80"], "public_proxy_port")
    require(f"proxy_pass http://{PROXY}:80;".encode() in configs["wildcard_route"], "wildcard_route")
    require(f"set $pyp_signup_upstream {PROXY}:80;".encode() in configs["signup_route"], "signup_route")
    internal = configs["internal_route"]
    require(f"proxy_pass http://{API}:8000;".encode() in internal, "api_route")
    web_target = f"http://{WEB}:3000".encode()
    direct_web = re.search(rb"(?m)^[ \t]*proxy_pass[ \t]+" + re.escape(web_target) + rb"[ \t]*;", internal)
    web_variables = re.findall(rb"(?m)^[ \t]*set[ \t]+\$markina_web[ \t]+([^;\s]+)[ \t]*;", internal)
    variable_web = (
        bool(web_variables) and set(web_variables) == {web_target}
        and re.search(rb"(?m)^[ \t]*proxy_pass[ \t]+\$markina_web[ \t]*;", internal)
    )
    require(direct_web or variable_web, "web_route")
    return {
        "origin": f"https://{ORIGIN}", "edge": NPM, "internal_proxy": PROXY,
        "edge_to_proxy_port": 80, "api": {"alias": API, "port": 8000},
        "web": {"alias": WEB, "port": 3000},
        "config_sha256": {name: digest(content) for name, content in sorted(configs.items())},
    }


def read_stage(run, category, *args, **kwargs):
    try:
        return run(*args, **kwargs)
    except (OSError, subprocess.SubprocessError):
        raise InventoryRefused(category) from None


def snapshot(run=docker):
    services = service_records(read_stage(run, "service_inspect", "container", "inspect", *SERVICES))
    configs = {
        role: read_stage(run, f"read_{role}", "exec", services[name]["id"], "cat", path)
        for role, (name, path) in CONFIGS.items()
    }
    schema = read_stage(run, "schema_query", "exec", "-i", services[API]["id"], "python", "-B", "-",
                        data=SCHEMA_PROBE.encode()).decode("ascii", errors="replace").strip()
    require(re.fullmatch(r"[0-9]{8}_[0-9]{4}", schema), "schema_format")
    return {"schema": schema, "services": services, "routing": route_records(configs)}


def collect(run=docker):
    first = snapshot(run)
    require(first == snapshot(run), "snapshot_drift")
    return {"inventory": first, "fingerprint": digest(json.dumps(first, sort_keys=True).encode())}


if __name__ == "__main__":
    try:
        print(json.dumps(collect(), sort_keys=True))
    except InventoryRefused as error:
        sys.exit(f"inventario_recusado:{error}")
    except Exception:  # noqa: BLE001 - nunca imprimir conteúdo de configuração ou comandos.
        sys.exit("inventario_incompleto_ou_divergente")
