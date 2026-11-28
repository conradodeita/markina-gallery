"""Serialização allowlisted das ações manuais de backup PostgreSQL global."""

from app.auth import GlobalPostgreSQLBackupOperation


def operation_payload(operation: GlobalPostgreSQLBackupOperation) -> dict[str, object]:
    """Expõe somente o estado mínimo persistido, sem payload operacional livre."""
    return {
        "id": str(operation.id),
        "action": operation.action,
        "status": operation.status,
        "previous_operation_id": (
            str(operation.previous_operation_id) if operation.previous_operation_id else None
        ),
        "backup_run_id": str(operation.backup_run_id) if operation.backup_run_id else None,
        "error_code": operation.error_code,
        "requested_at": operation.created_at.isoformat(),
        "started_at": operation.started_at.isoformat() if operation.started_at else None,
        "finished_at": operation.finished_at.isoformat() if operation.finished_at else None,
    }
