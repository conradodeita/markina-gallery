"""Source-only facial cutover. Invoked exclusively by the protected pinned caller."""

from __future__ import annotations

import base64
import copy
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path

from scripts.facial_concurrency_0135_contract import (
    ORIGINALS,
    PRODUCT,
    digest,
    patched_sources,
    prove_image,
    require,
)

ROOT = Path("/opt/markina-gallery")
STATE = Path("/var/lib/markina-gallery/deploy-state/facial-concurrency-0135")
MARKER = "io.pickyourpic.facial-concurrency-0135"
WORKERS = tuple(role for role in ORIGINALS if role != "api")
STOP_ORDER = ("api", *WORKERS)
START_ORDER = (*WORKERS, "api")
PROBE = r'''
import base64,hashlib,json,stat
from pathlib import Path
from importlib.metadata import distributions
root=Path('/app/app')
paths=['app/facial/'+name+'.py' for name in ('face_worker','jobs','retention','rollout','search_worker')]
data={'modules':{str(p.relative_to(root.parent)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*.py')},
      'metadata':{str(p.relative_to(root.parent)):[stat.S_IMODE(p.stat().st_mode),p.stat().st_uid,p.stat().st_gid] for p in root.rglob('*.py')},
      'packages':sorted((d.metadata['Name'],d.version) for d in distributions()),
      'models':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for folder in ('/app/facial-assets','/opt/markina-face-models') for p in Path(folder).rglob('*') if p.is_file()},
      'sources':{p:base64.b64encode((root.parent/p).read_bytes()).decode() for p in paths}}
print(json.dumps(data))
'''
IMPORT_PROBE = ("import sys; sys.path.insert(0, '/app'); "
                "import app.facial.face_worker,app.facial.search_worker,app.facial.retention; "
                "print('imports_verified')")


def docker(*args, data=None, timeout=60):
    return subprocess.run(["/usr/bin/docker", *args], input=data, capture_output=True,
                          check=True, timeout=timeout).stdout


def inspect(identity, *, image=False):
    command = ("image", "inspect") if image else ("inspect",)
    rows = json.loads(docker(*command, identity))
    require(len(rows) == 1, "inspect_ambiguous")
    return rows[0]


def create_container(name, body):
    from scripts.owner_wallet_release_docker import create_container as create

    return create(name, body)


def local_build_base(role, base):
    require(role in ORIGINALS and base == ORIGINALS[role][1], "build_base_out_of_scope")
    tag = "pyp-facial-0135-base-" + role + ":" + base.removeprefix("sha256:")
    require(inspect(base, image=True)["Id"] == base, "build_base_changed")
    existing = docker("image", "ls", "--no-trunc", "--quiet", "--filter", "reference=" + tag).decode().split()
    require(not existing or set(existing) == {base}, "build_base_tag_occupied")
    docker("image", "tag", base, tag)
    require(inspect(tag, image=True)["Id"] == base, "build_base_tag_changed")
    return tag


def read_sources(image):
    return json.loads(docker(
        "run", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges", "--pids-limit", "64", "--memory", "512m",
        "--env", "PYTHONDONTWRITEBYTECODE=1", "--entrypoint", "python", image, "-I", "-B", "-c", PROBE,
        timeout=90,
    ))


def source_proof(before, after, patched):
    expected = dict(before["modules"])
    import hashlib

    expected.update({path: hashlib.sha256(body).hexdigest() for path, body in patched.items()})
    require(after["modules"] == expected and before["metadata"] == after["metadata"]
            and before["packages"] == after["packages"]
            and before["models"] == after["models"], "runtime_proof_changed")
    return digest({key: after[key] for key in ("modules", "metadata", "packages", "models")})


def configuration(item, *, legacy=False):
    config = copy.deepcopy(item["Config"])
    config.pop("Image", None)
    config.get("Labels", {}).pop(MARKER, None)
    config.get("Labels", {}).pop("io.pickyourpic.product-sha", None)
    host = item["HostConfig"].copy()
    if not legacy and host.get("OomKillDisable") is False:
        # Docker may materialize the unset default as false on container creation.
        host["OomKillDisable"] = None
    return digest({"config": config, "host": host, "mounts": item["Mounts"]})


def state_fingerprint(item):
    state = item["State"]
    return digest({key: state.get(key) for key in (
        "Status", "Running", "Paused", "Restarting", "OOMKilled", "ExitCode", "StartedAt", "FinishedAt",
    )} | {"health": state.get("Health", {}).get("Status"), "restarts": item["RestartCount"]})


def clone_body(original, candidate, fingerprint):
    role = original["Name"].removeprefix("/markina-gallery-").removesuffix("-1")
    require(role in ORIGINALS and original["Id"] == ORIGINALS[role][0]
            and original["Image"] == ORIGINALS[role][1], "clone_original_changed")
    require(all(not network.get(key) for network in original["NetworkSettings"]["Networks"].values()
                for key in ("IPAMConfig", "Links", "DriverOpts")), "custom_network_contract")
    body = copy.deepcopy(original["Config"])
    body["Image"] = candidate
    body.setdefault("Labels", {}).update({MARKER: fingerprint, "io.pickyourpic.product-sha": PRODUCT})
    body["HostConfig"] = copy.deepcopy(original["HostConfig"])
    body["NetworkingConfig"] = {"EndpointsConfig": {name: {
        "NetworkID": network["NetworkID"],
        "Aliases": [alias for alias in (network.get("Aliases") or [])
                    if alias not in {original["Id"], original["Id"][:12]}],
        **({"GwPriority": network["GwPriority"]} if network.get("GwPriority") else {}),
    } for name, network in original["NetworkSettings"]["Networks"].items()}}
    return body


def release_name(role, release, phase):
    require(role in ORIGINALS and re.fullmatch(r"[a-f0-9]{64}", release)
            and phase in {"retained", "staged", "abandoned"}, "release_name_invalid")
    return f"pyp-facial-0135-{phase}-{role}-{release[:12]}"


def verify_candidate(item, source, fingerprint, name):
    require(item["Name"] == "/" + name and item["Image"] == source["candidate"]
            and item["Config"].get("Labels", {}).get(MARKER) == fingerprint
            and item["State"]["Status"] == "created" and not item["State"]["Running"],
            "candidate_identity_changed")
    require(configuration(item) == source["configuration"], "candidate_configuration_changed")


def active_items():
    identities = docker("ps", "-aq", "--no-trunc").decode().split()
    return {row["Id"]: row for row in json.loads(docker("inspect", *identities))}


def peer_digest(items, excluded):
    # Existing peer contract includes immutable identity, runtime configuration,
    # starts/restarts and health, never queue progress or environment in receipts.
    from scripts.web_only_release_host import peers

    return digest(peers(items, set(excluded)))


class Host:
    def __init__(self, approval, sha):
        from scripts.owner_wallet_release_docker import WalletDockerHost

        self.approval, self.sha = approval, sha
        self.lock_host = WalletDockerHost(approval, STATE)

    def sql(self, query):
        statement = "BEGIN READ ONLY; SET LOCAL statement_timeout='5s'; " + query + "; ROLLBACK;"
        return docker("exec", "-i", "markina-gallery-db-1", "sh", "-c",
                      'exec psql -XqAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
                      data=statement.encode()).decode().strip()

    def schema(self):
        require(self.sql("SELECT version_num FROM alembic_version") == "20261207_0135", "schema_changed")

    def drained(self):
        counts = self.sql("SELECT (SELECT count(*) FROM facial_job WHERE status='processing') + "
                          "(SELECT count(*) FROM facial_search_request WHERE status IN "
                          "('queued','waiting_index','validating_reference','searching','ranking'))")
        require(counts == "0", "facial_work_in_progress")

    def check(self):
        self.lock_host._assert_locked()
        self.approval.check()

    def prepare(self):
        self.schema()
        before = active_items()
        result = {}
        for role, (cid, base) in ORIGINALS.items():
            self.check()
            require(before[cid]["Name"] == "/markina-gallery-" + role + "-1"
                    and before[cid]["Image"] == base, "baseline_changed")
            observation = read_sources(base)
            sources = {path: base64.b64decode(body) for path, body in observation["sources"].items()}
            patched = patched_sources(role, sources)
            base_tag = local_build_base(role, base)
            with tempfile.TemporaryDirectory(prefix="pyp-facial-overlay-") as private:
                directory = Path(private)
                for path, body in patched.items():
                    target = directory / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(body)
                    mode, owner, group = observation["metadata"][path]
                    require(owner == group == 0, "source_owner_contract")
                    target.chmod(mode)
                (directory / "Dockerfile").write_text("FROM " + base_tag + "\nCOPY app/facial/ /app/app/facial/\n")
                tag = "pyp-facial-0135-" + role + ":" + PRODUCT
                docker("build", "--platform", "linux/arm64", "--network", "none", "--pull=false",
                       "--tag", tag, str(directory), timeout=180)
            candidate = inspect(tag, image=True)
            prove_image(inspect(base, image=True), candidate, patched)
            proof = source_proof(observation, read_sources(candidate["Id"]), patched)
            require(docker("run", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL",
                           "--security-opt", "no-new-privileges", "--pids-limit", "64", "--memory", "512m",
                           "--env", "PYTHONDONTWRITEBYTECODE=1", "--entrypoint", "python", candidate["Id"],
                           "-I", "-B", "-c", IMPORT_PROBE, timeout=90).strip() == b"imports_verified",
                    "candidate_import_failed")
            result[role] = {"image": candidate["Id"], "proof": proof, "base": base}
        require(peer_digest(active_items(), ()) == peer_digest(before, ()), "prepare_peers_changed")
        self.schema()
        return result

    def collect(self, manifest, staged=()):
        self.schema()
        self.drained()
        items = active_items()
        roles = {}
        for role, (cid, base) in ORIGINALS.items():
            current = items[cid]
            require(current["Name"] == "/markina-gallery-" + role + "-1" and current["Image"] == base
                    and current["State"]["Running"] and current["State"].get("Health", {}).get("Status") == "healthy",
                    "inventory_baseline_unhealthy")
            candidate = inspect(manifest[role]["image"], image=True)
            require(manifest[role]["base"] == base, "manifest_baseline_changed")
            roles[role] = {"original": cid, "base": base, "candidate": candidate["Id"],
                           "configuration": configuration(current), "started": current["State"]["StartedAt"],
                           "restart_policy": current["HostConfig"]["RestartPolicy"],
                           "restarts": current["RestartCount"]}
        excluded = [cid for cid, _ in ORIGINALS.values()] + list(staged)
        return {"product": PRODUCT, "support": self.sha, "schema": "20261207_0135", "roles": roles,
                "manifest_digest": digest(manifest), "peers_digest": peer_digest(items, excluded),
                "peers_count": len(items) - len(excluded)}

    def stop(self, cid, journal, role):
        self.check()
        item = inspect(cid)
        require(role in ORIGINALS and (
            cid == ORIGINALS[role][0] or (
                item["Config"].get("Labels", {}).get(MARKER) == journal.fingerprint
                and item["Name"] == "/markina-gallery-" + role + "-1"
            )), "stop_scope_invalid")
        restart = item["HostConfig"]["RestartPolicy"]
        # The reviewed targets have zero retry count; keep the exact policy.
        require(restart.get("MaximumRetryCount", 0) == 0, "restart_contract_changed")
        journal.record(role + "_stop_intent", cid)
        docker("update", "--restart=no", cid)
        try:
            if item["State"]["Running"]:
                docker("kill", "--signal=SIGTERM", cid)
                deadline = time.monotonic() + 120
                while inspect(cid)["State"]["Running"]:
                    require(time.monotonic() < deadline, "cooperative_stop_timeout")
                    time.sleep(1)
                # Uvicorn can re-raise SIGTERM after graceful shutdown (143).
                # Facial consumers have an explicit cooperative handler and exit 0.
                require(inspect(cid)["State"]["ExitCode"] in ({0, 143} if role == "api" else {0}),
                        "cooperative_exit_invalid")
        finally:
            docker("update", "--restart=" + restart["Name"], cid)
        journal.record(role + "_stopped", cid)

    def healthy(self, identity):
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            self.check()
            item = inspect(identity)
            require(item["State"]["Running"] and item["RestartCount"] == 0, "candidate_restarted")
            if item["State"].get("Health", {}).get("Status") == "healthy":
                return
            time.sleep(1)
        require(False, "candidate_health_timeout")

    def finish(self, *, reload_proxy=True):
        from scripts.login_photo_release_execute import verify_http
        from scripts.owner_wallet_release_docker import reload_existing_proxy

        if reload_proxy:
            proxy = inspect("markina-gallery-nginx-1")
            reload_existing_proxy(proxy["Id"])
        verify_http()
        self.schema()

    def publish(self, manifest, fingerprint, journal):
        plan = self.collect(manifest)
        require(digest(plan) == fingerprint, "publication_inventory_changed")
        items = active_items()
        # Reserve all names before producing any service effect.
        names = {row["Name"].lstrip("/") for row in items.values()}
        require(not any(release_name(role, fingerprint, phase) in names for role in ORIGINALS
                        for phase in ("retained", "staged", "abandoned")), "release_name_occupied")
        bodies = {role: clone_body(items[cid], manifest[role]["image"], fingerprint)
                  for role, (cid, _base) in ORIGINALS.items()}
        excluded = [cid for cid, _base in ORIGINALS.values()]
        require(peer_digest(items, excluded) == plan["peers_digest"] and all(
            configuration(items[cid]) == plan["roles"][role]["configuration"]
            for role, (cid, _base) in ORIGINALS.items()), "pre_stop_inventory_changed")
        journal.begin(plan)
        candidates = {}
        for role in START_ORDER:
            self.check()
            name = release_name(role, fingerprint, "staged")
            journal.record(role + "_create_intent", name)
            candidate = create_container(name, bodies[role])
            journal.record(role + "_candidate", candidate)
            verify_candidate(inspect(candidate), plan["roles"][role], fingerprint, name)
            candidates[role] = candidate
        require(digest(self.collect(manifest, candidates.values())) == fingerprint, "pre_stop_inventory_changed")
        for role in STOP_ORDER:
            self.stop(ORIGINALS[role][0], journal, role)
        self.drained()
        excluded.extend(candidates.values())
        require(peer_digest(active_items(), excluded) == plan["peers_digest"], "peers_changed_before_activation")
        for role in START_ORDER:
            self.check()
            cid = ORIGINALS[role][0]
            candidate = candidates[role]
            name = "markina-gallery-" + role + "-1"
            verify_candidate(inspect(candidate), plan["roles"][role], fingerprint,
                             release_name(role, fingerprint, "staged"))
            docker("rename", cid, release_name(role, fingerprint, "retained"))
            journal.record(role + "_retained", cid)
            journal.record(role + "_activate_intent", candidate)
            docker("rename", candidate, name)
            verify_candidate(inspect(candidate), plan["roles"][role], fingerprint, name)
            docker("start", candidate)
            self.healthy(candidate)
            require(peer_digest(active_items(), excluded) == plan["peers_digest"],
                    "peers_changed_during_cutover")
        self.finish()
        require(peer_digest(active_items(), excluded) == plan["peers_digest"],
                "final_peers_changed")
        receipt = {"status": "published_verified", "product": PRODUCT, "release": fingerprint,
                   "schema": plan["schema"], "candidates": candidates, "peers_count": plan["peers_count"]}
        journal.record("published_verified", receipt)
        return receipt

    def recovery_inventory(self, journal):
        self.schema()
        rows = journal.read()
        plan = rows[0]["detail"]
        require(plan["product"] == PRODUCT and set(plan["roles"]) == set(ORIGINALS)
                and digest(plan) == journal.fingerprint, "recovery_plan_invalid")
        items = active_items()
        observations = {}
        excluded = [cid for cid, _ in ORIGINALS.values()]
        for role, (cid, base) in ORIGINALS.items():
            original = items[cid]
            source = plan["roles"][role]
            name = "markina-gallery-" + role + "-1"
            staged = release_name(role, journal.fingerprint, "staged")
            abandoned = release_name(role, journal.fingerprint, "abandoned")
            require(source["original"] == cid and source["base"] == base
                    and original["Image"] == base
                    and original["Name"] in {"/" + name, "/" + release_name(role, journal.fingerprint, "retained")},
                    "recovery_original_drift")
            normalized = copy.deepcopy(original)
            actual_policy = original["HostConfig"]["RestartPolicy"]
            require(actual_policy in (source["restart_policy"], {"Name": "no", "MaximumRetryCount": 0}),
                    "recovery_restart_drift")
            normalized["HostConfig"]["RestartPolicy"] = source["restart_policy"]
            expected_config = configuration(normalized)
            require(source["configuration"] in {expected_config, configuration(normalized, legacy=True)},
                    "recovery_configuration_drift")
            found = [row for row in items.values() if row["Id"] != cid and
                     row["Config"].get("Labels", {}).get(MARKER) == journal.fingerprint and
                     row["Name"] in {"/" + name, "/" + staged, "/" + abandoned}]
            require(len(found) <= 1, "recovery_candidate_ambiguous")
            recorded = [row["detail"] for row in rows if row["event"] == role + "_candidate"]
            require(len(recorded) <= 1, "recovery_journal_ambiguous")
            candidate = found[0] if found else None
            require(not recorded or (candidate and candidate["Id"] == recorded[0]), "recovery_candidate_missing")
            if candidate:
                creation_intent = any(row["event"] == role + "_create_intent"
                                      and row["detail"] in {name, staged} for row in rows)
                never_started = candidate["State"]["Status"] == "created" and not candidate["State"]["Running"]
                require(creation_intent and candidate["Image"] == source["candidate"]
                        and (configuration(candidate) == expected_config or never_started)
                        and (candidate["Name"] == "/" + name or not candidate["State"]["Running"]),
                        "recovery_candidate_drift")
                excluded.append(candidate["Id"])
            ready = (original["Name"] == "/" + name and original["State"]["Running"]
                     and original["State"].get("Health", {}).get("Status") == "healthy"
                     and actual_policy == source["restart_policy"])
            observations[role] = {"original": cid, "original_name": original["Name"],
                                  "original_running": original["State"]["Running"],
                                  "original_ready": ready,
                                  "restored": ready and (not candidate or candidate["Name"] == "/" + abandoned),
                                  "original_state": state_fingerprint(original),
                                  "restart_policy": actual_policy,
                                  "candidate": candidate["Id"] if candidate else None,
                                  "candidate_name": candidate["Name"] if candidate else None,
                                  "candidate_configuration": configuration(candidate) if candidate else None,
                                  "candidate_state": state_fingerprint(candidate) if candidate else None,
                                  "candidate_running": candidate["State"]["Running"] if candidate else None}
        already_restored = all(row["restored"] for row in observations.values())
        current_peers = peer_digest(items, excluded)
        originals_healthy = all(row["original_ready"] and not row["candidate_running"]
                                for row in observations.values())
        require(originals_healthy or current_peers == plan["peers_digest"], "recovery_peers_changed")
        return {"release": journal.fingerprint, "schema": plan["schema"], "roles": observations,
                "peers_digest": current_peers, "already_restored": already_restored}

    def recover(self, journal, fingerprint):
        proof = self.recovery_inventory(journal)
        require(digest(proof) == fingerprint, "recovery_inventory_changed")
        self.check()
        plan = journal.read()[0]["detail"]
        for role in STOP_ORDER:
            row = proof["roles"][role]
            if row["candidate"] and row["candidate_running"]:
                self.stop(row["candidate"], journal, role)
            abandoned = release_name(role, journal.fingerprint, "abandoned")
            if row["candidate"] and row["candidate_name"] != "/" + abandoned:
                self.check()
                docker("rename", row["candidate"], abandoned)
                journal.record(role + "_candidate_abandoned", row["candidate"])
        after_retention = self.recovery_inventory(journal)
        require(after_retention["peers_digest"] == proof["peers_digest"], "recovery_peers_changed")
        if after_retention["already_restored"]:
            self.finish(reload_proxy=False)
            require(self.recovery_inventory(journal) == after_retention, "restored_inventory_changed")
            receipt = {"status": "restoration_verified", "release": journal.fingerprint, "schema": proof["schema"]}
            journal.record("restoration_verified", receipt)
            return receipt
        require(self.sql("SELECT count(*) FROM facial_job WHERE status='processing'") == "0",
                "recovery_processing_remains")
        for role in START_ORDER:
            self.check()
            cid = ORIGINALS[role][0]
            original = inspect(cid)
            if original["Name"] != "/markina-gallery-" + role + "-1":
                docker("rename", cid, "markina-gallery-" + role + "-1")
            docker("update", "--restart=" + plan["roles"][role]["restart_policy"]["Name"], cid)
            if not original["State"]["Running"]:
                docker("start", cid)
            deadline = time.monotonic() + 90
            while inspect(cid)["State"].get("Health", {}).get("Status") != "healthy":
                require(time.monotonic() < deadline and inspect(cid)["State"]["Running"], "recovery_unhealthy")
                time.sleep(1)
        self.finish()
        final = self.recovery_inventory(journal)
        require(final["already_restored"] and final["peers_digest"] == proof["peers_digest"],
                "recovery_final_state_changed")
        receipt = {"status": "recovered_verified", "release": journal.fingerprint, "schema": plan["schema"]}
        journal.record("recovered_verified", receipt)
        return receipt
