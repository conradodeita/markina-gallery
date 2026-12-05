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

@pytest.mark.parametrize("fault", [None, "name", "unattributed", "missing", "duplicate", "model"])
def test_recovery_inventory_requires_create_intent_and_exact_candidate(fault, monkeypatch):
    from types import SimpleNamespace

    executor = post.PostB1Executor.__new__(post.PostB1Executor)
    executor._program = SimpleNamespace(payload={"sources": {"api": {"name": "app-api"}}})
    executor._maintenance = SimpleNamespace(_plan={"peers": {"original": {}}})
    item = {"Name": "/app-api"}
    observed = {"original": {}, "candidate": item}
    attempt = {"phase": "api_create_attempted", "name": "app-api"}
    journal = {"attempts": [attempt]}
    if fault == "name":
        attempt["name"] = "elsewhere"
    if fault == "unattributed":
        observed["unknown"] = {"Name": "/another-api"}
    if fault == "missing":
        observed.pop("candidate")
        journal["services"] = {"api": {"id": "candidate", "phase": "created"}}
    if fault == "duplicate":
        journal["attempts"].append(dict(attempt))

    def inspect_candidate(role, cid, *, healthy, allow_exited):
        assert (role, cid, healthy, allow_exited) == ("api", "candidate", False, True)
        if fault == "model":
            raise ValueError("refused")
        return item

    monkeypatch.setattr(executor, "_candidate", inspect_candidate)
    if fault is None:
        assert executor._recovery_candidates(observed, journal) == {"api": "candidate"}
    else:
        with pytest.raises(ValueError):
            executor._recovery_candidates(observed, journal)

@pytest.mark.parametrize("fault", [None, "schema", "proxy", "peer", "previous_attempt"])
def test_recovery_inventory_fingerprints_only_verified_state(fault, tmp_path, monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace

    executor = post.PostB1Executor.__new__(post.PostB1Executor)
    executor.directory = tmp_path
    plan = {"sources": {}, "facials": {}, "sha": "a" * 40, "backup_config_fingerprint": "config"}
    executor._program = SimpleNamespace(fingerprint="program", payload=plan)
    journal = {"phase": "refused", "error_code": "b1_publication_services_refused",
               "schema_revision": post.SCHEMA_FINAL, "attempts": []}
    peer = {"Id": "peer", "Image": "image", "Name": "/peer", "State": {"Status": "running"}}
    proxy = {"Id": "proxy", "Image": "image"}
    binding = post.bridge.adoption_runtime_binding({"peer": peer})["peer"]
    proxy_binding = post.bridge.adoption_runtime_binding({"proxy": proxy})["proxy"]
    executor._maintenance = SimpleNamespace(
        _plan={"peers": {"peer": binding}, "files": {}, "models": {"candidate_sha256": "model"}},
        phase="maintenance_verified",
        _guard=lambda op, approval, **kwargs: nullcontext(), _check_lock=lambda: None,
        _load=lambda: ({"candidate.compose.json": b"model"}, {
            "binding": {} if fault == "proxy" else proxy_binding}),
        _verify=lambda *args, **kwargs: None,
        _http=lambda maintenance: None,
    )
    executor._load = lambda: (plan, journal)
    executor._schema = lambda: post.SCHEMA_START if fault == "schema" else post.SCHEMA_FINAL
    executor._config_fingerprint = lambda: "config"
    executor._inspect_publication_containers = lambda: (proxy, [proxy, peer])
    monkeypatch.setattr(post, "verify_published_origin", lambda executor: True)
    if fault == "peer":
        peer["Image"] = "unexpected"
    if fault == "previous_attempt":
        (tmp_path / "recovery.json").touch()
    if fault:
        with pytest.raises(ValueError):
            executor.recovery_inventory(approval="program")
    else:
        first = executor.recovery_inventory(approval="program")
        assert first["phase"] == "recovery_inventory_verified" and first["candidate_count"] == 0
        assert executor.recovery_inventory(approval="program") == first
        peer["State"]["StartedAt"] = "new-start"
        assert executor.recovery_inventory(approval="program")["fingerprint"] != first["fingerprint"]


@pytest.mark.parametrize("fault", [None, "fingerprint", "candidate_stop", "proxy"])
def test_recovery_compensates_in_order_and_never_replays_journal(fault, tmp_path, monkeypatch):
    import json
    from contextlib import nullcontext
    from copy import deepcopy
    from types import SimpleNamespace

    executor = post.PostB1Executor.__new__(post.PostB1Executor)
    executor.directory = tmp_path
    original = {"Id": "original", "Name": "/api-retained", "Image": "old", "RestartCount": 0,
                "State": {"Status": "exited", "Running": False}}
    candidate = {"Id": "candidate", "Name": "/api", "Image": "new", "RestartCount": 0,
                 "State": {"Status": "running", "Running": True}}
    target = {"Id": "proxy", "Name": "/nginx", "Image": "proxy"}
    executor._program = SimpleNamespace(payload={
        "sha": "f" * 40, "sources": {"api": {"item": deepcopy(original) | {"Name": "/api"}, "name": "api"}},
        "facials": {},
    })
    items = {"original": original, "candidate": candidate}
    journal = {"phase": "refused"}
    context = {"program": "program", "journal": post.bridge.digest(journal),
               "candidates": {"api": "candidate"}, "proxy": post.maintenance_module._binding(target),
               "bindings": post.bridge.adoption_runtime_binding(items),
               "status": {"candidate": executor._recovery_status(candidate)}}
    executor._load = lambda: (executor._program.payload, journal)
    executor._inspect = lambda cid: deepcopy(items[cid])
    executor._candidate = lambda *args, **kwargs: deepcopy(candidate)
    executor._recovered_peers = lambda *args: (target, {"peer": "verified"})

    def inspect_original(role, *, retained, running):
        assert role == "api" and original["State"]["Running"] is running
        assert original["Name"] == ("/api-retained" if retained else "/api")
        return deepcopy(original)

    def snapshot():
        if (tmp_path / "recovery.json").exists():
            raise ValueError("recovery already attempted")
        return context

    executor._original = inspect_original
    executor._recovery_snapshot = snapshot
    monkeypatch.setattr(post, "lifecycle_configuration", lambda item: item["Image"])
    monkeypatch.setattr(post.private_files, "_sync_directory", lambda path: None)
    calls = []

    def docker(args, *, timeout):
        calls.append(args[0])
        item = items[args[3] if args[0] == "stop" else args[1]]
        if args[0] == "stop":
            if fault == "candidate_stop":
                raise ValueError("stop refused")
            item["State"] = {"Status": "exited", "Running": False, "ExitCode": 0}
        elif args[0] == "rename":
            item["Name"] = "/" + args[2]
        elif args[0] == "start":
            item["State"] = {"Status": "running", "Running": True, "OOMKilled": False,
                             "Restarting": False, "Health": {"Status": "healthy"}}

    def reverse(*args, **kwargs):
        calls.append("reverse")
        assert not candidate["State"]["Running"] and original["State"]["Running"]
        assert original["Name"] == "/api" and candidate["Name"].startswith("/pyp-post-b1-failed-api-")
        if fault == "proxy":
            raise ValueError("proxy refused")
        return {"phase": "restored_verified"}

    executor._maintenance = SimpleNamespace(_guard=lambda *args, **kwargs: nullcontext(), _check_lock=lambda: None,
                                            _docker=docker, _reverse_for_recovery=reverse)
    approval = post.bridge.digest(context)
    if fault:
        with pytest.raises(ValueError):
            executor.recover(approval="wrong" if fault == "fingerprint" else approval)
    else:
        assert executor.recover(approval=approval)["phase"] == "recovered_verified"
    if fault == "fingerprint":
        assert calls == [] and list(tmp_path.iterdir()) == []
        return
    expected = ["stop"] if fault == "candidate_stop" else ["stop", "rename", "rename", "start", "reverse"]
    assert calls == expected
    recovery = json.loads((tmp_path / "recovery.json").read_bytes())
    assert recovery["phase"] == ("refused" if fault else "recovered_verified")
    with pytest.raises(ValueError):
        executor.recover(approval=approval)
    assert calls == expected


def test_refused_publication_recovers_via_real_proxy_executor(post_fixture, monkeypatch):
    setup = post_fixture
    executor = setup.executor
    apply = setup.maintenance.apply
    shared.data_phase(setup, monkeypatch)
    apply(approval=setup.maintenance.fingerprint)
    originals = {role: entry["item"]["Id"] for role, entry in
                 (setup.plan.payload["sources"] | setup.plan.payload["facials"]).items()}
    for role, cid in originals.items():
        if role != "web":
            setup.peers[cid]["State"].update(Running=False, Status="exited", ExitCode=0)
    shared.wire_publication_runtime(setup, monkeypatch)
    setup.state["bad_service"] = "worker"
    with pytest.raises(MaintenanceExecutionError):
        executor.publish_services(approval=setup.plan.fingerprint)
    journal = executor._load()[1]
    assert journal["phase"] == "refused" and journal["schema_revision"] == post.SCHEMA_FINAL
    assert set(journal["services"]) >= {"api", "worker"}
    candidates = {v["id"] for v in journal["services"].values()}
    prior_run = setup.maintenance._run

    def runtime(args, input_text=None, timeout=45):
        command = args[3:]
        if args[:3] == post.maintenance_module.DOCKER and command[0] in {"stop", "rename", "start"}:
            cid = command[-1] if command[0] == "stop" else command[1]
            if cid in setup.peers:
                recovery = json.loads((executor.directory / "recovery.json").read_bytes())
                assert recovery["attempts"][-1]["arguments"] == command
                item = setup.peers[cid]
                if command[0] == "rename":
                    item["Name"] = "/" + command[2]
                elif command[0] == "stop":
                    item["State"].update(Status="exited", Running=False, ExitCode=0)
                else:
                    item["State"].update(Status="running", Running=True, ExitCode=0,
                                         Health={"Status": "healthy"})
                return ""
        return prior_run(args, input_text=input_text, timeout=timeout)

    monkeypatch.setattr(setup.maintenance, "_run", runtime)
    inventory = executor.recovery_inventory(approval=setup.plan.fingerprint)
    assert inventory["candidate_count"] == len(candidates)
    with pytest.raises(MaintenanceExecutionError):
        executor.recover(approval="9" * 64)
    assert not (executor.directory / "recovery.json").exists()
    result = executor.recover(approval=inventory["fingerprint"])
    assert result["phase"] == "recovered_verified" and executor._load()[1] == journal
    assert setup.maintenance._load()[1]["phase"] == "restored_verified"
    assert setup.state["schema"] == post.SCHEMA_FINAL
    assert all(setup.peers[cid]["State"]["Running"] for cid in originals.values())
    assert all(cid in setup.peers and not setup.peers[cid]["State"]["Running"] for cid in candidates)
