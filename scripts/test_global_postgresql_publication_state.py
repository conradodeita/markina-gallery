"""Estado POSIX real; reusa contratos do verificador de bundle existente."""
import json
from copy import deepcopy
from types import SimpleNamespace

import pytest

from scripts import global_postgresql_maintenance_executor as maintenance_module
from scripts import global_postgresql_publication_state as state_module
from scripts.test_global_postgresql_publication_program import (
    host as _shared_host,
)
from scripts.test_global_postgresql_publication_program import (
    staged_publication as _shared_publication,
)

host = _shared_host
staged_publication = _shared_publication


@pytest.fixture
def cached_publication(staged_publication, monkeypatch):
    setup = staged_publication
    cache = maintenance_module.ROOT / "bundles"
    cache.mkdir(mode=0o700)
    bundle = cache / (setup.plan.payload["bundle_sha256"] + ".bundle")
    bundle.write_bytes(b"synthetic-bundle-gate-boundary"); bundle.chmod(0o600)
    observed = {"verified": False, "refuse": False, "authorized": True}

    def verify(path, **expected):
        # Artifact format/integrity has its own existing gate tests. This
        # boundary verifies the selector passes actual fixed-cache bytes and
        # the exact immutable identity, rather than a serialized receipt.
        assert path == bundle and path.read_bytes() == b"synthetic-bundle-gate-boundary"
        assert expected == {"expected_sha": setup.plan.payload["sha"], "run_id": setup.plan.payload["run_id"],
            "source_manifest_sha256": setup.plan.payload["source_manifest_sha256"],
            "expected_bundle_sha256": setup.plan.payload["bundle_sha256"]}
        observed["verified"] = True
        if observed["refuse"]: raise ValueError("synthetic-private-artifact-error")
        return setup.executor._receipt
    monkeypatch.setattr(state_module, "verify_release_bundle", verify)
    def run(_self, args, **options):
        return setup.maintenance._run(args, **options)
    monkeypatch.setattr(maintenance_module.MaintenanceExecutor, "_run", run)
    args = {"target_sha": setup.plan.payload["sha"],
            "candidate_sha256": setup.maintenance._plan["models"]["candidate_sha256"],
            "program_fingerprint": setup.plan.fingerprint, "authorize": lambda *_: observed["authorized"]}
    return SimpleNamespace(setup=setup, args=args, observed=observed, bundle=bundle)


def test_private_state_roundtrip_reconstructs_same_program_without_execution(cached_publication):
    fixture = cached_publication
    before = (fixture.setup.executor.directory / "journal.json").read_bytes()
    result = state_module.load_prepared_publication(**fixture.args)
    assert result is not fixture.setup.executor
    assert result._program.fingerprint == fixture.setup.plan.fingerprint
    assert result._drain.fingerprint == fixture.setup.drain.fingerprint
    assert result._drain.private_context == fixture.setup.drain.private_context
    assert result._load()[1]["phase"] == "prepared" and fixture.observed["verified"] is True
    assert (result.directory / "journal.json").read_bytes() == before
    assert fixture.setup.state["events"] == []
    assert "synthetic-private" not in repr(result)


@pytest.mark.parametrize("staged_publication", [True], indirect=True)
def test_history_roundtrip_is_bound_to_program_and_maintenance(cached_publication):
    fixture = cached_publication
    result = state_module.load_prepared_publication(**fixture.args)
    context = result._drain.private_context
    assert set(context["retained_peers"]) == {"8" * 64}
    assert context == fixture.setup.drain.private_context
    assert result._drain.fingerprint == fixture.setup.plan.payload["drain"]
    assert context["retained_peers"]["8" * 64]["binding"] == result._maintenance._plan["peers"]["8" * 64]
    assert fixture.setup.state["events"] == []


@pytest.mark.parametrize("kind", ["context", "bundle", "private_mode", "started", "authorization"])
def test_unapproved_state_is_refused_without_repair_or_execution(cached_publication, kind):
    fixture = cached_publication
    setup = fixture.setup
    if kind == "context":
        path = setup.executor.directory / "drain.json"
        value = json.loads(path.read_bytes()); value["handlers"]["api"] = "f" * 64
        path.write_text(json.dumps(value))
    if kind == "bundle": fixture.observed["refuse"] = True
    if kind == "private_mode": fixture.bundle.chmod(0o644)
    if kind == "authorization": fixture.observed["authorized"] = False
    if kind == "started":
        path = setup.maintenance.directory / "journal.json"
        value = json.loads(path.read_bytes()); value["phase"] = "apply_stop_attempted"
        path.write_text(json.dumps(value))
    before = (setup.executor.directory / "journal.json").read_bytes()
    with pytest.raises(state_module.PublicationStateError) as error:
        state_module.load_prepared_publication(**fixture.args)
    assert "synthetic-private" not in str(error.value) and setup.state["events"] == []
    assert (setup.executor.directory / "journal.json").read_bytes() == before
    assert fixture.observed["verified"] is (kind == "bundle")


def test_selector_refuses_a_path_instead_of_a_digest(cached_publication):
    fixture = cached_publication
    with pytest.raises(state_module.PublicationStateError):
        state_module.load_prepared_publication(**(fixture.args | {"candidate_sha256": "../unapproved"}))
    assert fixture.observed["verified"] is False and fixture.setup.state["events"] == []


@pytest.mark.parametrize("fault", [None, "database", "backup", "service_attempt", "reviewed_program", "nginx",
                                   "proxy_recreated", "proxy_model", "proxy_files", "proxy_network", "proxy_projection"])
def test_prior_expansion_requires_exact_recovered_evidence(tmp_path, monkeypatch, fault):
    digest = state_module.bridge.digest
    sha = "a" * 40
    candidate = "b" * 64
    binding = {"container_id": "c" * 64, "image_id": "sha256:" + "6" * 64, "configuration": "7" * 64}
    database = {"container_id": "d" * 64, "configuration": "e" * 64}
    plan = {"sha": sha, "binding": binding,
            "models": {"candidate_sha256": candidate, "source_model_sha256": "8" * 64,
                       "original_resolved_sha256": "9" * 64},
            "files": {"/etc/nginx/nginx.conf": "2" * 64}, "networks": {"internal": "b" * 64},
            "projection": {"host": {"PortBindings": {"80/tcp": [{"HostPort": "8080"}]}}}}
    context = {"maintenance": digest(plan), "observer": {"db": database}}
    items = {"worker": {"item": {"Id": "2" * 64}, "lifecycle": {"settings": "same"}}}
    backup = {"snapshot_id": "3" * 64, "archive_sha256": "4" * 64,
              "archive_size_bytes": 100, "validated_at": "2026-12-04T10:00:00Z"}
    program = {"sha": sha, "schema_start": "20261113_0126", "schema_final": "20261201_0133",
               "maintenance": digest(plan), "drain": digest(context), "sources": items, "facials": {},
               "backup_config_fingerprint": "5" * 64}
    source = {"sha": sha, "candidate": candidate, "program": digest(program), "run_id": 7,
              "backup_digest": digest(backup)}
    restored = {"sha": sha, "fingerprint": digest(plan), "phase": "restored_verified",
                "maintenance_verified": False, "binding": binding}
    journal = {"sha": sha, "fingerprint": digest(program), "phase": "refused", "backup": backup,
               "error_code": "b1_publication_services_refused", "schema_revision": "20261201_0133",
               "attempts": [{"phase": phase} for phase in (
                   "maintenance_attempted", "drain_attempted", "backup_create_attempted", "backup_start_attempted",
                   "backup_cleanup_attempted", "migrate_create_attempted", "migrate_start_attempted",
                   "migrate_cleanup_attempted")]}
    current_database = dict(database)
    if fault == "database": current_database["container_id"] = "f" * 64
    if fault == "backup": backup["archive_size_bytes"] += 1
    if fault == "service_attempt": journal["attempts"].append({"phase": "api_create_attempted"})
    if fault == "reviewed_program": program["schema_start"] = "other"
    current_plan = deepcopy(plan)
    if fault == "nginx": current_plan["binding"]["image_id"] = "sha256:" + "f" * 64
    if fault and fault.startswith("proxy_"):
        current_plan["binding"].update(container_id="f" * 64, configuration="a" * 64)
    if fault == "proxy_model": current_plan["models"]["original_resolved_sha256"] = "a" * 64
    if fault == "proxy_files": current_plan["files"]["/etc/nginx/nginx.conf"] = "a" * 64
    if fault == "proxy_network": current_plan["networks"]["internal"] = "a" * 64
    if fault == "proxy_projection": current_plan["projection"]["host"]["PortBindings"] = {}
    directory = tmp_path / (candidate + "-" + sha)
    publication = directory / ("publication-" + source["program"])
    files = {directory / "plan.json": plan, directory / "journal.json": restored,
             publication / "drain.json": context, publication / "journal.json": journal,
             publication / "program.json": program}
    locked = []
    monkeypatch.setattr(maintenance_module, "ROOT", tmp_path)
    monkeypatch.setattr(state_module.private_files, "_private_directory", {tmp_path, directory, publication}.remove)
    executor = SimpleNamespace(_maintenance=SimpleNamespace(_plan=current_plan,
        _check_lock=lambda: locked.append(True), _read=lambda path: json.dumps(files[path])),
        _program=SimpleNamespace(payload=program),
        _drain=SimpleNamespace(private_context={"observer": {"db": current_database}}))
    if fault in (None, "proxy_recreated"):
        assert state_module.verify_prior_expansion(executor, source) == backup
    else:
        with pytest.raises(ValueError):
            state_module.verify_prior_expansion(executor, source)
    assert locked == [True]
