"""Publish only the dedicated preview-adjustment worker on the current schema."""

from __future__ import annotations

import hashlib
import json
import time
from copy import deepcopy

from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_backup_runtime import (
    normalize_writer_lang,
    writer_model_runtime,
)
from scripts.global_postgresql_host_observation import lifecycle_configuration
from scripts.login_photo_release_execute import ensure_root, journal_id, verify_http
from scripts.login_photo_release_inventory import (
    TARGET_SCHEMA,
    schema_revision,
    select_runtime,
)
from scripts.owner_wallet_release_docker import WalletDockerEffects
from scripts.owner_wallet_release_journal import ReleaseJournal, recovery_actions
from scripts.owner_wallet_release_stage import DOCKER, command, docker, git, image
from scripts.preview_adjustment_0135_contract import ROLE, validate_manifest
from scripts.web_only_release_contract import (
    HEX,
    REVISION,
    TARGET,
    digest,
    validate_role_image,
)
from scripts.web_only_release_host import containers, peers

NAME = "markina-gallery-preview-adjustment-worker-1"
PROJECT = "markina-gallery"
ORIGINAL_ID = "e85d15b3c6d75b4af9113b027f8a42c2d9caff2e49e6906454333f7b47ec408a"
ORIGINAL_IMAGE = (
    "sha256:5c66ae1482a8a4f22bbb03e61b828bf7c9787613830e65a098b90c90b5be1dea"
)
MARKER = "io.pickyourpic.preview-adjustment-0135"
COMMAND = ["python", "-m", "app.preview_adjustment.worker"]
APPDIR = "/opt/rawtherapee"
VERSION = "RawTherapee, version 5.13, command line."
RESTART = {"Name": "unless-stopped", "MaximumRetryCount": 0}
PREVIEW_LEASE = b"""BEGIN READ ONLY;
SET LOCAL statement_timeout='5s';
SELECT count(*) FROM public.preview_adjustment
WHERE status='processing' AND updated_at >= now() - interval '180 seconds';
ROLLBACK;
"""


def require(condition, reason):
    if not condition:
        raise ValueError("preview_adjustment_0135_" + reason)


def names(fingerprint):
    require(
        isinstance(fingerprint, str) and HEX.fullmatch(fingerprint),
        "fingerprint_invalid",
    )
    return (
        "pyp-preview-0135-retained-" + fingerprint[:12],
        "pyp-preview-0135-abandoned-" + fingerprint[:12],
    )


def resolve(document):
    payload = json.dumps(bridge._escape_compose(document), sort_keys=True).encode()
    normalized = bridge._decode_compose_literals(
        json.loads(
            # A null Compose value would otherwise inherit the SSH locale.
            command(
                "/usr/bin/env",
                "-u",
                "LANG",
                *DOCKER,
                "compose",
                "--env-file",
                "/dev/null",
                "-p",
                PROJECT,
                "--project-directory",
                "/opt/markina-gallery/docker",
                "-f",
                "-",
                "config",
                "--format",
                "json",
                data=payload,
            )
        )
    )
    require(
        normalized.get("name") == PROJECT and set(normalized["services"]) == {ROLE},
        "resolved_model_scope_changed",
    )
    return normalized


def prove(document, item, selected_image):
    service = document["services"][ROLE]
    effective, unset = writer_model_runtime(ROLE, service, item)
    bridge._prove_service_model_fields(
        ROLE, service, document, effective, selected_image, unset_environment=unset
    )


def prepare(original, old_image, candidate, revision):
    config, host = original["Config"], original["HostConfig"]
    require(
        config.get("Cmd") == COMMAND
        and config.get("StopSignal", "SIGTERM") == "SIGTERM"
        and host["RestartPolicy"] == RESTART
        and not host.get("PortBindings")
        and original["State"].get("Health", {}).get("Status") == "healthy",
        "original_service_contract_changed",
    )
    mounts = original["Mounts"]
    require(
        len(mounts) == 1
        and mounts[0].get("Type") == "volume"
        and mounts[0].get("Destination") == "/var/lib/markina/derivatives"
        and mounts[0].get("RW") is True,
        "derivative_mount_changed",
    )
    networks = original["NetworkSettings"]["Networks"]
    require(set(networks) == {"markina-gallery_internal"}, "network_scope_changed")

    effective, unset = normalize_writer_lang(ROLE, original)
    source = bridge._adoption_document_fields(
        ROLE, effective, old_image, project=PROJECT, unset_environment=unset
    )
    source["name"] = PROJECT
    prove(resolve(source), original, old_image)
    document = bridge.replacement_document(
        ROLE, source, effective, candidate["Id"], revision
    )
    service = document["services"][ROLE]
    service["stop_signal"] = "SIGTERM"
    env = service["environment"]
    new_config = candidate["Config"]
    defaults = bridge.environment_map(new_config.get("Env") or [])
    # A generic backup worker can carry a bare LANG masking the base image default.
    # Continue to mask it on the dedicated image, retaining all original values.
    if "LANG" in unset or ("LANG" in defaults and "LANG" not in env):
        require("LANG" in defaults, "candidate_lang_contract_changed")
        env["LANG"] = None
    require(
        defaults.get("RAWTHERAPEE_APPDIR") == APPDIR
        and env.get("RAWTHERAPEE_APPDIR", APPDIR) == APPDIR
        and env.get("OMP_NUM_THREADS") == "1"
        and env.get("MEDIA_DERIVATIVES_ROOT") == mounts[0]["Destination"]
        and not (set(defaults) - set(env) - {"RAWTHERAPEE_APPDIR"}),
        "candidate_environment_drift",
    )
    env["RAWTHERAPEE_APPDIR"] = APPDIR
    require(
        not new_config.get("Volumes")
        and not new_config.get("ExposedPorts")
        and not new_config.get("Healthcheck")
        and new_config.get("Cmd") == COMMAND,
        "candidate_role_contract_changed",
    )
    labels = service["labels"]
    require(
        not (set(new_config["Labels"]) - set(labels) - {TARGET, REVISION})
        and MARKER not in config["Labels"],
        "candidate_labels_changed",
    )
    for label in (TARGET, REVISION):
        labels[label] = new_config["Labels"][label]

    projected = deepcopy(original)
    projected["Image"] = candidate["Id"]
    projected["Config"]["Labels"].update(labels)
    projected["Config"]["StopSignal"] = "SIGTERM"
    projected["Config"]["Env"] = [
        f"{key}={value}" if value is not None else key for key, value in env.items()
    ]
    prove(document, projected, candidate)
    prove(resolve(document), projected, candidate)
    body = deepcopy(projected["Config"])
    body.update(
        Image=candidate["Id"],
        Hostname=service.get("hostname", ""),
        HostConfig=deepcopy(host),
    )
    endpoints = {}
    for alias, options in service["networks"].items():
        network_name = document["networks"][alias]["name"]
        network_id = networks[network_name]["NetworkID"]
        (observed,) = json.loads(docker("network", "inspect", network_name))
        require(
            observed["Id"] == network_id
            and observed["Name"] == network_name
            and observed.get("Driver") == "bridge",
            "network_identity_changed",
        )
        endpoints[network_name] = {
            "NetworkID": network_id,
            "Aliases": options.get("aliases", []),
        }
        if options.get("gw_priority"):
            endpoints[network_name]["GwPriority"] = options["gw_priority"]
    body["NetworkingConfig"] = {"EndpointsConfig": endpoints}
    proof = {
        "original": bridge.adoption_runtime_binding({ROLE: original})[ROLE],
        "original_lifecycle": lifecycle_configuration(original),
        "candidate_image": candidate["Id"],
        "model_digest": digest(document),
        "started": original["State"]["StartedAt"],
    }
    return proof, {"name": NAME, "body": body, "document": document, "image": candidate}


def check_handler(container_id, revision):
    path = "backend/app/preview_adjustment/worker.py"
    expected = git("cat-file", "blob", revision + ":" + path)
    require(
        b"signal.signal(signal.SIGTERM, _request_stop)" in expected,
        "handler_not_cooperative",
    )
    observed = docker(
        "exec",
        container_id,
        "python",
        "-I",
        "-B",
        "-c",
        "import hashlib,pathlib; p=pathlib.Path('/app/app/preview_adjustment/worker.py'); "
        "print(hashlib.sha256(p.read_bytes()).hexdigest())",
        timeout=10,
    )
    require(
        observed.decode().strip() == hashlib.sha256(expected).hexdigest(),
        "handler_bytes_changed",
    )


def collect(manifest):
    validate_manifest(manifest)
    items = containers()
    selected = select_runtime(items)
    require(schema_revision(selected["db"]) == TARGET_SCHEMA, "schema_changed")
    original = items[ORIGINAL_ID]
    labels = original["Config"]["Labels"]
    peers_running = [
        item["Id"]
        for item in items.values()
        if item["Config"]["Labels"].get("com.docker.compose.service") == ROLE
        and item["Config"]["Labels"].get("com.docker.compose.project") == PROJECT
        and item["State"]["Running"]
    ]
    require(
        peers_running == [ORIGINAL_ID]
        and original["Name"] == "/" + NAME
        and original["Image"] == ORIGINAL_IMAGE
        and labels.get("com.docker.compose.project") == PROJECT
        and labels.get("com.docker.compose.service") == ROLE,
        "original_worker_changed",
    )
    revision = manifest["product_sha"]
    for role in ("api", "web"):
        require(
            image(selected[role]["Image"])["Config"]["Labels"].get(REVISION)
            == revision,
            "active_application_revision_changed",
        )
    candidate = image(manifest["tag"])
    validate_role_image(candidate, manifest, ROLE)
    require(candidate["Id"] != ORIGINAL_IMAGE, "candidate_reuses_generic_image")
    check_handler(ORIGINAL_ID, revision)
    source, prepared = prepare(original, image(ORIGINAL_IMAGE), candidate, revision)
    verify_http()
    preserved = peers(items, {ORIGINAL_ID})
    require(peers(containers(), {ORIGINAL_ID}) == preserved, "peers_changed")
    return {
        "manifest_digest": digest(manifest),
        "schema": TARGET_SCHEMA,
        "revision": revision,
        "replace": source,
        "database": selected["db"]["Id"],
        "peers_digest": digest(preserved),
        "peers_count": len(preserved),
    }, prepared


def no_live_lease(database):
    result = docker(
        "exec",
        "-i",
        database,
        "sh",
        "-c",
        'exec psql -XqAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
        data=PREVIEW_LEASE,
        timeout=10,
    )
    require(result.decode().split() == ["0"], "adjustment_lease_active")


def check_peers(plan, candidate=None):
    items = containers()
    excluded = {ORIGINAL_ID}
    if candidate:
        excluded.add(candidate)
    require(digest(peers(items, excluded)) == plan["peers_digest"], "peers_changed")
    require(schema_revision(items[plan["database"]]) == TARGET_SCHEMA, "schema_changed")


class PreviewEffects(WalletDockerEffects):
    """Bound the shared Docker primitives to this worker and a cooperative signal."""

    def _candidate(self, role, candidate, prepared, *, running):
        item = self.inspect(candidate)
        labels = item["Config"]["Labels"]
        state = item["State"]
        require(
            role == ROLE
            and item["Name"] == "/" + NAME
            and item["Image"] == prepared["image"]["Id"]
            and labels.get(MARKER) == self._journal.fingerprint
            and state["Running"] is running
            and not state.get("Paused")
            and not state.get("Restarting")
            and not state.get("OOMKilled")
            and item["RestartCount"] == 0,
            "candidate_identity_changed",
        )
        projected = deepcopy(item)
        del projected["Config"]["Labels"][MARKER]
        prove(prepared["document"], projected, prepared["image"])
        return item

    def drain(self, identity):
        require(
            self.inspect(identity)["HostConfig"]["RestartPolicy"] == RESTART,
            "restart_policy_changed",
        )
        self._intent(
            ROLE,
            "disable_restart",
            identity,
            lambda: self._run("update", "--restart=no", identity),
        )
        try:
            self._intent(
                ROLE,
                "drain",
                identity,
                lambda: self._run("kill", "--signal=SIGTERM", identity),
            )
            deadline = time.monotonic() + 120
            while self.inspect(identity)["State"]["Running"]:
                require(time.monotonic() < deadline, "worker_drain_timeout")
                time.sleep(1)
            state = self.inspect(identity)["State"]
            require(
                state["ExitCode"] == 0 and not state.get("OOMKilled"),
                "worker_drain_exit_invalid",
            )
        finally:
            self.restore_restart(identity)

    def restore_restart(self, identity):
        self._intent(
            ROLE,
            "restore_restart",
            identity,
            lambda: self._run("update", "--restart=unless-stopped", identity),
        )

    def replace_preview(self, source, prepared, database):
        self._assert_locked()
        original = self._original(source, NAME, True)
        require(
            original["Id"] == ORIGINAL_ID
            and bridge.adoption_runtime_binding({ROLE: original})[ROLE]
            == source["original"],
            "original_binding_changed",
        )
        retained, abandoned = names(self._journal.fingerprint)
        self._no_container(retained)
        self._no_container(abandoned)
        self.drain(ORIGINAL_ID)
        self._original(source, NAME, False)
        no_live_lease(database)
        self._intent(
            ROLE,
            "retain",
            ORIGINAL_ID,
            lambda: self._run("rename", ORIGINAL_ID, retained),
        )
        self._original(source, retained, False)
        self._no_container(NAME)
        body = deepcopy(prepared["body"])
        body["Labels"][MARKER] = self._journal.fingerprint
        candidate = self._intent(ROLE, "create", NAME, lambda: self._create(NAME, body))
        self._journal.record(ROLE + "_candidate_identified", candidate)
        self._candidate(ROLE, candidate, prepared, running=False)
        self._intent(ROLE, "start", candidate, lambda: self._run("start", candidate))
        return candidate


def publish(manifest, fingerprint, authorization, host, root):
    with host.lock():
        authorization.check()
        plan, prepared = collect(manifest)
        require(digest(plan) == fingerprint, "publication_inventory_changed")
        ensure_root(root)
        require(
            all(
                ReleaseJournal(root, entry.stem).read()[-1]["event"]
                in {"published_verified", "recovered_verified"}
                for entry in root.glob("*.jsonl")
            ),
            "earlier_release_pending",
        )
        journal = ReleaseJournal(root, fingerprint)
        journal.begin(plan)
        effects = PreviewEffects(host._assert_locked, journal, release_label=MARKER)
        authorization.check()
        candidate = effects.replace_preview(plan["replace"], prepared, plan["database"])
        require(effects.healthy(ROLE, candidate, prepared), "candidate_unhealthy")
        check_handler(candidate, plan["revision"])
        version = (
            docker("exec", candidate, "rawtherapee-cli", timeout=20)
            .decode()
            .splitlines()
        )
        require(VERSION in version, "rawtherapee_probe_failed")
        check_peers(plan, candidate)
        verify_http()
        check_peers(plan, candidate)
        effects._original(plan["replace"], names(fingerprint)[0], False)
        receipt = {
            "status": "published_verified",
            "release": fingerprint,
            "schema": TARGET_SCHEMA,
            "revision": plan["revision"],
            "candidate": candidate,
            "peers_count": plan["peers_count"],
        }
        journal.record("published_verified", receipt)
        return receipt


def _project_restart(item, rows):
    restart = item["HostConfig"]["RestartPolicy"]
    if restart == {"Name": "no", "MaximumRetryCount": 0}:
        require(
            any(
                row["event"] == ROLE + "_disable_restart_attempted"
                and row["detail"] == item["Id"]
                for row in rows
            ),
            "unattributed_restart_change",
        )
        projected = deepcopy(item)
        projected["HostConfig"]["RestartPolicy"] = RESTART
        return projected, True
    require(restart == RESTART, "restart_policy_changed")
    return item, False


def recovery_inventory(manifest, fingerprint, root):
    validate_manifest(manifest)
    retained, abandoned = names(fingerprint)
    journal = ReleaseJournal(root, fingerprint)
    rows = journal.read()
    plan = rows[0]["detail"]
    require(
        digest(plan) == fingerprint
        and plan["manifest_digest"] == digest(manifest)
        and rows[-1]["event"] != "recovered_verified",
        "recovery_manifest_changed",
    )
    source = plan["replace"]
    items = containers()
    candidate = journal_id(rows, ROLE + "_candidate_identified")
    if candidate is None and any(
        row["event"] == ROLE + "_create_attempted" for row in rows
    ):
        matches = [
            item["Id"]
            for item in items.values()
            if item["Name"] == "/" + NAME
            and item["Image"] == source["candidate_image"]
            and item["Config"]["Labels"].get(MARKER) == fingerprint
            and item["Config"]["Labels"].get("com.docker.compose.service") == ROLE
        ]
        require(len(matches) == 1, "candidate_creation_outcome_unknown")
        candidate = matches[0]
    original, reset = _project_restart(items[ORIGINAL_ID], rows)
    require(
        original["Image"] == ORIGINAL_IMAGE
        and lifecycle_configuration(original) == source["original_lifecycle"],
        "recovery_original_changed",
    )
    selected = {ORIGINAL_ID: items[ORIGINAL_ID]}
    resets = [ORIGINAL_ID] if reset else []
    if candidate is not None:
        item = items[candidate]
        labels = item["Config"]["Labels"]
        require(
            item["Image"] == source["candidate_image"]
            and labels.get(MARKER) == fingerprint
            and labels.get("com.docker.compose.service") == ROLE
            and labels.get("com.docker.compose.project") == PROJECT,
            "recovery_candidate_changed",
        )
        _, reset = _project_restart(item, rows)
        if reset:
            resets.append(candidate)
        selected[candidate] = item
    require(
        not any(
            item["Name"].lstrip("/") in (NAME, retained, abandoned)
            and key not in selected
            for key, item in items.items()
        ),
        "recovery_name_conflict",
    )
    observed = {
        key: {"name": item["Name"].lstrip("/"), "running": item["State"]["Running"]}
        for key, item in selected.items()
    }
    # The existing planner scopes names and IDs. Here its effects are restricted
    # to the preview worker by the journal, model and fixed role guards above.
    actions = recovery_actions(
        "api", ORIGINAL_ID, candidate, observed, NAME, retained, abandoned
    )
    check_peers(plan, candidate)
    proof = {
        "release": fingerprint,
        "actions": actions,
        "observed": observed,
        "bindings": bridge.adoption_runtime_binding(selected),
        "restart_resets": resets,
        "journal_digest": digest(rows),
    }
    return proof, journal, plan, candidate


def recover(manifest, fingerprint, approved, authorization, host, root):
    with host.lock():
        authorization.check()
        proof, journal, plan, candidate = recovery_inventory(
            manifest, fingerprint, root
        )
        require(
            digest(proof) == approved and approved != fingerprint,
            "recovery_inventory_changed",
        )
        effects = PreviewEffects(host._assert_locked, journal, release_label=MARKER)
        journal.record("recovery_approved", approved)
        for identity in proof["restart_resets"]:
            authorization.check()
            effects.restore_restart(identity)
        for action, identity in proof["actions"]:
            authorization.check()
            if action == "stop_candidate":
                effects.drain(identity)
                no_live_lease(plan["database"])
                continue
            if action == "start_original":
                require(identity == ORIGINAL_ID, "recovery_start_scope_changed")
                effects._intent(
                    ROLE,
                    action,
                    identity,
                    lambda identity=identity: effects._run("start", identity),
                )
                continue
            require(
                action in {"retain_candidate", "restore_original_name"},
                "recovery_action_invalid",
            )
            name = names(fingerprint)[1] if action == "retain_candidate" else NAME
            effects._no_container(name)
            effects._intent(
                ROLE,
                action,
                identity,
                lambda identity=identity, name=name: effects._run(
                    "rename", identity, name
                ),
            )

        deadline = time.monotonic() + 90
        while (
            effects.inspect(ORIGINAL_ID)["State"].get("Health", {}).get("Status")
            != "healthy"
        ):
            require(time.monotonic() < deadline, "original_unhealthy")
            time.sleep(1)
        effects._original(plan["replace"], NAME, True)
        verify_http()
        check_peers(plan, candidate)
        receipt = {
            "status": "recovered_verified",
            "release": fingerprint,
            "schema": TARGET_SCHEMA,
            "original": ORIGINAL_ID,
        }
        journal.record("recovered_verified", receipt)
        return receipt
