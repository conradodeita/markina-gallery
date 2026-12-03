"""Estado POSIX real; reusa contratos do verificador de bundle existente."""
import json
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
