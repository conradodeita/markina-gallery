"""Observe the active deployment and model only the staged API/web pair."""

from __future__ import annotations

import re
from urllib.error import URLError

from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_host_observation import lifecycle_configuration
from scripts.login_photo_release_contract import PROFILE, ROLES, validate_manifest
from scripts.owner_wallet_release_stage import docker, image, prove_model
from scripts.web_only_release_contract import digest, validate_role_image
from scripts.web_only_release_host import containers, http_health, peers

INITIAL_SCHEMA = "20261204_0134"
TARGET_SCHEMA = "20261207_0135"
API_WEB_PROFILE = "api-web-0135-v1"
NAMES = {"api": "markina-gallery-api-1", "web": "markina-gallery-web-1",
         "db": "markina-gallery-db-1", "proxy": "markina-gallery-nginx-1"}
PROJECT = re.compile(r"markina-gallery(?:-app-[0-9a-f]{32})?")
SCHEMA_QUERY = b"""BEGIN TRANSACTION READ ONLY;
SET LOCAL statement_timeout='5s';
SELECT version_num FROM public.alembic_version ORDER BY version_num;
COMMIT;
"""


def require(condition, criterion):
    if not condition:
        raise ValueError("login_photo_" + criterion)


def select_runtime(items):
    selected = {}
    for role, name in NAMES.items():
        matches = [item for item in items.values() if item["Name"] == "/" + name]
        require(len(matches) == 1, "container_identity_invalid_" + role)
        item = matches[0]
        labels = item["Config"]["Labels"]
        expected_role = "nginx" if role == "proxy" else role
        require(PROJECT.fullmatch(labels.get("com.docker.compose.project", ""))
                and labels.get("com.docker.compose.service") == expected_role, "container_labels_invalid_" + role)
        state = item["State"]
        require(state.get("Running") is True and not state.get("Paused") and not state.get("Restarting")
                and state.get("Health", {}).get("Status") == "healthy", "container_unhealthy_" + role)
        selected[role] = item
    return selected


def schema_revision(db):
    output = docker("exec", "-i", db["Id"], "sh", "-c",
                    'exec psql -XqAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
                    data=SCHEMA_QUERY, timeout=10)
    revisions = output.decode().splitlines()
    require(len(revisions) == 1 and revisions[0] in {INITIAL_SCHEMA, TARGET_SCHEMA}, "schema_unknown")
    return revisions[0]


def observe(manifest, revision, build_run, *, schema=INITIAL_SCHEMA):
    validate_manifest(manifest, revision, build_run)
    items = containers()
    selected = select_runtime(items)
    require(schema in {INITIAL_SCHEMA, TARGET_SCHEMA} and schema_revision(selected["db"]) == schema,
            "initial_schema_invalid")
    try:
        http_health()
    except (URLError, TimeoutError):
        raise ValueError("login_photo_http_unhealthy") from None
    originals = bridge.adoption_runtime_binding({role: selected[role] for role in ROLES})
    replace = {}
    for role in ROLES:
        original = selected[role]
        descriptor = manifest["images"][role]
        candidate = image(descriptor["tag"])
        validate_role_image(candidate, {**descriptor, "product_sha": revision}, role)
        require(candidate["Id"] != original["Image"], "candidate_already_active_" + role)
        replace[role] = {
            "original": originals[role],
            "original_lifecycle": lifecycle_configuration(original),
            "original_started": original["State"]["StartedAt"],
            "candidate_image": candidate["Id"],
            "model_digest": prove_model(bridge, role, original, image(original["Image"]), candidate, revision),
        }
    peer_bindings = peers(items, {selected[role]["Id"] for role in ROLES})
    return {
        "profile": API_WEB_PROFILE if schema == TARGET_SCHEMA else PROFILE,
        "revision": revision,
        "build_run_id": build_run,
        "manifest_digest": digest(manifest),
        "schema": schema,
        "replace": replace,
        "proxy": selected["proxy"]["Id"],
        "database": selected["db"]["Id"],
        "peers_digest": digest(peer_bindings),
        "peers_count": len(peer_bindings),
    }, selected
