from copy import deepcopy
from unittest.mock import Mock

import pytest

from scripts import public_upload_0135_recovery as recovery


@pytest.mark.parametrize("api_started", [False, True])
def test_recovery_preserves_compatible_index_once_api_can_have_admitted_mpo(
    monkeypatch, tmp_path, api_started,
):
    fingerprint = "a" * 64
    manifest = {"revision": "b" * 40}
    plan = {"manifest": "manifest", "database": "db", "replace": {}}
    items = {"db": {"Name": "/test-db"}}
    index_candidate = "c" * 64
    rows = [{"event": "prepared", "detail": plan}]

    for role in recovery.ORDER:
        service, retained, _ = recovery.names_for(role, fingerprint)
        identity = f"original-{role}"
        plan["replace"][role] = {
            "original": {"container_id": identity, "image_id": "base"},
            "original_lifecycle": "original-config", "candidate_image": "updated",
        }
        items[identity] = {
            "Id": identity, "Image": "base", "Name": "/" + (retained if role == recovery.ROLE else service),
            "State": {"Running": role != recovery.ROLE},
            "HostConfig": {"RestartPolicy": {"Name": "unless-stopped"}},
        }
        if role == recovery.ROLE:
            items[index_candidate] = {
                "Id": index_candidate, "Image": "updated", "Name": "/" + service,
                "State": {"Running": True, "Health": {"Status": "healthy"}},
                "Config": {"Labels": {recovery.MARKER: fingerprint, "com.docker.compose.service": role}},
            }
    rows.append({"event": "face-index-worker_candidate_identified", "detail": index_candidate})
    if api_started:
        rows.append({"event": "api_start_attempted", "detail": "api"})
    journal = Mock()
    journal.read.return_value = deepcopy(rows)
    monkeypatch.setattr(recovery, "ReleaseJournal", lambda *_: journal)
    monkeypatch.setattr(recovery, "digest", lambda data: fingerprint if data == plan else "manifest")
    monkeypatch.setattr(recovery, "containers", lambda: items)
    monkeypatch.setattr(recovery, "lifecycle_configuration", lambda _: "original-config")
    monkeypatch.setattr(recovery, "same_peers", lambda *_: True)
    monkeypatch.setattr(recovery, "schema_revision", lambda _: "20261207_0135")
    monkeypatch.setattr(recovery.bridge, "adoption_runtime_binding", lambda _: {})

    proof, _ = recovery.recovery_inventory(manifest, fingerprint, tmp_path)
    assert proof["retain_compatible_index"] is api_started
    if api_started:
        assert proof["actions"][recovery.ROLE] == []
    else:
        assert proof["actions"][recovery.ROLE][0] == ("stop_candidate", index_candidate)
