"""Prova POSIX do controlador; fronteiras Docker/SQL sintéticas."""
import json
from copy import deepcopy

import pytest

from scripts import global_postgresql_facial_compatibility as compatibility
from scripts import global_postgresql_maintenance_executor as maintenance_module
from scripts.test_global_postgresql_publication_program import (
    host as _host,
)
from scripts.test_global_postgresql_publication_program import (
    staged_publication as _publication,
)

host = _host
staged_publication = _publication


@pytest.fixture
def proof(staged_publication, monkeypatch):
    setup = staged_publication
    facial_items = {role: source["item"] for role, source in setup.plan.payload["facials"].items()}
    pg = "sha256:" + "7" * 64
    controller = compatibility.FacialCompatibility(setup.maintenance, setup.executor._receipt, facial_items,
                                                  postgres_image=pg, postgres_uid=70)
    setup.proof, setup.owned, setup.commands = controller, {}, []
    setup.fault = None
    previous = setup.maintenance._run
    def run(args, input_text=None, timeout=45):
        command = args[3:]
        if args[:3] != maintenance_module.DOCKER:
            return previous(args, input_text=input_text, timeout=timeout)
        if command[:2] == ["image", "inspect"]:
            if command[2] == pg:
                return json.dumps([{"Id": pg, "Config": {"Entrypoint": ["docker-entrypoint.sh"],
                                                         "Volumes": {"/var/lib/postgresql/data": {}}}}])
            if command[2] in {item["Image"] for item in facial_items.values()}:
                return json.dumps([{"Id": command[2], "Config": {}}])
        if command[:2] == ["container", "ls"]:
            if "--filter" in command:
                cid = command[-1].removeprefix("id=")
                return cid if cid in setup.owned else ""
            return previous(args, input_text=input_text, timeout=timeout) + "\n" + "\n".join(setup.owned)
        if command[0] == "inspect" and any(cid in setup.owned for cid in command[1:]):
            return json.dumps([setup.owned[cid] if cid in setup.owned else json.loads(
                previous([*maintenance_module.DOCKER, "inspect", cid]))[0] for cid in command[1:]])
        if command[0] == "create":
            labels = dict(command[i + 1].split("=", 1) for i, value in enumerate(command) if value == "--label")
            role = labels[controller.label_prefix + ".role"]
            assert controller._load()["phase"] == role + "_create_attempted"
            index = next(i for i, value in enumerate(command) if value.startswith("sha256:"))
            cid = f"{800 + len(setup.commands):064x}"
            item = {"Id": cid, "Name": "/" + command[command.index("--name") + 1], "Image": command[index],
                "Config": {"Labels": labels, "Cmd": command[index + 1:],
                    "Entrypoint": [command[command.index("--entrypoint") + 1]],
                    "Env": [command[i + 1] for i, value in enumerate(command) if value == "--env"]},
                "HostConfig": {"NetworkMode": command[command.index("--network") + 1], "ReadonlyRootfs": True,
                    "Memory": 512 * 1024**2, "MemorySwap": 512 * 1024**2, "NanoCpus": 500000000,
                    "PidsLimit": 128, "CapDrop": ["ALL"], "SecurityOpt": ["no-new-privileges"],
                    "Tmpfs": {command[i + 1].split(":", 1)[0]: command[i + 1].split(":", 1)[1]
                              for i, value in enumerate(command) if value == "--tmpfs"},
                    "RestartPolicy": {"Name": "no"}}, "RestartCount": 0,
                "State": {"Running": False, "Status": "created", "OOMKilled": False, "Restarting": False, "ExitCode": 0}}
            setup.owned[cid] = item
            setup.commands.append(command)
            if setup.fault == "identity": item["Image"] = "sha256:" + "f" * 64
            return cid
        if command[0] == "start" and command[-1] in setup.owned:
            item = setup.owned[command[-1]]
            role = item["Config"]["Labels"][controller.label_prefix + ".role"]
            assert controller._load()["phase"] == role + "_start_attempted"
            item["State"].update(Running=role == "db", Status="running" if role == "db" else "exited")
            setup.commands.append(command)
            if role == "migrate" and setup.fault == "migration":
                item["State"]["ExitCode"] = 1
            if role in compatibility.CLASSES:
                return json.dumps({"schema_head": "wrong" if setup.fault == "schema" else controller.schema_final,
                                   "empty_claim": True, "tables": 100})
            return ""
        if command[0] == "exec" and command[1] in setup.owned:
            assert command[2] == "pg_isready"
            return "accepting connections"
        if command[0] == "stop" and command[-1] in setup.owned:
            assert command[1:3] == ["--timeout", "-1"]
            assert controller._load()["phase"] == "db_stop_attempted"
            if setup.fault == "stop": raise ValueError("synthetic-stop-uncertain")
            setup.owned[command[-1]]["State"].update(Running=False, Status="exited", ExitCode=0)
            setup.commands.append(command)
            return ""
        if command[0] == "rm" and command[-1] in setup.owned:
            assert setup.owned[command[-1]]["State"]["Running"] is False
            setup.owned.pop(command[-1]); setup.commands.append(command)
            return ""
        return previous(args, input_text=input_text, timeout=timeout)
    monkeypatch.setattr(setup.maintenance, "_run", run)
    controller.install(approval=controller.fingerprint)
    return setup


def test_proof_uses_own_synthetic_db_old_images_and_verified_cleanup(proof):
    setup = proof; before = deepcopy(setup.peers)
    result = setup.proof.run(approval=setup.proof.fingerprint)
    assert result["status"] == "validated" and result["cleanup"] == "verified"
    assert result["schema_head"] == "20261201_0133" and setup.owned == {} and setup.peers == before
    assert set(result["images"]) == compatibility.FACIALS
    creates = [command for command in setup.commands if command[0] == "create"]
    assert len(creates) == 5 and "none" in creates[0]
    for command in creates[1:]:
        assert command[command.index("--network") + 1].startswith("container:")
        assert "DATABASE_URL=" + compatibility.DSN in command
        assert "--mount" not in command and "--publish" not in command
    assert all("--force" not in command and "restart" not in command and "kill" not in command
               for command in setup.commands)
    with pytest.raises(maintenance_module.MaintenanceExecutionError): setup.proof.run(approval=setup.proof.fingerprint)
    assert setup.proof._load()["phase"] == "validated"


@pytest.mark.parametrize("fault", ["identity", "migration", "schema", "stop"])
def test_failure_preserves_uncertain_resources_and_originals(proof, fault):
    setup = proof; before = deepcopy(setup.peers); setup.fault = fault
    with pytest.raises(maintenance_module.MaintenanceExecutionError): setup.proof.run(approval=setup.proof.fingerprint)
    assert setup.proof._load()["phase"] == "refused" and setup.proof._load()["cleanup"] == "unverified"
    assert setup.peers == before and setup.owned
    assert all(command[-1] not in setup.peers for command in setup.commands if command[0] in {"stop", "rm"})
