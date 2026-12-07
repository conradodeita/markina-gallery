"""Web-only host adapter. No database, Compose up, proxy reload or deletion."""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_host_observation import lifecycle_configuration
from scripts.owner_wallet_release_docker import (
    RELEASE_LABEL,
    WalletDockerEffects,
    WalletDockerHost,
    prepare_replacement,
)
from scripts.owner_wallet_release_journal import ReleaseJournal, recovery_actions
from scripts.owner_wallet_release_stage import docker, git, image, prepare_service_model
from scripts.web_only_release_approval import WebApproval
from scripts.web_only_release_contract import (
    HEX,
    PROFILE,
    SHA,
    digest,
    require,
    validate_archive,
    validate_image,
    validate_manifest,
    validate_paths,
)

STATE = Path("/var/lib/markina-gallery/web-only-0134")
WEB_NAME = "markina-gallery-web-1"
WEB_LABEL = "io.pickyourpic.web-only.release"


class WebEffects(WalletDockerEffects):
    def __init__(self, assert_locked, journal, **kwargs):
        super().__init__(assert_locked, journal, release_label=WEB_LABEL, **kwargs)

    def replace(self, role, source, prepared):
        require(role == "web", "role_invalid")
        return super().replace(role, source, prepared)

    def healthy(self, role, candidate, prepared, **kwargs):
        require(role == "web", "role_invalid")
        return super().healthy(role, candidate, prepared, **kwargs)

    def restore(self, role, source, original_name, retained_name, candidate):
        require(role == "web", "role_invalid")
        return super().restore(role, source, original_name, retained_name, candidate)


def source_scope(active, product, support):
    require(all(SHA.fullmatch(s) for s in (active, product, support)), "source_revision_invalid")
    git("merge-base", "--is-ancestor", active, product)
    git("merge-base", "--is-ancestor", product, support)
    # Operational support history is not part of the product artifact.
    paths = git("diff", "--name-only", active, product, "--", "frontend", "backend", "docker").decode().splitlines()
    validate_paths(paths)


def containers():
    ids = docker("ps", "-aq", "--no-trunc").decode().split()
    require(ids and len(ids) == len(set(ids)) and all(HEX.fullmatch(i) for i in ids), "inventory_ids_invalid")
    items = json.loads(docker("inspect", *sorted(ids)))
    require({i["Id"] for i in items} == set(ids) and len(items) == len(ids), "inventory_changed")
    return {i["Id"]: i for i in items}


def peers(items, exclude):
    selected = {key: item for key, item in items.items() if key not in exclude}
    bindings = bridge.adoption_runtime_binding(selected)
    for key, item in selected.items():
        state = item["State"]
        bindings[key].update(name=item["Name"], started=state["StartedAt"],
                             status=state["Status"], running=state["Running"],
                             paused=state.get("Paused"), restarting=state.get("Restarting"),
                             health=state.get("Health", {}).get("Status"), restarts=item["RestartCount"])
    return bindings


def http_health():
    # /api/health alone proves the API, not that the web is serving pages.
    for base in ("http://127.0.0.1:8080", "https://markina.pickyourpic.com.br"):
        for path in ("/", "/api/health"):
            with urlopen(base + path, timeout=12) as response:
                require(response.status == 200 and response.geturl().startswith(base + "/"), "http_unhealthy")


def ensure_state():
    require(not any(p.is_symlink() for p in (STATE, *STATE.parents)), "state_symlink")
    STATE.mkdir(mode=0o700, exist_ok=True)
    info = STATE.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o700,
            "state_permissions_invalid")


def assert_no_pending():
    if not STATE.exists():
        return
    info = STATE.lstat()
    require(not any(p.is_symlink() for p in (STATE, *STATE.parents)) and stat.S_ISDIR(info.st_mode)
            and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o700, "state_permissions_invalid")
    # A completed or recovered attempt is retained, never erased to permit replay.
    for path in STATE.glob("*.jsonl"):
        journal = ReleaseJournal(STATE, path.stem)
        require(journal.read()[-1]["event"] in {"published_verified", "recovered_verified"}, "attempt_pending")


class WebHost(WalletDockerHost):
    """Inherit only lock handling; wallet observation/effects are never invoked."""

    def __init__(self, authorization):
        super().__init__(authorization, STATE)

    def observe_web(self, manifest):
        items = containers()
        selected = [item for item in items.values() if item["Name"] == "/" + WEB_NAME]
        require(len(selected) == 1, "web_identity_invalid")
        original = selected[0]
        labels = original["Config"]["Labels"]
        require(re.fullmatch(r"markina-gallery(?:-app-[0-9a-f]{32})?",
                             labels.get("com.docker.compose.project", ""))
                and labels.get("com.docker.compose.service") == "web", "web_identity_invalid")
        require(original["State"]["Running"] is True
                and original["State"].get("Health", {}).get("Status") == "healthy"
                and original["RestartCount"] == 0, "web_unhealthy")
        old_image = image(original["Image"])
        active = old_image["Config"]["Labels"].get("org.opencontainers.image.revision", "")
        source_scope(active, manifest["product_sha"], self.authorized.selection["support_sha"])
        candidate = image(manifest["tag"])
        validate_image(candidate, manifest)
        require(candidate["Id"] != original["Image"], "already_published")
        escaped, _, _ = prepare_service_model(bridge, "web", original, old_image, candidate, manifest["product_sha"])
        http_health()
        source = {"original": bridge.adoption_runtime_binding({"web": original})["web"],
                  "original_lifecycle": lifecycle_configuration(original), "candidate_image": candidate["Id"]}
        plan = {"profile": PROFILE, "manifest": manifest, "support_sha": self.authorized.selection["support_sha"],
                "active_sha": active, "source": source, "peers": peers(items, {original["Id"]}),
                "original_started": original["State"]["StartedAt"],
                "model_digest": bridge.digest(escaped), "name": WEB_NAME}
        return plan, original

    def preserved(self, plan, candidate=None):
        self._assert_locked()
        excluded = {plan["source"]["original"]["container_id"]}
        if candidate:
            excluded.add(candidate)
        require(peers(containers(), excluded) == plan["peers"], "peers_changed")

    def stage(self, manifest, stream):
        self._assert_locked()
        self.authorized.check()
        require(self.authorized.selection["approval"] == digest(manifest), "stage_approval_changed")
        assert_no_pending()
        originals = [i for i in containers().values() if i["Name"] == "/" + WEB_NAME]
        require(len(originals) == 1, "web_identity_invalid")
        active = image(originals[0]["Image"])["Config"]["Labels"].get("org.opencontainers.image.revision", "")
        source_scope(active, manifest["product_sha"], self.authorized.selection["support_sha"])
        # Hash and inspect all metadata before allowing Docker to import anything.
        with tempfile.TemporaryDirectory(prefix="pyp-web-only-") as directory:
            os.chmod(directory, 0o700)
            docker_root = docker("info", "--format", "{{.DockerRootDir}}").decode().strip()
            require(Path(docker_root).is_absolute(), "docker_storage_invalid")
            reserve = 2 * 1024 * 1024 * 1024
            same_disk = os.stat(directory).st_dev == os.stat(docker_root).st_dev
            require(shutil.disk_usage(directory).free >= manifest["archive_size"] + reserve
                    and shutil.disk_usage(docker_root).free >= (
                        (5 if same_disk else 4) * manifest["archive_size"] + reserve), "stage_disk_space_low")
            archive = Path(directory) / "web-images.tar.gz"
            with archive.open("xb") as output:
                os.chmod(archive, 0o600)
                remaining = manifest["archive_size"]
                while remaining:
                    data = stream.read(min(1024 * 1024, remaining))
                    require(bool(data), "archive_truncated")
                    output.write(data)
                    remaining -= len(data)
                require(not stream.read(1), "archive_trailing_bytes")
            validate_archive(archive, manifest)
            before = peers(containers(), set())
            # Do not replace an existing tag pointing elsewhere.
            known = docker("image", "ls", "--no-trunc", "--quiet", manifest["tag"]).decode().split()
            require(not known or set(known) == {manifest["image_id"]}, "stage_tag_occupied")
            self.authorized.check()
            docker("load", "--input", str(archive), timeout=180)
            validate_image(image(manifest["tag"]), manifest)
            require(peers(containers(), set()) == before, "stage_peers_changed")
        return {"status": "staged_verified", "artifact_fingerprint": digest(manifest)}

    def publish(self, manifest, fingerprint):
        self._assert_locked()
        self.authorized.check()
        assert_no_pending()
        plan, original = self.observe_web(manifest)
        require(digest(plan) == fingerprint, "approved_inventory_changed")
        stage = {"tags": {"web": manifest["tag"]}, "images": {"web": manifest["image_id"]},
                 "target_sha": manifest["product_sha"], "model_digests": {"web": plan["model_digest"]}}
        prepared = prepare_replacement("web", plan["source"], original, stage, fingerprint)
        # Keep the existing wallet receipt label intact; add a separate attempt marker.
        prepared["body"]["Labels"].pop(RELEASE_LABEL)
        if RELEASE_LABEL in original["Config"]["Labels"]:
            prepared["body"]["Labels"][RELEASE_LABEL] = original["Config"]["Labels"][RELEASE_LABEL]
        prepared["body"]["Labels"][WEB_LABEL] = fingerprint
        prepared["retained"] = "pyp-web-retained-" + fingerprint[:12]
        plan["retained"] = prepared["retained"]
        ensure_state()
        journal = ReleaseJournal(STATE, fingerprint)
        journal.begin(plan)
        effects = WebEffects(self._assert_locked, journal)
        self.preserved(plan)
        self.authorized.check()
        candidate = effects.replace("web", plan["source"], prepared)
        require(effects.healthy("web", candidate, prepared), "candidate_unhealthy")
        # Resolver in the existing proxy needs a short interval after web changes IP.
        self.verify_result(plan, candidate)
        old = effects.inspect(original["Id"])
        require(old["Name"] == "/" + prepared["retained"] and old["State"]["Running"] is False,
                "original_not_retained")
        journal.record("published_verified", {"candidate": candidate, "product_sha": manifest["product_sha"]})
        return {"status": "published_verified", "fingerprint": fingerprint, "candidate": candidate,
                "original": original["Id"], "product_sha": manifest["product_sha"]}

    def verify_result(self, plan, candidate=None):
        deadline = time.monotonic() + 90
        while True:
            self.preserved(plan, candidate)
            try:
                http_health()
                return
            except Exception:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(2)

    def recovery_inventory(self, fingerprint):
        journal = ReleaseJournal(STATE, fingerprint)
        rows = journal.read()
        require(rows[-1]["event"] != "recovered_verified", "already_recovered")
        plan = rows[0]["detail"]
        candidate_ids = [row["detail"] for row in rows if row["event"] == "web_candidate_identified"]
        require(len(candidate_ids) <= 1 and all(HEX.fullmatch(c) for c in candidate_ids), "candidate_id_invalid")
        require(candidate_ids or not any(row["event"] == "web_create_attempted" for row in rows),
                "candidate_identity_uncertain")
        candidate = candidate_ids[0] if candidate_ids else None
        items = containers()
        old_id = plan["source"]["original"]["container_id"]
        old = items[old_id]
        require(old["Image"] == plan["source"]["original"]["image_id"]
                and lifecycle_configuration(old) == plan["source"]["original_lifecycle"], "original_changed")
        observed = {old_id: {"name": old["Name"].lstrip("/"), "running": old["State"]["Running"]}}
        if candidate:
            new = items[candidate]
            require(new["Image"] == plan["source"]["candidate_image"]
                    and new["Config"]["Labels"].get(WEB_LABEL) == fingerprint
                    and new["Config"]["Labels"].get("com.docker.compose.service") == "web", "candidate_changed")
            observed[candidate] = {"name": new["Name"].lstrip("/"), "running": new["State"]["Running"]}
        actions = recovery_actions("web", old_id, candidate, observed, plan["name"], plan["retained"],
                                   "pyp-wallet-abandoned-web-" + fingerprint[:12])
        names = {plan["name"], plan["retained"], "pyp-wallet-abandoned-web-" + fingerprint[:12]}
        require(not any(i["Name"].lstrip("/") in names and key not in observed for key, i in items.items()),
                "recovery_name_occupied")
        require(peers(items, set(observed)) == plan["peers"], "peers_changed")
        proof = {"profile": PROFILE, "release": fingerprint, "plan_digest": digest(plan),
                 "journal_digest": digest(rows), "observed": observed, "actions": actions,
                 "bindings": bridge.adoption_runtime_binding({key: items[key] for key in observed}),
                 "peers_digest": digest(plan["peers"])}
        return proof, plan, journal, candidate

    def recover(self, fingerprint, approval):
        self._assert_locked()
        self.authorized.check()
        proof, plan, journal, candidate = self.recovery_inventory(fingerprint)
        require(plan["manifest"] == self.authorized.selection["manifest"] and digest(proof) == approval,
                "recovery_approval_changed")
        effects = WebEffects(self._assert_locked, journal)
        journal.record("recovery_approved", approval)
        effects.restore("web", plan["source"], plan["name"], plan["retained"], candidate)
        old_id = plan["source"]["original"]["container_id"]
        deadline = time.monotonic() + 90
        while effects.inspect(old_id)["State"].get("Health", {}).get("Status") != "healthy":
            require(time.monotonic() < deadline, "recovered_web_unhealthy")
            self.preserved(plan, candidate)
            time.sleep(1)
        self.verify_result(plan, candidate)
        journal.record("recovered_verified", {"original": old_id})
        return {"status": "recovered_verified", "original": old_id}


def main(expected_support_sha):
    try:
        line = sys.stdin.buffer.readline(65537)
        require(len(line) <= 65536 and line.endswith(b"\n"), "request_invalid")
        request = json.loads(line)
        require(set(request) == {"support_sha", "run_id", "token", "operation", "manifest", "release", "approval"}
                and request["support_sha"] == expected_support_sha
                and type(request["run_id"]) is int and request["run_id"] > 0
                and request["operation"] in {"stage", "inventory", "publish", "recovery-inventory", "recover"}
                and (request["release"] == "none" or HEX.fullmatch(request["release"]))
                and (request["approval"] == "none" or HEX.fullmatch(request["approval"])), "request_invalid")
        manifest = validate_manifest(request["manifest"])
        authorization = WebApproval(request)
        authorization.validate()
        host = WebHost(authorization)
        operation = request["operation"]
        if operation == "inventory":
            assert_no_pending()
            plan, _ = host.observe_web(manifest)
            result = {"status": "inventoried", "fingerprint": digest(plan), "plan": plan}
        elif operation == "recovery-inventory":
            proof, plan, _, _ = host.recovery_inventory(request["release"])
            require(plan["manifest"] == manifest, "recovery_manifest_changed")
            result = {"status": "recovery_inventoried", "fingerprint": digest(proof), "proof": proof}
        else:
            with host.lock():
                if operation == "stage":
                    result = host.stage(manifest, sys.stdin.buffer)
                elif operation == "publish":
                    require(request["release"] == request["approval"], "publish_approval_invalid")
                    result = host.publish(manifest, request["approval"])
                else:
                    result = host.recover(request["release"], request["approval"])
        print(json.dumps(result, sort_keys=True))
        return 0
    except Exception:  # noqa: BLE001 - do not expose host configuration or tokens
        # Never print raw Docker/GitHub/configuration exception bodies or tokens.
        print('{"status":"refused","error":"web_only_release_failed"}')
        return 1
