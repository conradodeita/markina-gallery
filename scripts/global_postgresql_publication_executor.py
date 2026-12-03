"""Executor B1 protegido. Preparação privada não executa publicação."""
from __future__ import annotations

import json
import uuid

from scripts import global_postgresql_writer_models as private_files
from scripts import production_app_compose_bridge as bridge
from scripts.global_postgresql_backup_release import verify_imported_bundle_images
from scripts.global_postgresql_host_drain import HostDrain
from scripts.global_postgresql_maintenance_executor import MaintenanceExecutor
from scripts.global_postgresql_publication_models import TARGETS
from scripts.global_postgresql_publication_program import (
    FACIALS,
    PublicationProgram,
    require,
)


class PublicationExecutor:
    """Trusted caller owns real CI/environment/evidence authentication.

    This initial interface stages the exact program. Execution must later use
    the same fingerprint and journal rather than accepting replacement JSON.
    """

    def __init__(self, program, maintenance, drain, receipt):
        require(isinstance(program, PublicationProgram) and isinstance(maintenance, MaintenanceExecutor)
                and isinstance(drain, HostDrain)
                and program.payload["maintenance"] == maintenance.fingerprint
                and program.payload["drain"] == drain.fingerprint
                and drain._maintenance is maintenance
                and program.payload["sha"] == maintenance._plan["sha"] == receipt.target_sha
                and program.payload["bundle_sha256"] == receipt.bundle_sha256)
        self._program, self._maintenance, self._drain, self._receipt = program, maintenance, drain, receipt
        self.directory = maintenance.directory / ("publication-" + program.fingerprint)

    def __repr__(self):
        return "PublicationExecutor(private_program=True)"

    def _inspect(self, cid):
        items = json.loads(self._maintenance._docker(["inspect", cid]))
        require(isinstance(items, list) and len(items) == 1 and items[0]["Id"] == cid)
        return items[0]

    def _initial_sources(self):
        plan = self._program.payload
        for role in [*TARGETS, *sorted(FACIALS)]:
            source = plan["sources"][role] if role in TARGETS else plan["facials"][role]
            expected = source["item"]
            item = self._inspect(expected["Id"])
            require(bridge.adoption_runtime_binding({role: item}) == bridge.adoption_runtime_binding({role: expected})
                    and item["RestartCount"] == expected["RestartCount"])
            state = item["State"]
            require(state.get("Running") is True and state.get("Status") == "running"
                    and state.get("Paused") is False and state.get("Restarting") is False
                    and state.get("OOMKilled") is False and state.get("Health", {}).get("Status") == "healthy")

    def stage(self, *, approval):
        maintenance, plan = self._maintenance, self._program.payload
        with maintenance._guard("prepare-publication", approval,
                                authorization_fingerprint=self._program.fingerprint):
            maintenance._load()
            require(maintenance.phase == "prepared")
            maintenance._collect()  # all peers unchanged before stage
            self._initial_sources()
            inspections = {target: json.loads(maintenance._docker(["image", "inspect", image]))
                           for target, image in plan["images"].items()}
            verify_imported_bundle_images(self._receipt, inspections)
            stage = maintenance.directory / (".publication-staging-" + uuid.uuid4().hex)
            stage.mkdir(mode=0o700)
            private_files._private_directory(stage)
            bridge._write_private_file(stage / "program.json", json.dumps(plan, sort_keys=True).encode())
            bridge._write_private_file(stage / "journal.json", json.dumps({
                "phase": "prepared", "fingerprint": self._program.fingerprint, "sha": plan["sha"],
                "attempts": [], "migration_authorized": False,
            }, sort_keys=True).encode())
            self._initial_sources()
            maintenance._collect()
            private_files._sync_directory(stage)
            private_files._publish_no_replace(stage, self.directory)
            private_files._sync_directory(maintenance.directory)
            return {"phase": "prepared", "fingerprint": self._program.fingerprint,
                    "sha": plan["sha"], "services_modified": False, "migration_authorized": False}

    def _load(self):
        private_files._private_directory(self.directory)
        plan = json.loads(self._maintenance._read(self.directory / "program.json"))
        journal = json.loads(self._maintenance._read(self.directory / "journal.json"))
        require(plan == self._program.payload and journal["fingerprint"] == self._program.fingerprint
                and journal["sha"] == plan["sha"])
        return plan, journal
