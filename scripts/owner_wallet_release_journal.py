"""Durable release intents and identity-bounded recovery for wallet API/web."""

from __future__ import annotations

import json
import os
import re
import stat
from pathlib import Path

from scripts.owner_wallet_release_preflight import TARGET_ROLES, PreflightError


class ReleaseJournal:
    """Exclusive append-only journal. The caller holds the production release lock."""

    def __init__(self, directory: Path, fingerprint: str):
        if not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
            raise PreflightError("wallet_journal_fingerprint_invalid")
        info = directory.lstat()
        if (not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700
                or info.st_uid != os.geteuid() or any(p.is_symlink() for p in directory.parents)):
            raise PreflightError("wallet_journal_directory_invalid")
        self.path = directory / f"{fingerprint}.jsonl"
        self.fingerprint = fingerprint

    def read(self):
        fd = os.open(self.path, os.O_NOFOLLOW | os.O_RDONLY)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600
                    or not 0 < info.st_size <= 1024 * 1024):
                raise PreflightError("wallet_journal_file_invalid")
            raw = stream.read(1024 * 1024 + 1)
        if len(raw) != info.st_size or not raw.endswith(b"\n"):
            raise PreflightError("wallet_journal_truncated")
        try:
            rows = [json.loads(line) for line in raw.splitlines()]
            if (rows[0]["event"] != "prepared" or any(
                    set(row) != {"fingerprint", "event", "detail"} or row["fingerprint"] != self.fingerprint
                    for row in rows)):
                raise PreflightError("wallet_journal_identity_changed")
        except (ValueError, KeyError, TypeError) as error:
            raise PreflightError("wallet_journal_invalid") from error
        return rows

    def _append(self, event, detail, flags):
        data = (json.dumps({"fingerprint": self.fingerprint, "event": event, "detail": detail},
                           separators=(",", ":"), sort_keys=True) + "\n").encode()
        fd = os.open(self.path, flags | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "ab") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600):
                raise PreflightError("wallet_journal_file_invalid")
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())

    def begin(self, selection):
        self._append("prepared", selection, os.O_CREAT | os.O_EXCL)
        fd = os.open(self.path.parent, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def record(self, event, detail=None):
        self._append(event, detail, os.O_APPEND)


def recovery_actions(role, original, candidate, observed, operational_name, retained_name, abandoned_name=None):
    """Choose actions only with observations for the recorded IDs and names."""
    if role not in TARGET_ROLES or not operational_name or not retained_name or operational_name == retained_name:
        raise PreflightError("wallet_recovery_scope_invalid")
    if original == candidate or set(observed) != ({original} if candidate is None else {original, candidate}):
        raise PreflightError("wallet_recovery_identity_unknown")
    old = observed[original]
    if old["name"] not in {operational_name, retained_name}:
        raise PreflightError("wallet_recovery_original_name_invalid")
    if candidate is not None:
        new = observed[candidate]
        candidate_is_retained = abandoned_name is not None and new["name"] == abandoned_name
        if candidate_is_retained:
            if new["running"] is not False or type(old["running"]) is not bool:
                raise PreflightError("wallet_recovery_candidate_state_invalid")
        elif (new["name"] != operational_name or old["name"] != retained_name or old["running"] is not False
              or type(new["running"]) is not bool):
            raise PreflightError("wallet_recovery_candidate_state_invalid")
    elif type(old["running"]) is not bool or (old["name"] == retained_name and old["running"]):
        raise PreflightError("wallet_recovery_original_state_invalid")
    if old["name"] == retained_name and old["running"]:
        raise PreflightError("wallet_recovery_original_state_invalid")
    actions = []
    if candidate is not None and not candidate_is_retained:
        if new["running"]:
            actions.append(("stop_candidate", candidate))
        actions.append(("retain_candidate", candidate))
    if old["name"] == retained_name:
        actions.append(("restore_original_name", original))
    if not old["running"]:
        actions.append(("start_original", original))
    return actions
