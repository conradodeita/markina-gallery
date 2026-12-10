"""Read-only inventory. Dynamic queue progress never changes a release approval."""

from __future__ import annotations

import copy
import json
import re

from scripts.tenant_facial_photo_0136_artifacts import (
    probe,
    prove_layers,
    prove_runtime,
    validate_manifest,
)
from scripts.tenant_facial_photo_0136_contract import (
    FINAL,
    MARKER,
    PRODUCT,
    ROLES,
    START,
    digest,
    require,
    verify_web_base,
)

NAMES = {role: "markina-gallery-" + role + "-1" for role in (
    "api", "web", "db", "nginx", "worker", "face-search-worker", "face-maintenance-worker",
    "face-index-worker", "preview-adjustment-worker",
)}
PROJECT = re.compile(r"markina-gallery(?:-app-[a-f0-9]{32})?")
SCHEMA_SQL = b"""BEGIN READ ONLY;
SET LOCAL statement_timeout='5s';
SELECT version_num FROM public.alembic_version ORDER BY version_num;
ROLLBACK;
"""
ACTIVITY_SQL = b"""BEGIN READ ONLY;
SET LOCAL statement_timeout='5s';
SELECT json_build_object(
 'jobs', (SELECT coalesce(json_object_agg(status,n),'{}'::json) FROM
   (SELECT status,count(*) n FROM public.facial_job GROUP BY status) s),
 'tenant_waiters', (SELECT count(*) FROM pg_locks
   WHERE relation='public.tenant'::regclass AND database=(SELECT oid FROM pg_database WHERE datname=current_database())
   AND NOT granted));
ROLLBACK;
"""
RESTRICTED_SQL = b"""BEGIN READ ONLY;
SET LOCAL statement_timeout='5s';
SELECT count(*) FROM public.tenant WHERE NOT facial_library_enabled OR NOT facial_camera_enabled;
ROLLBACK;
"""


def sql(run, database, query):
    require(query in (SCHEMA_SQL, ACTIVITY_SQL, RESTRICTED_SQL), "query_out_of_scope")
    return run("exec", "-i", database["Id"], "sh", "-c",
               'exec psql -XqAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
               data=query, timeout=10).decode().strip()


def schema(run, database):
    value = sql(run, database, SCHEMA_SQL)
    require(value in {START, FINAL}, "schema_unknown")
    return value


def selected_runtime(items):
    selected = {}
    for role, name in NAMES.items():
        matches = [item for item in items.values() if item["Name"] == "/" + name]
        require(len(matches) == 1, "runtime_identity_invalid")
        item = matches[0]
        labels, state = item["Config"].get("Labels", {}), item["State"]
        project = labels.get("com.docker.compose.project", "")
        require(PROJECT.fullmatch(project)
                and labels.get("com.docker.compose.service") == role, "runtime_labels_invalid")
        require(state["Running"] and not state.get("Paused") and not state.get("Restarting")
                and state.get("Health", {}).get("Status") == "healthy", "runtime_unhealthy")
        selected[role] = item
        require(not any(other["Id"] != item["Id"] and other["State"]["Running"]
                        and PROJECT.fullmatch(other["Config"].get("Labels", {}).get("com.docker.compose.project", ""))
                        and other["Config"].get("Labels", {}).get("com.docker.compose.service") == role
                        for other in items.values()), "duplicate_active_runtime")
    return selected


def configuration(item):
    projected = copy.deepcopy(item)
    config = projected["Config"]
    config.pop("Image", None)
    config.get("Labels", {}).pop(MARKER, None)
    host = projected["HostConfig"]
    if host.get("OomKillDisable") is False:
        host["OomKillDisable"] = None  # The already proven unset Docker default only.
    return digest({"config": config, "host": host, "mounts": projected["Mounts"]})


def binding(item):
    from scripts.facial_concurrency_0135_runtime import state_fingerprint
    from scripts.global_postgresql_host_observation import lifecycle_configuration

    return {"id": item["Id"], "image": item["Image"], "configuration": configuration(item),
            "lifecycle": lifecycle_configuration(item), "state": state_fingerprint(item),
            "restart": copy.deepcopy(item["HostConfig"]["RestartPolicy"])}


def peers_digest(items, exclude):
    from scripts.web_only_release_host import peers

    return digest(peers(items, set(exclude)))


def project(items, selected, revision, manifest, exclude=()):
    require(revision in {START, FINAL}, "schema_unknown")
    replaced = {selected[role]["Id"] for role in ROLES}
    return {"product": PRODUCT, "schema": revision, "manifest": digest(manifest),
            "roles": {role: binding(selected[role]) for role in ROLES},
            "database": selected["db"]["Id"], "proxy": selected["nginx"]["Id"],
            "peers": peers_digest(items, replaced | set(exclude)),
            "peers_count": len(items) - len(replaced | set(exclude)),
            "entry": {"origin": "https://markina.pickyourpic.com.br", "loopback": "127.0.0.1:8080"}}


def collect(manifest=None, *, exclude=()):
    from scripts.owner_wallet_release_stage import docker, image
    from scripts.web_only_release_host import containers, http_health

    items = containers()
    selected = selected_runtime(items)
    verify_web_base(selected["web"]["Image"])
    require(selected["nginx"]["HostConfig"].get("PortBindings") == {
        "80/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]}, "entry_binding_changed")
    require(all(not selected[role]["HostConfig"].get("PortBindings") for role in NAMES if role != "nginx"),
            "unexpected_public_port")
    revision = schema(docker, selected["db"])
    http_health()
    if manifest is not None:
        validate_manifest(manifest)
        for role in ROLES:
            source = manifest["images"][role]
            require(selected[role]["Image"] == source["base"], "original_image_changed")
            prove_layers(image(source["base"]), image(source["image"]))
            proof = prove_runtime(role, probe(docker, source["base"], role), probe(docker, source["image"], role))
            require(proof == source["proof"], "artifact_proof_changed")
    plan = project(items, selected, revision, manifest, exclude)
    activity = json.loads(sql(docker, selected["db"], ACTIVITY_SQL))
    require(set(activity) == {"jobs", "tenant_waiters"}
            and isinstance(activity["jobs"], dict) and type(activity["tenant_waiters"]) is int
            and activity["tenant_waiters"] >= 0
            and all(key in {"queued", "processing", "completed", "failed", "cancelled"}
                    and type(value) is int and value >= 0 for key, value in activity["jobs"].items()),
            "activity_invalid")
    # Reinspect after probes/queries: incomplete or drifted inventories fail closed.
    later = containers()
    require(project(later, selected_runtime(later), revision, manifest, exclude) == plan
            and schema(docker, selected["db"]) == revision, "inventory_changed")
    return plan, selected, activity
