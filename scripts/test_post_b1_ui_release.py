"""Contracts of the new fixed profile; reuse existing POSIX engine fixtures."""
import json
from copy import deepcopy
from functools import partial

import pytest

from scripts import post_b1_ui_release as post
from scripts import production_app_compose_bridge as bridge
from scripts import test_global_postgresql_publication_program as shared
from scripts.global_postgresql_maintenance_executor import MaintenanceExecutionError
from scripts.global_postgresql_publication_program import (
    PublicationProgram,
    PublicationProgramError,
)
from scripts.test_global_postgresql_publication_program import host  # noqa: F401

SOURCE = {"sha": post.PUBLISHED_B1_SHA, "candidate": "7" * 64, "program": "8" * 64, "run_id": 47443911200}


def test_fixed_profile_cannot_be_used_as_historical_b1_program():
    values = shared.sources()
    receipt, images, models, originals, facials = values
    result = post.prepare_post_b1_program(receipt, images, models, published_source=SOURCE,
        maintenance_fingerprint="a" * 64, drain_fingerprint="b" * 64,
        originals=originals, facial_originals=facials, compatibility_digest="c" * 64,
        restore_evidence_digest="d" * 64, backup_config_fingerprint="e" * 64)
    assert result.payload["schema_start"] == "20261201_0133"
    assert result.payload["schema_final"] == "20261204_0134"
    assert result.summary["deployment_authorized"] is False
    assert result.expansion_source is None
    with pytest.raises(PublicationProgramError):
        _ = PublicationProgram(result.payload).expansion_source
    for key, value in (("schema_start", "20261113_0126"), ("schema_final", "other"),
                       ("profile", "b1"), ("migration_sha256", "f" * 64)):
        modified = result.payload | {key: value}
        with pytest.raises(PublicationProgramError):
            _ = post.PostB1Program(modified).expansion_source
    assert "sources" not in repr(result)


@pytest.fixture
def post_fixture(host, monkeypatch, request):  # noqa: F811
    original_stage = post.PostB1Executor.stage
    def stage(executor, **kwargs):
        source = deepcopy(SOURCE)
        old = {"sha": source["sha"], "schema_final": "20261201_0133",
               "facials": executor._program.payload["facials"]}
        source["program"] = bridge.digest(old)
        executor._program._payload["published_source"] = source
        base = post.maintenance_module.ROOT / (source["candidate"] + "-" + source["sha"])
        directory = base / ("publication-" + source["program"])
        directory.mkdir(mode=0o700, parents=True)
        base.chmod(0o700)
        journal = {"sha": source["sha"], "schema_revision": "20261201_0133",
                   "fingerprint": source["program"], "phase": "published_verified",
                   "proxy": executor._maintenance._plan["binding"],
                   "facials_resumed": {role: {} for role in post.FACIALS},
                   "services": {role: {"phase": "healthy", "id": value["item"]["Id"], "binding": value["binding"]}
                                for role, value in executor._program.payload["sources"].items()}}
        for name, content in (("program", old), ("journal", journal)):
            path = directory / (name + ".json")
            path.write_text(json.dumps(content), encoding="utf8")
            path.chmod(0o600)
        # Directory identity is derived after constructing the fixed selector.
        executor.directory = executor._maintenance.directory / (executor.directory_prefix + executor._program.fingerprint)
        return original_stage(executor, approval=executor._program.fingerprint)
    monkeypatch.setattr(post.PostB1Executor, "stage", stage)
    monkeypatch.setattr(shared, "PublicationExecutor", post.PostB1Executor)
    monkeypatch.setattr(shared, "prepare_publication_program", partial(post.prepare_post_b1_program, published_source=SOURCE))
    return shared.staged_publication.__wrapped__(host, monkeypatch, request)


def test_post_b1_data_phase_uses_0133_backup_and_exact_palette_command(post_fixture, monkeypatch):
    setup = post_fixture
    result = shared.data_phase(setup, monkeypatch)
    assert setup.state["events"] == ["maintenance", "drain", "backup", "migrate"]
    assert result["schema_revision"] == "20261204_0134"
    assert setup.state["oneoffs"] == {}
    assert setup.state["created"][-1]["Cmd"] == ["-B", "-m", "app.post_b1_ui_migration", "apply-palette"]
    assert setup.executor.directory.name.startswith("post-b1-ui-")


@pytest.mark.parametrize("phase", ["refused", "prepared", "schema_expanded"])
def test_source_b1_must_be_published_and_unchanged_before_maintenance(post_fixture, monkeypatch, phase):
    setup = post_fixture
    source = setup.plan.payload["published_source"]
    path = post.maintenance_module.ROOT / (source["candidate"] + "-" + source["sha"]) / ("publication-" + source["program"]) / "journal.json"
    original = json.loads(path.read_text())
    path.write_text(json.dumps(original | {"phase": phase}))
    with pytest.raises(MaintenanceExecutionError):
        shared.data_phase(setup, monkeypatch)
    assert setup.state["events"] == []


def test_post_b1_publishes_only_four_services_and_preserves_peer_inventory(post_fixture, monkeypatch):
    setup = post_fixture
    apply = setup.maintenance.apply
    shared.data_phase(setup, monkeypatch)
    apply(approval=setup.maintenance.fingerprint)
    for role in {"api", "worker", "preview-adjustment-worker"} | post.FACIALS:
        entry = setup.plan.payload["sources" if role in post.TARGETS else "facials"][role]
        setup.peers[entry["item"]["Id"]]["State"].update(Running=False, Status="exited", ExitCode=0)
    shared.wire_publication_runtime(setup, monkeypatch)
    setup.executor.publish_services(approval=setup.plan.fingerprint)
    result = setup.executor.reopen(approval=setup.plan.fingerprint)
    assert result["phase"] == "published_verified"
    assert set(result["services"]) == {"api", "web", "worker", "preview-adjustment-worker"}
    assert setup.state["schema"] == "20261204_0134"
    assert all(record["phase"] == "healthy" for record in result["services"].values())


def test_only_verified_expansion_can_resume_without_repeating_data_phase(post_fixture, monkeypatch):
    setup = post_fixture
    apply = setup.maintenance.apply
    shared.data_phase(setup, monkeypatch)
    apply(approval=setup.maintenance.fingerprint)
    for role in {"api", "worker", "preview-adjustment-worker"} | post.FACIALS:
        entry = setup.plan.payload["sources" if role in post.TARGETS else "facials"][role]
        setup.peers[entry["item"]["Id"]]["State"].update(Running=False, Status="exited", ExitCode=0)
    shared.wire_publication_runtime(setup, monkeypatch)
    events = list(setup.state["events"])
    result = setup.executor.execute(approval=setup.plan.fingerprint, compatibility_evidence=setup.compatibility,
                                    restore_evidence=setup.restore, authenticate=lambda *_: True)
    assert result["phase"] == "published_verified"
    assert setup.state["events"] == events == ["maintenance", "drain", "backup", "migrate"]
    assert setup.state["schema"] == "20261204_0134"


@pytest.mark.parametrize("kind", ["backup_exit", "identity", "schema"])
def test_post_b1_failure_keeps_evidence_and_never_downgrades(post_fixture, monkeypatch, kind):
    setup = post_fixture
    setup.state["bad_exit"] = kind == "backup_exit"
    setup.state["bad_identity"] = kind == "identity"
    setup.state["wrong_schema"] = kind == "schema"
    with pytest.raises(MaintenanceExecutionError):
        shared.data_phase(setup, monkeypatch)
    assert setup.executor._load()[1]["phase"] == "refused"
    assert setup.state["schema"] == "20261201_0133"
    assert len(setup.state["oneoffs"]) == 1


@pytest.mark.parametrize("fault", ["candidate_exit", "web_abnormal", "extra_peer"])
def test_new_profile_reuses_service_failure_preservation_contract(post_fixture, monkeypatch, fault):
    setup = shared.ready_publication.__wrapped__(post_fixture, monkeypatch)
    shared.test_failed_publication_retains_sources_and_never_reopens(setup, fault)
    assert setup.state["schema"] == "20261204_0134"


def test_new_profile_roundtrips_root_cache_and_preflight_without_execution(post_fixture, monkeypatch):
    from scripts import test_global_postgresql_publication_state as state_tests
    cached = state_tests.cached_publication.__wrapped__(post_fixture, monkeypatch)
    before = (post_fixture.executor.directory / "journal.json").read_bytes()
    result = post.load_prepared_post_b1(**cached.args)
    assert type(result) is post.PostB1Executor
    assert cached.observed["verified"] is True and result._program.fingerprint == post_fixture.plan.fingerprint
    assert (result.directory / "journal.json").read_bytes() == before
    assert post_fixture.state["events"] == []


@pytest.mark.parametrize("fault", [None, "backup", "attempt", "services", "schema"])
def test_expanded_cache_is_read_only_and_requires_complete_own_resume_evidence(post_fixture, monkeypatch, fault):
    from scripts import global_postgresql_publication_state as state
    from scripts import test_global_postgresql_publication_state as state_tests
    setup = post_fixture
    cached = state_tests.cached_publication.__wrapped__(setup, monkeypatch)
    apply = setup.maintenance.apply
    shared.data_phase(setup, monkeypatch)
    apply(approval=setup.maintenance.fingerprint)
    for role in {"api", "worker", "preview-adjustment-worker"} | post.FACIALS:
        entry = setup.plan.payload["sources" if role in post.TARGETS else "facials"][role]
        setup.peers[entry["item"]["Id"]]["State"].update(Running=False, Status="exited", ExitCode=0)
    shared.wire_publication_runtime(setup, monkeypatch)
    path = setup.executor.directory / "journal.json"
    journal = json.loads(path.read_bytes())
    if fault == "backup": journal["backup"] = {"synthetic_incomplete": True}
    if fault == "attempt": journal["attempts"].pop()
    if fault == "services": journal["services"] = {"api": {"phase": "created"}}
    if fault == "schema": setup.state["schema"] = "20261201_0133"
    path.write_text(json.dumps(journal), encoding="utf8")
    before, events = path.read_bytes(), list(setup.state["events"])
    # DB is an external boundary. The newly reconstructed observer must use
    # the same explicit empty synthetic DB contract as the staged fixture.
    monkeypatch.setattr(state.HostObservation, "database_counts", lambda _: {
        "queued_or_processing": 0, "open_transactions": 0, "other_client_sessions": 0})
    if fault:
        with pytest.raises(state.PublicationStateError): post.load_prepared_post_b1(**cached.args)
    else:
        loaded = post.load_prepared_post_b1(**cached.args)
        assert loaded._load()[1]["phase"] == "schema_expanded"
    assert path.read_bytes() == before and setup.state["events"] == events


@pytest.fixture
def post_compatibility(post_fixture, monkeypatch):
    from scripts import post_b1_ui_compatibility as post_compat
    from scripts import test_global_postgresql_facial_compatibility as proof_tests
    monkeypatch.setattr(proof_tests.compatibility, "FacialCompatibility", post_compat.PostB1Compatibility)
    return proof_tests.proof.__wrapped__(post_fixture, monkeypatch)


def test_post_b1_compatibility_uses_fixed_schema_own_resources_and_cleanup(post_compatibility):
    setup = post_compatibility
    before = deepcopy(setup.peers)
    result = setup.proof.run(approval=setup.proof.fingerprint)
    assert result["status"] == "validated" and result["cleanup"] == "verified"
    assert result["schema_head"] == "20261204_0134" and setup.owned == {} and setup.peers == before
    assert set(result["proofs"]) == post.FACIALS
    assert setup.proof.directory.name.startswith("post-b1-compatibility-")
    creates = [c for c in setup.commands if c[0] == "create"]
    assert all(c[c.index("--name") + 1].startswith("pyp-post-b1-compat-") for c in creates)
    assert any("app.post_b1_ui_migration" in x for c in creates for x in c)
    assert all("--publish" not in c and "--mount" not in c for c in creates)


@pytest.mark.parametrize("fault", ["identity", "migration", "schema", "stop"])
def test_post_b1_compatibility_uncertainty_preserves_resources_and_originals(post_compatibility, fault):
    from scripts.test_global_postgresql_facial_compatibility import (
        test_failure_preserves_uncertain_resources_and_originals,
    )
    test_failure_preserves_uncertain_resources_and_originals(post_compatibility, fault)
