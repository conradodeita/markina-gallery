"""Check release boundaries without acquiring Docker or GitHub credentials."""

from unittest.mock import Mock

import pytest

from scripts import tenant_wildcard_publication as publication
from scripts.tenant_signup_0138_contract import Refusal, digest
from scripts.tenant_wildcard_artifact import FILES, prove_sources, sha256


def test_proof_detects_changes_beyond_the_reviewed_sources():
    sources = {name: (b"old", name.encode()) for name in FILES}
    base = {"modules": {key: sha256(b"old") for key in sources}, "metadata": {},
            "packages": [], "models": {}}
    candidate = {**base, "modules": {key: sha256(new) for key, (_, new) in sources.items()}}
    assert prove_sources(base, candidate, sources) == candidate["modules"]
    for field in ("modules", "metadata", "packages", "models"):
        with pytest.raises(Refusal, match="unreviewed_runtime_change"):
            prove_sources(base, {**candidate, field: None}, sources)


def test_inventory_cannot_create_or_activate(monkeypatch):
    monkeypatch.setattr(publication, "existing_receipt", lambda: None)
    monkeypatch.setattr(publication, "reviewed_sources", Mock())
    runtime = Mock()
    runtime.collect_api.return_value = ({"product": publication.PRODUCT}, {})
    result = publication.operate(runtime, "inventory", "none")
    assert result["fingerprint"] == digest(result["plan"])
    runtime.prepare_candidate.assert_not_called()
    runtime.activate.assert_not_called()


def test_publication_refuses_stale_inventory_and_missing_rehearsal(monkeypatch):
    runtime = Mock()
    runtime.collect_api.return_value = ({"product": publication.PRODUCT}, {})
    monkeypatch.setattr(publication, "existing_receipt", lambda: None)
    with pytest.raises(Refusal, match="inventory_changed"):
        publication.operate(runtime, "publish", "a" * 64)
    runtime.prepare_candidate.assert_not_called()

    monkeypatch.setattr(publication, "existing_receipt", lambda: {"receipt": {"image": "candidate"}})
    missing = Mock(side_effect=FileNotFoundError)
    monkeypatch.setattr(publication, "require_rehearsal", missing)
    with pytest.raises(FileNotFoundError):
        publication.operate(runtime, "publish", digest(runtime.collect_api.return_value[0]))
    runtime.prepare_candidate.assert_not_called()


def test_cut_failure_restores_the_original_before_reporting_failure(monkeypatch):
    receipt = {"receipt": {"image": "candidate"}}
    plan = {"product": publication.PRODUCT}
    approved = digest({**plan, "rehearsal": "proof"})
    runtime = Mock()
    runtime.collect_api.return_value = (plan, {"Id": "original"})
    runtime.approval.selection = {"operation": "publish"}
    runtime.prepare_candidate.return_value = "candidate-id"
    runtime.activate.side_effect = RuntimeError("startup_failed")
    planned_journal = Mock()
    monkeypatch.setattr(publication, "existing_receipt", lambda: receipt)
    monkeypatch.setattr(publication, "require_rehearsal", lambda item: "proof")
    monkeypatch.setattr(publication, "ReleaseJournal", lambda directory, fingerprint: planned_journal)
    with pytest.raises(RuntimeError, match="startup_failed"):
        publication.operate(runtime, "publish", approved)
    runtime.restore.assert_called_once_with("api", {**plan, "rehearsal": "proof"},
                                            "candidate-id", planned_journal)
    runtime.verify_api.assert_called_once()
    planned_journal.record.assert_called_once_with("restored_verified")


def test_existing_exact_native_rehearsal_is_reused_and_drift_is_rejected(monkeypatch):
    import json

    receipt = {"receipt": {"image": publication.PROVEN_IMAGE}}
    proof = {"image": publication.PROVEN_IMAGE, "product": publication.PRODUCT,
             "admission": "verified", "cross_tenant": "verified", "signup": "closed", "tls": "verified"}
    evidence = json.dumps({"manifest": receipt, "rehearsal": proof}, sort_keys=True).encode()
    monkeypatch.setattr(publication, "private_directory", lambda path: None)
    monkeypatch.setattr(publication, "private_read", lambda path: evidence)
    monkeypatch.setattr(publication, "PROVEN_RECEIPT_SHA", sha256(evidence))
    assert publication.reuse_rehearsal(receipt) == {**receipt, "rehearsal": proof}
    with pytest.raises(Refusal, match="rehearsed_image_changed"):
        publication.reuse_rehearsal({"receipt": {"image": "a-different-image"}})
    monkeypatch.setattr(publication, "private_read", lambda path: evidence + b"\n")
    with pytest.raises(Refusal, match="preflight_evidence_changed"):
        publication.reuse_rehearsal(receipt)
