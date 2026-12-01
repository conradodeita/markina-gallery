"""Serialização allowlisted das ações manuais de backup PostgreSQL global."""

import hashlib
import json

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.auth import GlobalPostgreSQLBackupOperation
from app.global_postgresql_backup_callback import _canonical_receipt


def _restore_receipt_payload(
    operation: GlobalPostgreSQLBackupOperation,
) -> dict[str, object] | None:
    if operation.action != "prepare_restore":
        return None
    raw = operation.restore_receipt_json
    digest = operation.restore_receipt_sha256
    if not isinstance(raw, str) or not isinstance(digest, str):
        return None
    try:
        receipt = json.loads(raw)
        canonical = _canonical_receipt(receipt)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    if canonical != raw or hashlib.sha256(canonical.encode("utf-8")).hexdigest() != digest:
        return None
    linked_run_id = operation.workflow_run_id
    linked_attempt = operation.workflow_run_attempt
    if (
        type(linked_run_id) is not int
        or linked_run_id <= 0
        or type(linked_attempt) is not int
        or linked_attempt <= 0
        or receipt["run_id"] != str(linked_run_id)
        or receipt["attempt"] != str(linked_attempt)
    ):
        return None
    return {
        "run_id": receipt["run_id"],
        "attempt": receipt["attempt"],
        "sha": receipt["sha"],
        "status": receipt["status"],
        "error_code": receipt["error_code"],
        "snapshot_id": receipt["snapshot_id"],
        "snapshot_created_at_utc": receipt["snapshot_created_at_utc"],
        "archive_sha256": receipt["archive_sha256"],
        "archive_size_bytes": receipt["archive_size_bytes"],
        "target_identity": receipt["target_identity"],
        "started_at_utc": receipt["started_at_utc"],
        "completed_at_utc": receipt["completed_at_utc"],
        "duration_ms": receipt["duration_ms"],
        "postgres_version": receipt["postgres_version"],
        "schema_head": receipt["schema_head"],
        "cleanup": receipt["cleanup"],
    }


def _restore_operation_is_validated(
    operation: GlobalPostgreSQLBackupOperation,
    receipt: dict[str, object] | None,
) -> bool:
    return (
        operation.action == "prepare_restore"
        and operation.status == "validated"
        and operation.error_code is None
        and operation.backup_run_id is not None
        and isinstance(receipt, dict)
        and receipt.get("status") == "validated"
        and receipt.get("cleanup") == "verified"
        and receipt.get("error_code") == ""
    )


def _selective_receipt_payload(operation: GlobalPostgreSQLBackupOperation) -> dict | None:
    from app.global_postgresql_selective_receipt import canonical_selective_receipt

    if operation.selective_tenant_id is None:
        return None
    try:
        receipt = json.loads(operation.restore_receipt_json)
        canonical = canonical_selective_receipt(
            receipt,
            run_id=operation.workflow_run_id,
            attempt=operation.workflow_run_attempt,
            sha=operation.selective_workflow_sha,
        )
        if (
            canonical != operation.restore_receipt_json
            or hashlib.sha256(canonical.encode()).hexdigest() != operation.restore_receipt_sha256
            or receipt["operation_id"] != str(operation.id)
            or receipt["snapshot_id"] != operation.selective_snapshot_id
        ):
            return None
        return receipt
    except (TypeError, ValueError):
        return None


def operation_payload(operation: GlobalPostgreSQLBackupOperation) -> dict[str, object]:
    """Expõe somente o estado mínimo persistido, sem payload operacional livre."""
    restore_receipt = _restore_receipt_payload(operation)
    selective_receipt = _selective_receipt_payload(operation)
    status = operation.status
    error_code = operation.error_code
    if (
        operation.action == "prepare_restore"
        and status == "validated"
        and not (
            _restore_operation_is_validated(operation, restore_receipt)
            or (
                selective_receipt is not None
                and operation.error_code is None
                and operation.backup_run_id is not None
            )
        )
    ):
        status = "unknown"
        error_code = "restore_receipt_not_validated"
    return {
        "id": str(operation.id),
        "action": operation.action,
        "status": status,
        "previous_operation_id": (
            str(operation.previous_operation_id) if operation.previous_operation_id else None
        ),
        "backup_run_id": str(operation.backup_run_id) if operation.backup_run_id else None,
        "error_code": error_code,
        "requested_at": operation.created_at.isoformat(),
        "started_at": operation.started_at.isoformat() if operation.started_at else None,
        "finished_at": operation.finished_at.isoformat() if operation.finished_at else None,
        "restore_receipt": restore_receipt,
        "selective_restore_receipt": selective_receipt,
    }


def global_postgresql_restore_source(db, *, observed_at) -> dict[str, object]:
    """Project only a digest-verified local restore receipt into source status."""
    base: dict[str, object] = {
        "key": "postgres_restore",
        "state": "unknown",
        "availability": "unknown",
        "source": None,
        "scope": "platform_owner",
        "observed_at": None,
        "latest_run_status": None,
        "reason": "restore_receipt_not_available",
    }
    try:
        operation = db.scalar(
            select(GlobalPostgreSQLBackupOperation)
            .where(
                GlobalPostgreSQLBackupOperation.action == "prepare_restore",
                GlobalPostgreSQLBackupOperation.selective_tenant_id.is_(None),
            )
            .order_by(
                GlobalPostgreSQLBackupOperation.created_at.desc(),
                GlobalPostgreSQLBackupOperation.id.desc(),
            )
            .limit(1)
        )
    except SQLAlchemyError:
        base.update(
            {
                "state": "unavailable",
                "availability": "unavailable",
                "reason": "local_ledger_unavailable",
            }
        )
        return base
    if operation is None:
        return base

    payload = operation_payload(operation)
    receipt = payload["restore_receipt"]
    validated = _restore_operation_is_validated(operation, receipt)
    projected_status = payload["status"]
    known_status = (
        projected_status
        if projected_status
        in {
            "requested",
            "running",
            "failed",
            "unknown",
            "unavailable",
        }
        else "unknown"
    )
    base.update(
        {
            "state": "validated" if validated else known_status,
            "availability": "validated" if validated else known_status,
            "source": (
                "application_database.global_postgresql_backup_operation"
                if isinstance(receipt, dict)
                else None
            ),
            "observed_at": operation.updated_at or observed_at,
            "latest_run_status": projected_status,
            "reason": None if validated else "restore_receipt_not_validated",
        }
    )
    if validated and isinstance(receipt, dict):
        base.update(
            {
                "last_validated_at": receipt["completed_at_utc"],
                "snapshot_id": receipt["snapshot_id"],
                "snapshot_created_at_utc": receipt["snapshot_created_at_utc"],
                "archive_sha256": receipt["archive_sha256"],
                "archive_size_bytes": receipt["archive_size_bytes"],
                "duration_ms": receipt["duration_ms"],
                "schema_head": receipt["schema_head"],
                "target_identity": receipt["target_identity"],
                "workflow_run_id": receipt["run_id"],
                "workflow_run_attempt": receipt["attempt"],
                "cleanup": receipt["cleanup"],
            }
        )
    return base
