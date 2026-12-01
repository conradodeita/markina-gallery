"""Persist a selective receipt after the protected caller authenticates its run."""

import hashlib
import json
import re
from uuid import UUID

from sqlalchemy import select, update

from app.auth import GlobalPostgreSQLBackupOperation, GlobalPostgreSQLBackupRun, now

_FIELDS = {
    "operation_id",
    "workflow_run_id",
    "workflow_attempt",
    "workflow_sha",
    "snapshot_id",
    "archive_sha256",
    "database_cleanup",
    "isolator_cleanup",
}


def canonical_selective_receipt(receipt: dict, *, run_id: int, attempt: int, sha: str) -> str:
    if (
        not isinstance(receipt, dict)
        or set(receipt) != _FIELDS
        or type(receipt["workflow_run_id"]) is not int
        or type(receipt["workflow_attempt"]) is not int
        or receipt["workflow_run_id"] != run_id
        or receipt["workflow_attempt"] != attempt
        or receipt["workflow_sha"] != sha
        or not re.fullmatch(r"[0-9a-f]{40}", sha)
        or receipt["database_cleanup"] != "verified"
        or receipt["isolator_cleanup"] != "verified"
        or not isinstance(receipt["snapshot_id"], str)
        or not re.fullmatch(r"[0-9a-f]{64}", receipt["snapshot_id"])
        or not isinstance(receipt["archive_sha256"], str)
        or not re.fullmatch(r"[0-9a-f]{64}", receipt["archive_sha256"])
    ):
        raise ValueError("selective_receipt_invalid")
    try:
        UUID(receipt["operation_id"])
    except (TypeError, ValueError, AttributeError):
        raise ValueError("selective_receipt_invalid") from None
    canonical = json.dumps(receipt, sort_keys=True, separators=(",", ":"))
    return canonical


def persist_selective_receipt(db, receipt: dict, *, run_id: int, attempt: int, sha: str) -> bool:
    canonical = canonical_selective_receipt(receipt, run_id=run_id, attempt=attempt, sha=sha)
    operation_id = UUID(receipt["operation_id"])
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    operation = db.scalar(
        select(GlobalPostgreSQLBackupOperation)
        .where(
            GlobalPostgreSQLBackupOperation.id == operation_id,
            GlobalPostgreSQLBackupOperation.action == "prepare_restore",
            GlobalPostgreSQLBackupOperation.selective_tenant_id.is_not(None),
            GlobalPostgreSQLBackupOperation.selective_snapshot_id == receipt["snapshot_id"],
            GlobalPostgreSQLBackupOperation.selective_workflow_sha == sha,
            GlobalPostgreSQLBackupOperation.workflow_run_id == run_id,
            GlobalPostgreSQLBackupOperation.workflow_run_attempt == attempt,
        )
        .with_for_update()
    )
    if operation is None:
        raise ValueError("selective_receipt_binding_invalid")
    if operation.restore_receipt_sha256 is not None:
        if (
            operation.restore_receipt_sha256 != digest
            or operation.restore_receipt_json != canonical
        ):
            raise ValueError("selective_receipt_conflict")
        return False
    backup_id = db.scalar(
        select(GlobalPostgreSQLBackupRun.id)
        .where(
            GlobalPostgreSQLBackupRun.snapshot_id == receipt["snapshot_id"],
            GlobalPostgreSQLBackupRun.status == "validated",
            GlobalPostgreSQLBackupRun.verified.is_(True),
        )
        .order_by(GlobalPostgreSQLBackupRun.scheduled_day.desc())
        .limit(1)
    )
    if operation.status != "running" or backup_id is None:
        raise ValueError("selective_receipt_state_invalid")
    changed = db.execute(
        update(GlobalPostgreSQLBackupOperation)
        .where(
            GlobalPostgreSQLBackupOperation.id == operation_id,
            GlobalPostgreSQLBackupOperation.status == "running",
            GlobalPostgreSQLBackupOperation.restore_receipt_sha256.is_(None),
        )
        .values(
            status="validated",
            backup_run_id=backup_id,
            finished_at=now(),
            updated_at=now(),
            restore_receipt_json=canonical,
            restore_receipt_sha256=digest,
        )
    )
    if changed.rowcount != 1:
        raise ValueError("selective_receipt_conflict")
    return True
