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
    HEX,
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


def assert_inventory_same(expected, observed, boundary, *, before=None, after=None, exclude=()):
    """Keep exact equality; emit only closed field names, hashes and verified IDs."""
    require(boundary in {"sampling", "revalidation"}, "diagnostic_boundary_invalid")
    if expected == observed:
        return
    fields = [key for key in ("product", "schema", "manifest", "database", "proxy", "peers", "peers_count",
                              "entry", "backup", "networks", "support") if expected.get(key) != observed.get(key)]
    for role in ROLES:
        old, new = expected.get("roles", {}).get(role, {}), observed.get("roles", {}).get(role, {})
        fields.extend("roles." + role + "." + key for key in (
            "id", "image", "configuration", "lifecycle", "state", "restart") if old.get(key) != new.get(key))
    top = {"product", "schema", "manifest", "database", "proxy", "peers", "peers_count", "entry", "backup",
           "networks", "support", "roles"}
    if not fields or (set(expected) | set(observed)) - top:
        # Unknown keys are never repeated; even an attacker-controlled key stays private.
        fields.append("unclassified")
    detail = {"inventory_check": boundary, "changed_fields": fields,
              "expected_hash": digest(expected), "observed_hash": digest(observed)}
    if before is not None and after is not None:
        from scripts.web_only_release_host import peers

        left, right = peers(before, set(exclude)), peers(after, set(exclude))
        changes = []
        for identity in sorted(set(left) | set(right)):
            require(HEX.fullmatch(identity), "diagnostic_identity_invalid")
            old, new = left.get(identity), right.get(identity)
            if old == new:
                continue
            if old is None or new is None:
                changed = ["added" if old is None else "removed"]
            else:
                changed = [key for key in ("image_id", "configuration", "name", "started", "status", "running",
                                           "paused", "restarting", "health", "restarts") if old.get(key) != new.get(key)]
            changes.append({"container": identity, "fields": changed or ["unclassified"]})
        detail.update(peer_changes=changes[:32], peer_changes_count=len(changes))
    print(json.dumps(detail, sort_keys=True), flush=True)
    require(False, "inventory_changed")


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
    observed_revision = schema(docker, selected["db"])
    later_plan = project(later, selected_runtime(later), observed_revision, manifest, exclude)
    assert_inventory_same(plan, later_plan, "sampling", before=items, after=later,
                          exclude={selected[role]["Id"] for role in ROLES} | set(exclude))
    return plan, selected, activity
