"""Adapter local de sinais B1; execução remota depende de caller protegido."""
from __future__ import annotations

import json
import os
import re
import uuid
from copy import deepcopy
from pathlib import Path

from scripts import global_postgresql_writer_models as private_files
from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_backup_runtime import WRITERS, prove_writer_model
from scripts.global_postgresql_host_observation import HostObservation
from scripts.global_postgresql_initial_quiescence import quiesce_initial_legacy_writers
from scripts.global_postgresql_legacy_preview import LEGACY_IMAGE
from scripts.global_postgresql_maintenance_executor import MaintenanceExecutor, _require
from scripts.global_postgresql_quiescence import quiesce_writers


class HostDrain:
    """Plans, model paths and handler hashes must be reviewed protected inputs."""

    def __init__(self, maintenance, observer, model_sources, *, mode):
        _require(isinstance(maintenance, MaintenanceExecutor) and isinstance(observer, HostObservation)
                 and mode in {"normal", "initial-legacy"} and set(model_sources) == WRITERS)
        for entry in model_sources.values():
            _require(isinstance(entry, dict) and set(entry) == {"path", "sha256"}
                     and isinstance(entry["path"], str) and Path(entry["path"]).is_absolute()
                     and ".." not in Path(entry["path"]).parts
                     and isinstance(entry["sha256"], str) and re.fullmatch(r"[a-f0-9]{64}", entry["sha256"]))
        self._maintenance, self._observer = maintenance, observer
        for cid, snapshot in observer._retained.items():
            _require(maintenance._plan["peers"].get(cid) == snapshot["binding"])
        self._sources, self._mode = deepcopy(model_sources), mode
        self.fingerprint = self._current_fingerprint()
        self._journal = maintenance.directory / ("writers-" + self.fingerprint + ".json")

    def __repr__(self):
        return "HostDrain(private_plan=True)"

    def _current_fingerprint(self):
        return bridge.digest(self.private_context)

    @property
    def private_context(self):
        context = {"maintenance": self._maintenance.fingerprint,
            "observer": self._observer._plan, "networks": self._observer._networks,
            "handlers": self._observer._handlers, "models": self._sources, "mode": self._mode}
        # Empty inventories preserve legacy context bytes and fingerprints.
        if self._observer._retained:
            context["retained_peers"] = self._observer._retained
        return deepcopy(context)

    def _model_proof(self, _observed):
        items = self._observer._collect()
        for role in sorted(WRITERS):
            plan = self._observer._plan[role]
            _require(bridge.adoption_runtime_binding({role: items[role]})[role]["configuration"] == plan["configuration"])
            path = Path(self._sources[role]["path"])
            bridge._validate_tree_no_symlink(path)
            if private_files.MODEL_ROOT in path.parents:
                private_files._private_directory(private_files.MODEL_ROOT)
                for parent in path.parents:
                    if parent == private_files.MODEL_ROOT:
                        break
                    private_files._private_directory(parent)
                bridge._root_metadata(path, mode=0o600)
            else:
                _require(bridge._validate_snapshot_source(path) == self._sources[role]["sha256"])
            raw = bridge._read_private_copy_source(path, self._sources[role]["sha256"], max_size=1024 * 1024)
            document = json.loads(self._observer._docker(
                ["compose", "-p", plan["project"], "--project-directory", "/opt/markina-gallery", "-f", "-",
                 "config", "--format", "json"], input_text=raw.decode()))
            _require(set(document["services"]) == {role})
            image = json.loads(self._observer._docker(["image", "inspect", plan["image_id"]]))[0]
            prove_writer_model(role, document, items[role], image,
                               expected_container_id=plan["container_id"], expected_image_id=plan["image_id"],
                               expected_project=plan["project"])
        after = self._observer._collect()
        _require(bridge.adoption_runtime_binding(items) == bridge.adoption_runtime_binding(after))
        return True

    def run(self, *, approval, timeout_seconds=300):
        maintenance, observer = self._maintenance, self._observer
        with maintenance._guard("quiesce", approval, authorization_fingerprint=self.fingerprint):
            _require(self._current_fingerprint() == self.fingerprint)
            writer_ids = {role: observer._plan[role]["container_id"] for role in WRITERS}
            maintenance._active_for_writers(writer_ids)
            attempts = []
            journal = {"fingerprint": self.fingerprint, "sha": maintenance._plan["sha"],
                       "mode": self._mode, "phase": "preflight", "attempts": attempts,
                       "migration_authorized": False}
            # Exclusive initial create prevents rerunning this drain after any
            # earlier attempt, including interruption before the first signal.
            bridge._write_private_file(self._journal, json.dumps(journal, sort_keys=True).encode())
            private_files._sync_directory(maintenance.directory)

            def persist(phase, **values):
                maintenance._check_lock()
                journal.update(phase=phase, **values)
                temporary = maintenance.directory / (".writers-journal-" + uuid.uuid4().hex)
                bridge._write_private_file(temporary, json.dumps(journal, sort_keys=True).encode())
                os.replace(temporary, self._journal)
                private_files._sync_directory(maintenance.directory)

            def active():
                return maintenance._active_for_writers(writer_ids)

            def observed():
                active()
                signaled = frozenset(a["role"] for a in attempts if a["signal"] == "SIGTERM")
                return observer.observe(signaled=signaled)

            def signal(cid, name):
                # Recheck the authenticated maintenance and the entire observed
                # writer set immediately before persisting/sending each signal.
                values = observed()
                role = next(role for role, ident in writer_ids.items() if ident == cid)
                _require(values[role]["running"] is True and values[role]["healthy"] is True)
                if name == "SIGTERM":
                    _require(values[role]["graceful_handler"] is True)
                else:
                    counts = observer.database_counts()
                    _require(name == "SIGINT" and self._mode == "initial-legacy"
                             and role == "preview-adjustment-worker" and values[role]["image_id"] == LEGACY_IMAGE
                             and counts["queued_or_processing"] == counts["open_transactions"] == 0
                             and all(not values[other]["running"] for other in WRITERS - {role}))
                _require(not any(attempt["role"] == role for attempt in attempts))
                attempts.append({"role": role, "container_id": cid, "signal": name})
                persist("signal_attempted")
                maintenance._docker(["kill", "--signal", name, cid], timeout=30)

            try:
                first = observer.preflight()
                expected = {role: {key: first[role][key] for key in
                                  ("container_id", "image_id", "configuration")} for role in WRITERS}
                common = {"observe": observed, "verify_models": self._model_proof,
                          "send_term": lambda cid: signal(cid, "SIGTERM"),
                          "timeout_seconds": timeout_seconds}
                import time
                common.update(monotonic=time.monotonic, sleep=time.sleep)
                if self._mode == "initial-legacy":
                    result = quiesce_initial_legacy_writers(expected, **common,
                        maintenance_verified=active, database_counts=observer.database_counts,
                        send_int=lambda cid: signal(cid, "SIGINT"))
                else:
                    result = quiesce_writers(expected, **common,
                        other_client_sessions=lambda: observer.database_counts()["other_client_sessions"])
                active()
                persist("quiescence_verified", result=result)
                return deepcopy(journal)
            except (Exception, KeyboardInterrupt, SystemExit):  # noqa: BLE001 - never persist private boundary errors
                persist("refused", error_code="b1_host_drain_refused")
                raise ValueError("b1_host_drain_refused") from None
