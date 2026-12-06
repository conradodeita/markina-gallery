"""Journal durability and recovery decisions on synthetic service observations."""

import json
import os

import pytest

from scripts.owner_wallet_release_journal import ReleaseJournal, recovery_actions
from scripts.owner_wallet_release_preflight import PreflightError


@pytest.mark.skipif(os.name != "posix", reason="Oracle journal uses POSIX file protections")
def test_journal_reserves_fingerprint_and_records_intent(tmp_path):
    directory = tmp_path / "protected"
    directory.mkdir(mode=0o700)
    journal = ReleaseJournal(directory, "a" * 64)
    journal.begin({"services": ["api", "web"]})
    journal.record("api_stop_attempted", {"id": "original"})
    with pytest.raises(FileExistsError):
        journal.begin({"services": ["api", "web"]})
    rows = [json.loads(line) for line in journal.path.read_text().splitlines()]
    assert [row["event"] for row in rows] == ["prepared", "api_stop_attempted"]
    assert rows[-1]["detail"] == {"id": "original"}


@pytest.mark.parametrize(("original", "candidate", "expected"), [
    ({"name": "api", "running": True}, None, []),
    ({"name": "api", "running": False}, None, [("start_original", "old")]),
    ({"name": "retained", "running": False}, None,
     [("restore_original_name", "old"), ("start_original", "old")]),
    ({"name": "retained", "running": False}, {"name": "api", "running": True},
     [("stop_candidate", "new"), ("retain_candidate", "new"),
      ("restore_original_name", "old"), ("start_original", "old")]),
])
def test_recovery_uses_pinned_ids(original, candidate, expected):
    observations = {"old": original}
    if candidate:
        observations["new"] = candidate
    assert recovery_actions("api", "old", "new" if candidate else None, observations,
                            "api", "retained") == expected


def test_recovery_refuses_unrecorded_occupant():
    observations = {"old": {"name": "retained", "running": False},
                    "unknown": {"name": "api", "running": True}}
    with pytest.raises(PreflightError, match="wallet_recovery_identity_unknown"):
        recovery_actions("api", "old", None, observations, "api", "retained")


def test_recovery_resumes_after_candidate_was_retained():
    observed = {"old": {"name": "retained", "running": False},
                "new": {"name": "abandoned", "running": False}}
    assert recovery_actions("api", "old", "new", observed, "api", "retained", "abandoned") == [
        ("restore_original_name", "old"), ("start_original", "old"),
    ]
    observed["old"] = {"name": "api", "running": True}
    assert recovery_actions("api", "old", "new", observed, "api", "retained", "abandoned") == []
