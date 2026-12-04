"""Leituras locais B1 limitadas: sem CLI, sinais ou comandos Docker mutáveis."""
from __future__ import annotations

import json
import re
from copy import deepcopy

from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_backup_runtime import WRITERS
from scripts.global_postgresql_legacy_preview import LEGACY_IMAGE

ROLES = WRITERS | {"db"}
HISTORICAL_ROLES = WRITERS | {"face-gemma-index-worker", "raw-development-worker"}
NETWORK_FIELDS = ("Aliases", "Links", "IPAMConfig", "DriverOpts", "GwPriority")
NETWORK_DYNAMIC_FIELDS = {"MacAddress", "NetworkID", "EndpointID", "Gateway", "IPAddress",
                          "IPPrefixLen", "IPv6Gateway", "GlobalIPv6Address",
                          "GlobalIPv6PrefixLen", "DNSNames"}
HANDLER_FILES = {"api": "uvicorn", "worker": "app/worker.py",
                 "preview-adjustment-worker": "app/preview_adjustment/worker.py",
                 **{role: "app/facial/face_worker.py" for role in WRITERS if role.startswith("face-")}}
HANDLER_PROBE = (
    "import hashlib,json,pathlib,sys,sysconfig; "
    "p=(pathlib.Path(sysconfig.get_paths()['purelib'])/'uvicorn/server.py' "
    "if sys.argv[1]=='uvicorn' else pathlib.Path('/app')/sys.argv[1]); "
    "print(json.dumps({'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}))"
)
PSQL_SCRIPT = 'exec psql -X -q -A -t -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
COUNTS_SQL = """BEGIN READ ONLY;
SET LOCAL statement_timeout='5s';
SELECT json_build_object(
 'visibility', current_setting('is_superuser')='on'
     OR pg_has_role(current_user,'pg_read_all_stats','MEMBER'),
 'queued_or_processing', (SELECT count(*) FROM preview_adjustment WHERE status IN ('queued','processing')),
 'open_transactions', (SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()
     AND backend_type='client backend' AND pid<>pg_backend_pid() AND xact_start IS NOT NULL),
 'other_client_sessions', (SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()
     AND backend_type='client backend' AND pid<>pg_backend_pid()));
ROLLBACK;
"""


class ObservationError(ValueError):
    pass


def _hex(value, pattern=r"[a-f0-9]{64}"):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def lifecycle_configuration(item):
    """Stable lifecycle projection; never replaces the full adoption proof."""
    value = {key: item[key] for key in ("Config", "HostConfig", "Mounts")}
    networks = item["NetworkSettings"]["Networks"]
    if not isinstance(networks, dict):
        raise ObservationError("b1_network_inventory_invalid")
    if any(not isinstance(endpoint, dict)
           or set(endpoint) - set(NETWORK_FIELDS) - NETWORK_DYNAMIC_FIELDS
           for endpoint in networks.values()):
        raise ObservationError("b1_network_field_unsupported")
    value["networks"] = {name: {key: endpoint.get(key) for key in NETWORK_FIELDS}
                         for name, endpoint in networks.items()}
    return bridge.digest(value)


def _never_started_candidate(state, name, restarts):
    return (state.get("Status") == "created" and restarts == 0
            and state.get("Pid") == 0 and state.get("ExitCode") == 0
            and state.get("StartedAt") == "0001-01-01T00:00:00Z"
            and state.get("FinishedAt") == "0001-01-01T00:00:00Z"
            and isinstance(name, str)
            and re.fullmatch(r"/pyp-b1-failed-[1-9][0-9]*-(?:api|worker|preview-adjustment-worker)-[a-f0-9]{12}", name) is not None)


def retained_peer_snapshot(item):
    """Private exact snapshot of a reviewed, stopped historical writer."""
    state = item["State"]
    labels = item["Config"].get("Labels") or {}
    if state.get("Status") == "created":
        role = labels.get("com.docker.compose.service", "")
        if (not _hex(labels.get("org.opencontainers.image.revision"), r"[a-f0-9]{40}")
                or not isinstance(item.get("Name"), str)
                or not item["Name"].endswith("-" + role + "-" + item["Id"][:12])):
            raise ObservationError("b1_retained_peer_invalid")
    if (not _hex(item["Id"]) or labels.get("com.docker.compose.service") not in HISTORICAL_ROLES
            or not _hex(labels.get("com.docker.compose.project"), r"markina-gallery(?:-[a-z0-9-]+)?")
            or state.get("Running") is not False or (state.get("Status") != "exited" and not _never_started_candidate(state, item.get("Name"), item.get("RestartCount")))
            or any(state.get(key) is not False for key in ("Paused", "Restarting", "OOMKilled"))
            or type(item.get("RestartCount")) is not int or item["RestartCount"] < 0
            or not isinstance(item.get("Name"), str) or not item["Name"].startswith("/")):
        raise ObservationError("b1_retained_peer_invalid")
    return {"binding": bridge.adoption_runtime_binding({"peer": item})["peer"],
            "name": item["Name"], "restart_count": item["RestartCount"], "state": deepcopy(state)}


class HostObservation:
    """Plan must come from approved protected inventory, not user JSON.

    Every method is read-only. Handler hashes attest reviewed source only; the
    caller must retain source/semantic approval and the shared release lock.
    """

    def __init__(self, plan, network_ids, handler_hashes, *, retained_peers=None):
        self._plan = deepcopy(plan)
        self._networks = deepcopy(network_ids)
        self._handlers = deepcopy(handler_hashes)
        self._retained = deepcopy(retained_peers) if retained_peers is not None else {}
        self._baseline = None
        if (not isinstance(plan, dict) or set(plan) != ROLES
                or not isinstance(network_ids, dict) or not network_ids
                or not isinstance(handler_hashes, dict) or set(handler_hashes) - WRITERS):
            raise ObservationError("b1_observation_plan_invalid")
        for entry in plan.values():
            if (not isinstance(entry, dict)
                    or set(entry) != {"container_id", "image_id", "configuration", "project"}
                    or not _hex(entry["container_id"]) or not _hex(entry["configuration"])
                    or not _hex(entry["image_id"], r"sha256:[a-f0-9]{64}")
                    or not _hex(entry["project"], r"markina-gallery(?:-[a-z0-9-]+)?")):
                raise ObservationError("b1_observation_plan_invalid")
        operational_ids = {entry["container_id"] for entry in plan.values()}
        if not isinstance(self._retained, dict) or len(self._retained) > 256:
            raise ObservationError("b1_retained_inventory_invalid")
        for cid, snapshot in self._retained.items():
            if (not _hex(cid) or cid in operational_ids or not isinstance(snapshot, dict)
                    or set(snapshot) != {"binding", "name", "restart_count", "state"}
                    or not isinstance(snapshot["binding"], dict)
                    or set(snapshot["binding"]) != {"container_id", "image_id", "configuration"}
                    or snapshot["binding"]["container_id"] != cid
                    or not _hex(snapshot["binding"]["image_id"], r"sha256:[a-f0-9]{64}")
                    or not _hex(snapshot["binding"]["configuration"])
                    or not isinstance(snapshot["state"], dict)
                    or snapshot["state"].get("Running") is not False
                    or (snapshot["state"].get("Status") != "exited" and not _never_started_candidate(snapshot["state"], snapshot.get("name"), snapshot.get("restart_count")))
                    or any(snapshot["state"].get(key) is not False for key in ("Paused", "Restarting", "OOMKilled"))
                    or type(snapshot["restart_count"]) is not int or snapshot["restart_count"] < 0
                    or not isinstance(snapshot["name"], str) or not snapshot["name"].startswith("/")):
                raise ObservationError("b1_retained_inventory_invalid")
        if (len({x["container_id"] for x in plan.values()}) != len(ROLES)
                or any(not _hex(k, r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}") or not _hex(v)
                       for k, v in network_ids.items())
                or any(not _hex(value) for value in handler_hashes.values())):
            raise ObservationError("b1_observation_plan_invalid")

    def __repr__(self):
        return "HostObservation(private_plan=True)"

    @staticmethod
    def _docker(args, *, input_text=None, timeout=30):
        return bridge._run(
            ["/usr/bin/docker", "--host", "unix:///var/run/docker.sock", *args],
            input_text=input_text, timeout=timeout, max_output=8 * 1024 * 1024,
        )

    def _collect(self):
        ids = self._docker(["container", "ls", "--all", "--quiet", "--no-trunc"]).split()
        if (not ids or len(ids) != len(set(ids)) or len(ids) > 256
                or any(not _hex(cid) for cid in ids)):
            raise ObservationError("b1_container_inventory_invalid")
        items = json.loads(self._docker(["inspect", *ids]))
        if not isinstance(items, list) or len(items) != len(ids):
            raise ObservationError("b1_container_inventory_invalid")
        selected, retained_seen = {}, set()
        for item in items:
            if item["Id"] in self._retained:
                if retained_peer_snapshot(item) != self._retained[item["Id"]]:
                    raise ObservationError("b1_retained_peer_changed")
                retained_seen.add(item["Id"])
                continue
            labels = item["Config"].get("Labels") or {}
            project = labels.get("com.docker.compose.project", "")
            if not _hex(project, r"markina-gallery(?:-[a-z0-9-]+)?"):
                continue
            role = labels.get("com.docker.compose.service", "")
            if role not in ROLES:
                if role.endswith("-worker"):
                    raise ObservationError("b1_unknown_writer")
                continue
            if role in selected:
                raise ObservationError("b1_duplicate_writer_or_db")
            plan = self._plan[role]
            if (item["Id"] != plan["container_id"] or item["Image"] != plan["image_id"]
                    or project != plan["project"]):
                raise ObservationError("b1_observation_identity_changed")
            state = item["State"]
            if (state.get("Paused") is not False or state.get("Restarting") is not False
                    or state.get("Status") not in {"running", "exited"}
                    or type(state.get("Running")) is not bool
                    or state["Running"] != (state["Status"] == "running")
                    or type(state.get("OOMKilled")) is not bool
                    or type(item.get("RestartCount")) is not int or item["RestartCount"] < 0):
                raise ObservationError("b1_container_state_unverified")
            selected[role] = item
        if set(selected) != ROLES or retained_seen != set(self._retained):
            raise ObservationError("b1_writer_or_db_missing")
        for name, ident in self._networks.items():
            observed = json.loads(self._docker(["network", "inspect", name]))
            if (not isinstance(observed, list) or len(observed) != 1
                    or observed[0].get("Name") != name or observed[0].get("Id") != ident):
                raise ObservationError("b1_network_identity_changed")
        for item in selected.values():
            endpoints = item["NetworkSettings"]["Networks"]
            if not set(endpoints).issubset(self._networks):
                raise ObservationError("b1_network_unapproved")
            for name, endpoint in endpoints.items():
                ident = endpoint.get("NetworkID")
                if (ident != self._networks[name]
                        and (item["State"]["Running"] or ident != "")):
                    raise ObservationError("b1_container_network_identity_changed")
        return selected

    @staticmethod
    def _healthy(item):
        return item["State"]["Running"] and item["State"].get("Health", {}).get("Status") == "healthy"

    def _preflight(self):
        items = self._collect()
        result = {}
        for role, item in items.items():
            full = bridge.adoption_runtime_binding({role: item})[role]["configuration"]
            if full != self._plan[role]["configuration"] or not self._healthy(item):
                raise ObservationError("b1_preflight_runtime_changed")
            result[role] = {"configuration": lifecycle_configuration(item),
                            "restart_count": item["RestartCount"]}
        self._baseline = result
        return self._observe()

    def preflight(self):
        try:
            return self._preflight()
        except Exception:  # noqa: BLE001 - Docker/configuration output is private
            self._baseline = None
            raise ObservationError("b1_observation_preflight_failed") from None

    def _stable_lifecycle(self, role, item):
        binding = lifecycle_configuration(item)
        if (binding != self._baseline[role]["configuration"]
                or item["RestartCount"] != self._baseline[role]["restart_count"]):
            raise ObservationError("b1_lifecycle_configuration_changed")
        return binding

    def _observe(self, *, signaled=frozenset()):
        if self._baseline is None:
            raise ObservationError("b1_preflight_required")
        items = self._collect()
        result = {}
        for role, item in items.items():
            binding = self._stable_lifecycle(role, item)
            state = item["State"]
            if role == "db":
                if not self._healthy(item):
                    raise ObservationError("b1_database_unhealthy")
                continue
            handler = False
            if state["Running"] and role in self._handlers and item["Image"] != LEGACY_IMAGE:
                try:
                    output = self._docker([
                        "exec", "-e", "PYTHONDONTWRITEBYTECODE=1", item["Id"],
                        "python", "-B", "-c", HANDLER_PROBE, HANDLER_FILES[role],
                    ])
                except bridge.BridgeError as error:
                    if role not in signaled or str(error) != "protected_command_failed":
                        raise
                    # SIGTERM may complete between inspect and the read-only probe.
                    item = self._collect()[role]
                    binding = self._stable_lifecycle(role, item)
                    state = item["State"]
                    if (state["Running"] or state["OOMKilled"] or type(state.get("ExitCode")) is not int
                            or state["ExitCode"] != 0):
                        raise
                else:
                    if json.loads(output) != {"sha256": self._handlers[role]}:
                        raise ObservationError("b1_handler_source_changed")
                handler = True
            elif not state["Running"]:
                handler = role in self._handlers and item["Image"] != LEGACY_IMAGE
            result[role] = {"container_id": item["Id"], "image_id": item["Image"],
                            "configuration": binding, "running": state["Running"],
                            "healthy": bool(self._healthy(item)), "graceful_handler": handler,
                            "restart_count": item["RestartCount"], "exit_code": state.get("ExitCode"),
                            "oom_killed": state["OOMKilled"]}
        return result

    def observe(self, *, signaled=frozenset()):
        try:
            if not isinstance(signaled, frozenset) or not signaled <= WRITERS:
                raise ObservationError("b1_observation_signal_scope_invalid")
            return self._observe(signaled=signaled)
        except Exception:  # noqa: BLE001 - do not return private raw inspect/error data
            raise ObservationError("b1_observation_failed") from None

    def database_counts(self):
        try:
            self._observe()
            output = self._docker([
                "exec", "-i", self._plan["db"]["container_id"], "sh", "-c", PSQL_SCRIPT,
            ], input_text=COUNTS_SQL, timeout=15)
            counts = json.loads(output)
            fields = {"visibility", "queued_or_processing", "open_transactions", "other_client_sessions"}
            if (not isinstance(counts, dict) or set(counts) != fields or counts["visibility"] is not True
                    or any(type(counts[key]) is not int or counts[key] < 0 for key in fields - {"visibility"})):
                raise ObservationError("b1_database_counts_unverified")
            self._observe()
            return {key: counts[key] for key in sorted(fields - {"visibility"})}
        except Exception:  # noqa: BLE001 - SQL errors may expose schema/configuration
            raise ObservationError("b1_database_observation_failed") from None
