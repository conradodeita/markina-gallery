"""Docker effects for the two-service wallet release, under the caller's lock."""

from __future__ import annotations

import json
import os
import re
import stat
import time
from contextlib import contextmanager
from copy import deepcopy
from urllib.parse import quote

from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_host_observation import lifecycle_configuration
from scripts.nginx_compose_provenance import UnixDocker
from scripts.owner_wallet_release_journal import ReleaseJournal, recovery_actions
from scripts.owner_wallet_release_preflight import (
    HEX64,
    SCHEMA,
    TARGET_ROLES,
    _require,
    seal_staged_release,
    verify_originals_restored,
)
from scripts.owner_wallet_release_stage import (
    LOCK,
    MANAGED_LABELS,
    docker,
    endpoint_health,
    image,
    prepare_service_model,
)

NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]+")
RELEASE_LABEL = "io.pickyourpic.owner-wallet.release"


def create_container(name, body):
    version = docker("version", "--format", "{{.Server.APIVersion}}").decode().strip()
    _require(re.fullmatch(r"1.[0-9]+", version), "wallet_docker_version_invalid")
    connection = UnixDocker("localhost", timeout=45)
    try:
        connection.request("POST", f"/v{version}/containers/create?name={quote(name, safe='')}",
                           body=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        raw = response.read(65537)
        _require(response.status == 201 and len(raw) <= 65536, "wallet_docker_create_unconfirmed")
        result = json.loads(raw)
        _require(not result.get("Warnings") and HEX64.fullmatch(result["Id"]), "wallet_docker_create_unconfirmed")
        return result["Id"]
    finally:
        connection.close()


class WalletDockerEffects:
    """No phase can run until the protected host verifies it holds its lock."""

    def __init__(self, assert_locked, journal, *, run=docker, create=create_container, release_label=RELEASE_LABEL):
        self._assert_locked = assert_locked
        self._journal = journal
        self._run = run
        self._create = create
        self._release_label = release_label

    def inspect(self, container_id):
        _require(HEX64.fullmatch(container_id), "wallet_docker_id_invalid")
        items = json.loads(self._run("inspect", container_id))
        _require(len(items) == 1 and items[0]["Id"] == container_id, "wallet_docker_identity_changed")
        return items[0]

    def _no_container(self, name):
        _require(NAME.fullmatch(name), "wallet_docker_name_invalid")
        found = self._run("ps", "-aq", "--no-trunc", "--filter", f"name=^/{re.escape(name)}$")
        _require(not found.strip(), "wallet_docker_name_occupied")

    def _intent(self, role, action, identity, callback):
        self._assert_locked()
        self._journal.record(f"{role}_{action}_attempted", identity)
        return callback()

    def _original(self, source, name, running):
        entry = source["original"]
        item = self.inspect(entry["container_id"])
        state = item["State"]
        _require(item["Image"] == entry["image_id"] and item["Name"] == f"/{name}"
                 and lifecycle_configuration(item) == source["original_lifecycle"]
                 and state["Running"] is running and not state.get("Paused") and not state.get("Restarting"),
                 "wallet_docker_original_changed")
        return item

    def replace(self, role, source, prepared):
        """Consume a model already proven under the same lock."""
        self._assert_locked()
        _require(role in TARGET_ROLES, "wallet_docker_role_invalid")
        name, retained = prepared["name"], prepared["retained"]
        body, document = prepared["body"], prepared["document"]
        _require(NAME.fullmatch(name) and NAME.fullmatch(retained) and name != retained
                 and body["Image"] == source["candidate_image"]
                 and body["Labels"]["com.docker.compose.service"] == role
                 and body["Labels"][self._release_label] == self._journal.fingerprint
                 and set(document["services"]) == {role}, "wallet_docker_model_invalid")
        original = self._original(source, name, True)
        _require(bridge.adoption_runtime_binding({role: original})[role] == source["original"],
                 "wallet_docker_original_binding_changed")
        self._no_container(retained)
        cid = original["Id"]
        self._journal.record(f"{role}_identities", {"original": cid, "name": name, "retained": retained,
                                                     "image": source["candidate_image"]})
        self._intent(role, "stop", cid, lambda: self._run("stop", "--timeout", "60", cid, timeout=75))
        self._original(source, name, False)
        self._intent(role, "retain", cid, lambda: self._run("rename", cid, retained))
        self._original(source, retained, False)
        self._no_container(name)
        candidate = self._intent(role, "create", name, lambda: self._create(name, body))
        self._journal.record(f"{role}_candidate_identified", candidate)
        self._candidate(role, candidate, prepared, running=False)
        self._intent(role, "start", candidate, lambda: self._run("start", candidate))
        return candidate

    def _candidate(self, role, candidate, prepared, *, running):
        item = self.inspect(candidate)
        labels = item["Config"]["Labels"]
        _require(item["Image"] == prepared["body"]["Image"] and item["Name"] == "/" + prepared["name"]
                 and labels.get(self._release_label) == self._journal.fingerprint and item["State"]["Running"] is running
                 and not item["State"].get("Paused") and not item["State"].get("Restarting")
                 and item["RestartCount"] == 0, "wallet_docker_candidate_identity_changed")
        # The per-attempt marker is checked above. The staged model is unchanged.
        projected = deepcopy(item)
        document = prepared["document"]
        previous_marker = document["services"][role].get("labels", {}).get(self._release_label)
        if previous_marker is None:
            projected["Config"]["Labels"].pop(self._release_label)
        else:
            projected["Config"]["Labels"][self._release_label] = previous_marker
        bridge._prove_service_model_fields(role, document["services"][role], document, projected, prepared["image"])
        return item

    def healthy(self, role, candidate, prepared, *, timeout=90):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self._assert_locked()
            item = self._candidate(role, candidate, prepared, running=True)
            if item["State"].get("Health", {}).get("Status") == "healthy":
                return True
            time.sleep(1)
        return False

    def restore(self, role, source, original_name, retained_name, candidate):
        """Apply an already authorized recovery to the journaled service IDs."""
        self._assert_locked()
        original = source["original"]["container_id"]
        old = self.inspect(original)
        self._original(source, old["Name"].lstrip("/"), old["State"]["Running"])
        observed = {original: {"name": old["Name"].lstrip("/"), "running": old["State"]["Running"]}}
        if candidate is not None:
            new = self.inspect(candidate)
            labels = new["Config"]["Labels"]
            _require(new["Image"] == source["candidate_image"] and labels.get(self._release_label) == self._journal.fingerprint
                     and labels.get("com.docker.compose.service") == role, "wallet_docker_recovery_candidate_unknown")
            observed[candidate] = {"name": new["Name"].lstrip("/"), "running": new["State"]["Running"]}
        abandoned = f"pyp-wallet-abandoned-{role}-{self._journal.fingerprint[:12]}"
        actions = recovery_actions(role, original, candidate, observed, original_name, retained_name, abandoned)
        if any(operation == "retain_candidate" for operation, _ in actions):
            self._no_container(abandoned)
        elif candidate is None and old["Name"] != "/" + original_name:
            self._no_container(original_name)
        for operation, identity in actions:
            if operation == "stop_candidate":
                cmd = ("stop", "--timeout", "60", identity)
            elif operation == "retain_candidate":
                cmd = ("rename", identity, abandoned)
            elif operation == "restore_original_name":
                self._no_container(original_name)
                cmd = ("rename", identity, original_name)
            else:
                cmd = ("start", identity)
            self._intent(role, operation, identity, lambda cmd=cmd: self._run(*cmd, timeout=75))
        self._original(source, original_name, True)


def prepare_replacement(role, source, original, stage, fingerprint, *, run=docker):
    """Rebuild and verify the staged model before generating any Docker request."""
    _require(role in TARGET_ROLES and HEX64.fullmatch(fingerprint), "wallet_docker_role_invalid")
    candidate = image(stage["tags"][role])
    _require(candidate["Id"] == source["candidate_image"] == stage["images"][role]
             and all(candidate["Config"]["Labels"][key] == value
                     for key, value in zip(MANAGED_LABELS, (stage["target_sha"], role), strict=True)),
             "wallet_docker_staged_image_changed")
    escaped, document, prospective = prepare_service_model(
        bridge, role, original, image(original["Image"]), candidate, stage["target_sha"],
    )
    _require(bridge.digest(escaped) == stage["model_digests"][role], "wallet_docker_staged_model_changed")
    config = prospective["Config"]
    model = document["services"][role]
    body = deepcopy(config)
    body.update(Image=candidate["Id"], Hostname=model.get("hostname", ""),
                HostConfig=deepcopy(original["HostConfig"]))
    body["Labels"][RELEASE_LABEL] = fingerprint
    endpoints = {}
    for alias, options in model["networks"].items():
        name = document["networks"][alias]["name"]
        network_id = original["NetworkSettings"]["Networks"][name]["NetworkID"]
        network, = json.loads(run("network", "inspect", name))
        _require(network["Name"] == name and network["Id"] == network_id, "wallet_docker_network_changed")
        endpoints[name] = {"NetworkID": network_id, "Aliases": options.get("aliases", [])}
        if options.get("gw_priority"):
            endpoints[name]["GwPriority"] = options["gw_priority"]
    body["NetworkingConfig"] = {"EndpointsConfig": endpoints}
    return {"name": original["Name"].lstrip("/"), "retained": f"pyp-wallet-retained-{role}-{fingerprint[:12]}",
            "body": body, "document": document, "image": candidate}


def reload_existing_proxy(proxy_id, run=docker):
    """Refresh cached API DNS without restarting or replacing the proxy."""
    _require(HEX64.fullmatch(proxy_id), "wallet_docker_id_invalid")
    run("exec", proxy_id, "nginx", "-t")
    run("exec", proxy_id, "nginx", "-s", "reload")


WALLET_SQL = b"""BEGIN READ ONLY;
SET LOCAL statement_timeout='5s';
SET LOCAL search_path=public,pg_catalog;
SELECT json_build_object(
  'schema', (SELECT json_agg(version_num ORDER BY version_num) FROM alembic_version),
  'wallets', (SELECT json_agg(wallet.mode) FROM platform_owner owner
    JOIN tenant_admin admin ON admin.admin_user_id=owner.admin_user_id AND admin.active
    JOIN tenant_credit_wallet wallet ON wallet.tenant_id=admin.tenant_id WHERE owner.singleton=1)
);
ROLLBACK;
"""


class WalletDockerHost:
    """Bind the preflight sequence to the Oracle Docker daemon and durable journal."""

    def __init__(self, authorizer, state_directory):
        self.authorized = authorizer
        self._directory = state_directory
        self._lock_file = None
        self._prepared = {}
        self._candidates = {}

    @contextmanager
    def lock(self):
        import fcntl

        _require(self._lock_file is None and os.geteuid() == 0, "wallet_release_lock_unavailable")
        _require(not any(path.is_symlink() for path in (LOCK, *LOCK.parents)), "wallet_release_lock_invalid")
        descriptor = os.open(LOCK, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            info = os.fstat(descriptor)
            _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and stat.S_IMODE(info.st_mode) == 0o600,
                     "wallet_release_lock_invalid")
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._lock_file = descriptor
            self._assert_locked()
            yield
        finally:
            self._lock_file = None
            os.close(descriptor)

    def _assert_locked(self):
        _require(self._lock_file is not None, "wallet_release_lock_unavailable")
        actual, named = os.fstat(self._lock_file), LOCK.lstat()
        _require(stat.S_ISREG(named.st_mode) and named.st_nlink == 1 and stat.S_IMODE(named.st_mode) == 0o600
                 and (actual.st_dev, actual.st_ino) == (named.st_dev, named.st_ino), "wallet_release_lock_changed")

    def begin(self, fingerprint, selection):
        self._assert_locked()
        self._journal = ReleaseJournal(self._directory, fingerprint)
        self._journal.begin(selection)
        self._effects = WalletDockerEffects(self._assert_locked, self._journal)

    def record(self, event, detail=None):
        self._assert_locked()
        self._journal.record(event, detail)

    def _items(self, ids):
        self._assert_locked()
        raw = json.loads(docker("inspect", *ids.values()))
        by_id = {item["Id"]: item for item in raw}
        _require(len(by_id) == len(ids) and set(by_id) == set(ids.values()), "wallet_docker_inventory_changed")
        return {role: by_id[identity] for role, identity in ids.items()}

    def _wallet(self, db_id):
        result = json.loads(docker(
            "exec", "-i", db_id, "sh", "-c",
            'exec psql -X -q -A -t -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"', data=WALLET_SQL,
        ))
        _require(result["schema"] == [SCHEMA] and result["wallets"] == ["unmetered"],
                 "wallet_release_schema_or_wallet_changed")

    @staticmethod
    def _healthy(items):
        return {role for role, item in items.items() if item["State"]["Running"]
                and item["State"].get("Health", {}).get("Status") == "healthy"}

    def revalidate(self, preflight, receipt):
        self._assert_locked()
        self._plan = plan = preflight["plan"]
        stage = receipt["staging"]
        approved = seal_staged_release(preflight, receipt)["fingerprint"]
        originals = {role: entry["original"] for role, entry in plan["replace"].items()}
        expected = plan["preserve"] | originals
        items = self._items({role: binding["container_id"] for role, binding in expected.items()})
        _require(bridge.adoption_runtime_binding(items) == expected and self._healthy(items) == set(expected),
                 "wallet_release_locked_runtime_changed")
        self._starts = {role: items[role]["State"]["StartedAt"] for role in plan["preserve"]}
        self._wallet(items["db"]["Id"])
        _require(endpoint_health() == {"local": 200, "public": 200}, "wallet_release_http_unhealthy")
        for role in TARGET_ROLES:
            _require(items[role]["Config"]["Labels"][MANAGED_LABELS[0]] == plan["active_sha"]
                     and lifecycle_configuration(items[role]) == plan["replace"][role]["original_lifecycle"],
                     "wallet_release_locked_original_changed")
            self._prepared[role] = prepare_replacement(role, plan["replace"][role], items[role], stage, approved)
        self._stage = stage
        return approved

    def assert_preserved(self, preserve, schema):
        items = self._items({role: entry["container_id"] for role, entry in preserve.items()})
        _require(schema == SCHEMA and bridge.adoption_runtime_binding(items) == preserve
                 and self._healthy(items) == set(preserve)
                 and self._starts == {role: item["State"]["StartedAt"] for role, item in items.items()},
                 "wallet_release_preserved_runtime_changed")
        self._wallet(items["db"]["Id"])

    def replace(self, role, source, model_digest):
        _require(role in TARGET_ROLES and source == self._plan["replace"][role]
                 and model_digest == self._stage["model_digests"][role], "wallet_release_replacement_scope_changed")
        result = self._effects.replace(role, source, self._prepared[role])
        self._candidates[role] = result
        return result

    def healthy(self, role, candidate):
        _require(self._candidates.get(role) == candidate, "wallet_release_candidate_unrecorded")
        return self._effects.healthy(role, candidate, self._prepared[role])

    def publish_routes(self, proxy_id):
        self._assert_locked()
        _require(proxy_id == self._plan["preserve"]["proxy"]["container_id"], "wallet_release_proxy_changed")
        self.record("proxy_reload_attempted", proxy_id)
        reload_existing_proxy(proxy_id)
        self.record("proxy_reloaded", proxy_id)

    def observe(self):
        self.assert_preserved(self._plan["preserve"], SCHEMA)
        active = self._items({role: entry["container_id"] for role, entry in self._plan["preserve"].items()}
                             | self._candidates)
        originals = self._items({role: entry["original"]["container_id"]
                                 for role, entry in self._plan["replace"].items()})
        for role in TARGET_ROLES:
            _require(active[role]["Config"]["Labels"][MANAGED_LABELS[0]] == self._plan["target_sha"]
                     and originals[role]["Name"] == "/" + self._prepared[role]["retained"],
                     "wallet_release_result_identity_changed")
        return {
            "active_sha": self._plan["target_sha"], "wallet_mode": "unmetered", "schema": SCHEMA,
            "http": endpoint_health(), "bindings": bridge.adoption_runtime_binding(active),
            "healthy_roles": self._healthy(active),
            "retained_originals": {
                role: {"container_id": item["Id"], "image_id": item["Image"],
                       "lifecycle": lifecycle_configuration(item), "running": item["State"]["Running"]}
                for role, item in originals.items()
            },
        }

    def collect_recovery(self, preflight, receipt):
        """Read and fingerprint the interrupted state while holding the release lock."""
        self._assert_locked()
        self._plan = plan = preflight["plan"]
        self._stage = receipt["staging"]
        release = seal_staged_release(preflight, receipt)
        self._journal = ReleaseJournal(self._directory, release["fingerprint"])
        rows = self._journal.read()
        _require(rows[0]["detail"] == release["selection"], "wallet_recovery_release_changed")
        self._effects = WalletDockerEffects(self._assert_locked, self._journal)
        peers = self._items({role: info["container_id"] for role, info in plan["preserve"].items()})
        self._starts = {role: item["State"]["StartedAt"] for role, item in peers.items()}
        self.assert_preserved(plan["preserve"], SCHEMA)
        targets = {}
        for role in TARGET_ROLES:
            source = plan["replace"][role]
            identity = source["original"]["container_id"]
            original = self._effects.inspect(identity)
            names = [row["detail"] for row in rows if row["event"] == f"{role}_identities"]
            candidates = [row["detail"] for row in rows if row["event"] == f"{role}_candidate_identified"]
            created = any(row["event"] == f"{role}_create_attempted" for row in rows)
            _require(len(names) <= 1 and len(candidates) <= 1 and created == bool(candidates),
                     "wallet_recovery_unconfirmed_creation")
            if names:
                saved = names[0]
                _require(saved["original"] == identity and saved["image"] == source["candidate_image"],
                         "wallet_recovery_original_changed")
                name, retained = saved["name"], saved["retained"]
                candidate = candidates[0] if candidates else None
            else:
                _require(not candidates and bridge.adoption_runtime_binding({role: original})[role] == source["original"],
                         "wallet_recovery_untouched_original_changed")
                name, retained, candidate = original["Name"].lstrip("/"), f"unused-{role}", None
            original_name = original["Name"].lstrip("/")
            self._effects._original(source, original_name, original["State"]["Running"])
            known = {identity: {"name": original_name, "running": original["State"]["Running"]}}
            if candidate is not None:
                item = self._effects.inspect(candidate)
                _require(item["Image"] == source["candidate_image"]
                         and item["Config"]["Labels"].get(RELEASE_LABEL) == release["fingerprint"]
                         and item["Config"]["Labels"].get("com.docker.compose.service") == role,
                         "wallet_docker_recovery_candidate_unknown")
                known[candidate] = {"name": item["Name"].lstrip("/"), "running": item["State"]["Running"]}
            if not any(entry["name"] == name for entry in known.values()):
                self._effects._no_container(name)
            abandoned = f"pyp-wallet-abandoned-{role}-{release['fingerprint'][:12]}"
            recovery_actions(role, identity, candidate, known, name, retained, abandoned)
            targets[role] = {"name": name, "retained": retained, "candidate": candidate, "observed": known}
        selection = {"release_fingerprint": release["fingerprint"], "journal_digest": bridge.digest(rows),
                     "target_sha": plan["target_sha"], "targets": targets, "peers_started_at": self._starts}
        return {"selection": selection, "fingerprint": bridge.digest(selection)}

    def recover(self, preflight, receipt, approval):
        """Recover only the latest observed journal state with a distinct approval."""
        with self.lock():
            recovery = self.collect_recovery(preflight, receipt)
            _require(recovery["fingerprint"] == approval
                     and self.authorized("recover-owner-wallet", self._plan["target_sha"], approval) is True,
                     "wallet_recovery_not_authorized")
            self.record("recovery_started", {"fingerprint": approval})
            for role in reversed(TARGET_ROLES):
                self.assert_preserved(self._plan["preserve"], SCHEMA)
                target = recovery["selection"]["targets"][role]
                self._effects.restore(role, self._plan["replace"][role], target["name"],
                                      target["retained"], target["candidate"])
            active_ids = {role: entry["container_id"] for role, entry in self._plan["preserve"].items()} | {
                role: entry["original"]["container_id"] for role, entry in self._plan["replace"].items()
            }
            deadline = time.monotonic() + 90
            while True:
                active = self._items(active_ids)
                if self._healthy(active) == set(active):
                    break
                _require(time.monotonic() < deadline, "wallet_recovery_originals_unhealthy")
                time.sleep(1)
            self.assert_preserved(self._plan["preserve"], SCHEMA)
            self.publish_routes(active["proxy"]["Id"])
            observed = {
                "schema": SCHEMA, "active_sha": self._plan["active_sha"], "wallet_mode": "unmetered",
                "http": endpoint_health(), "healthy_roles": self._healthy(active),
                "bindings": bridge.adoption_runtime_binding(active),
                "lifecycle": {role: lifecycle_configuration(active[role]) for role in TARGET_ROLES},
            }
            result = verify_originals_restored(preflight, preflight["fingerprint"], observed)
            self.record("originals_restored", result)
            return result | {"recovery_fingerprint": approval}
