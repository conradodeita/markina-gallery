"""Callback OIDC fixo para recibos sanitizados de restore isolado."""

from __future__ import annotations

import base64
import hashlib
import json
import re
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.auth import (
    GlobalPostgreSQLBackupOperation,
    GlobalPostgreSQLBackupRun,
    SessionLocal,
    now,
)

OIDC_ISSUER = "https://token.actions.githubusercontent.com"
OIDC_JWKS_URL = f"{OIDC_ISSUER}/.well-known/jwks"
OIDC_AUDIENCE = "pick-your-pic:global-postgresql-backup-restore"
GITHUB_REPOSITORY = "conradodeita/markina-gallery"
GITHUB_WORKFLOW = ".github/workflows/production-app-compose-bridge-install.yml"
GITHUB_WORKFLOW_REF = f"{GITHUB_REPOSITORY}/{GITHUB_WORKFLOW}@refs/heads/main"
CALLBACK_PATH = "/global-postgresql-backup/restore-callback"
HEADERS = {"Cache-Control": "private, no-store, max-age=0"}
MAX_TOKEN_BYTES = 8192
MAX_BODY_BYTES = 32768
MAX_CLOCK_SKEW_SECONDS = 30
MAX_TOKEN_AGE_SECONDS = 600
SAFE_CODE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
SAFE_SCHEMA_HEAD = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
SAFE_TIMESTAMP = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z$")
HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
POSITIVE_ID = re.compile(r"^[1-9][0-9]{0,19}$")
POSITIVE_ATTEMPT = re.compile(r"^[1-9][0-9]{0,3}$")
TARGET_ID = re.compile(r"^pyp-global-pg-restore-[1-9][0-9]{0,19}-[1-9][0-9]{0,3}$")
RECEIPT_FIELDS = frozenset({
    "run_id", "attempt", "sha", "status", "error_code", "snapshot_id",
    "snapshot_created_at_utc", "archive_sha256", "archive_size_bytes", "target_identity",
    "started_at_utc", "completed_at_utc", "duration_ms", "postgres_version", "schema_head", "cleanup",
})
STRING_FIELDS = (
    "run_id", "attempt", "sha", "status", "error_code", "snapshot_id",
    "snapshot_created_at_utc", "archive_sha256", "target_identity", "started_at_utc",
    "completed_at_utc", "postgres_version", "schema_head", "cleanup",
)

router = APIRouter(
    prefix="/admin/platform/console",
)


class OIDCInvalid(ValueError):
    """Token assinado que não representa a execução autorizada."""


class OIDCUnavailable(RuntimeError):
    """A chave pública oficial não pôde ser obtida/verificada."""


def _b64url_decode(value: str) -> bytes:
    if not value or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ValueError("invalid base64url")
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _json_object(value: bytes) -> dict[str, Any]:
    def unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, item in pairs:
            if key in result:
                raise ValueError("duplicate JSON field")
            result[key] = item
        return result

    decoded = json.loads(value, object_pairs_hook=unique_pairs)
    if not isinstance(decoded, dict):
        raise TypeError("JSON object required")
    return decoded


def _fetch_jwks() -> Mapping[str, Any]:
    try:
        with httpx.Client(timeout=5.0, follow_redirects=False) as client:
            response = client.get(OIDC_JWKS_URL, headers={"Accept": "application/json"})
        if response.status_code != 200:
            raise OIDCUnavailable
        payload = response.json()
    except OIDCUnavailable:
        raise
    except (httpx.HTTPError, ValueError, TypeError):
        raise OIDCUnavailable from None
    if not isinstance(payload, dict) or not isinstance(payload.get("keys"), list):
        raise OIDCUnavailable
    return payload


def _rsa_key_from_jwks(jwks: Mapping[str, Any], kid: str) -> rsa.RSAPublicKey:
    keys = jwks.get("keys")
    if not isinstance(keys, list):
        raise OIDCUnavailable
    matches = [key for key in keys if isinstance(key, dict) and key.get("kid") == kid]
    if len(matches) != 1:
        raise OIDCInvalid
    jwk = matches[0]
    if jwk.get("kty") != "RSA" or jwk.get("use", "sig") != "sig" or jwk.get("alg", "RS256") != "RS256":
        raise OIDCInvalid
    try:
        n = int.from_bytes(_b64url_decode(jwk["n"]), "big")
        e = int.from_bytes(_b64url_decode(jwk["e"]), "big")
        public_key = rsa.RSAPublicNumbers(e=e, n=n).public_key()
    except (KeyError, TypeError, ValueError):
        raise OIDCInvalid from None
    if public_key.key_size < 2048:
        raise OIDCInvalid
    return public_key


def _verify_oidc_token(
    token: str,
    *,
    instant: datetime,
    jwks_loader: Callable[[], Mapping[str, Any]] | None = None,
    selective: bool = False,
) -> dict[str, Any]:
    if len(token.encode("utf-8")) > MAX_TOKEN_BYTES:
        raise OIDCInvalid
    parts = token.split(".")
    if len(parts) != 3:
        raise OIDCInvalid
    try:
        header = _json_object(_b64url_decode(parts[0]))
        claims = _json_object(_b64url_decode(parts[1]))
        signature = _b64url_decode(parts[2])
    except (UnicodeDecodeError, TypeError, ValueError, json.JSONDecodeError):
        raise OIDCInvalid from None
    kid = header.get("kid")
    if (
        header.get("alg") != "RS256"
        or not isinstance(kid, str)
        or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", kid)
        or "crit" in header
    ):
        raise OIDCInvalid
    jwks = (jwks_loader or _fetch_jwks)()
    public_key = _rsa_key_from_jwks(jwks, kid)
    try:
        public_key.verify(
            signature,
            f"{parts[0]}.{parts[1]}".encode("ascii"),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
    except (InvalidSignature, ValueError):
        raise OIDCInvalid from None

    if instant.tzinfo is None or instant.utcoffset() is None:
        raise OIDCInvalid
    current = instant.timestamp()
    exp, issued, not_before = claims.get("exp"), claims.get("iat"), claims.get("nbf")
    if any(type(value) is not int for value in (exp, issued, not_before)):
        raise OIDCInvalid
    if (
        exp < current - MAX_CLOCK_SKEW_SECONDS
        or issued > current + MAX_CLOCK_SKEW_SECONDS
        or issued < current - MAX_TOKEN_AGE_SECONDS
        or not_before > current + MAX_CLOCK_SKEW_SECONDS
    ):
        raise OIDCInvalid
    expected = {
        "iss": OIDC_ISSUER,
        "aud": (
            "pick-your-pic:tenant-postgresql-recovery" if selective else OIDC_AUDIENCE
        ),
        "repository": GITHUB_REPOSITORY,
        "event_name": "workflow_dispatch",
        "ref": "refs/heads/main",
        "workflow_ref": (
            f"{GITHUB_REPOSITORY}/.github/workflows/production-tenant-postgresql-recovery.yml@refs/heads/main"
            if selective else GITHUB_WORKFLOW_REF
        ),
        "environment": "production",
    }
    if any(claims.get(key) != value for key, value in expected.items()):
        raise OIDCInvalid
    if not isinstance(claims.get("workflow_sha"), str) or not HEX40.fullmatch(claims["workflow_sha"]):
        raise OIDCInvalid
    run_id, attempt = claims.get("run_id"), claims.get("run_attempt")
    if (
        not isinstance(run_id, str)
        or not POSITIVE_ID.fullmatch(run_id)
        or int(run_id) > 9_223_372_036_854_775_807
        or not isinstance(attempt, str)
        or not POSITIVE_ATTEMPT.fullmatch(attempt)
        or int(attempt) != 1
    ):
        raise OIDCInvalid
    return claims


def _valid_timestamp(value: str) -> bool:
    if not SAFE_TIMESTAMP.fullmatch(value):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=UTC)
    except ValueError:
        return False
    return True


def _canonical_receipt(value: Any) -> str:
    if not isinstance(value, dict) or set(value) != RECEIPT_FIELDS:
        raise ValueError("receipt fields")
    if any(not isinstance(value.get(field), str) for field in STRING_FIELDS):
        raise ValueError("receipt string fields")
    if type(value.get("archive_size_bytes")) is not int or value["archive_size_bytes"] < 0:
        raise ValueError("receipt archive size")
    if type(value.get("duration_ms")) is not int or value["duration_ms"] < 0:
        raise ValueError("receipt duration")
    if (
        not POSITIVE_ID.fullmatch(value["run_id"])
        or int(value["run_id"]) > 9_223_372_036_854_775_807
        or not POSITIVE_ATTEMPT.fullmatch(value["attempt"])
        or not HEX40.fullmatch(value["sha"])
        or value["status"] not in {"validated", "failed", "unknown", "cleanup_verified", "cleanup_unverified"}
        or (value["error_code"] and not SAFE_CODE.fullmatch(value["error_code"]))
        or value["cleanup"] not in {"verified", "unverified"}
        or (value["postgres_version"] and not re.fullmatch(r"[0-9]+(?:\.[0-9]+){0,2}", value["postgres_version"]))
        or (value["schema_head"] and not SAFE_SCHEMA_HEAD.fullmatch(value["schema_head"]))
        or not _valid_timestamp(value["started_at_utc"])
        or not _valid_timestamp(value["completed_at_utc"])
    ):
        raise ValueError("receipt format")
    has_snapshot = bool(value["snapshot_id"])
    if has_snapshot:
        if (
            not re.fullmatch(r"[0-9a-f]{8,64}", value["snapshot_id"])
            or not _valid_timestamp(value["snapshot_created_at_utc"])
            or not HEX64.fullmatch(value["archive_sha256"])
            or value["archive_size_bytes"] <= 0
        ):
            raise ValueError("receipt snapshot")
    elif value["snapshot_created_at_utc"] or value["archive_sha256"] or value["archive_size_bytes"] != 0:
        raise ValueError("receipt empty snapshot")
    expected_target = f"pyp-global-pg-restore-{value['run_id']}-{value['attempt']}"
    if value["target_identity"] and value["target_identity"] != expected_target:
        raise ValueError("receipt target")
    if value["status"] == "validated" and (
        value["error_code"]
        or value["cleanup"] != "verified"
        or not value["postgres_version"]
        or not value["schema_head"]
        or not has_snapshot
        or value["target_identity"] != expected_target
    ):
        raise ValueError("receipt success incomplete")
    if (
        (value["status"] == "cleanup_verified" and value["cleanup"] != "verified")
        or (value["status"] == "cleanup_unverified" and value["cleanup"] != "unverified")
    ):
        raise ValueError("receipt cleanup status")
    if value["status"] in {"cleanup_verified", "cleanup_unverified"} and (
        has_snapshot
        or value["target_identity"] != expected_target
        or value["postgres_version"]
        or value["schema_head"]
    ):
        raise ValueError("receipt cleanup shape")
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _strict_body(raw: bytes) -> dict[str, Any]:
    try:
        return _json_object(raw)
    except (UnicodeDecodeError, ValueError, json.JSONDecodeError):
        raise ValueError("receipt JSON") from None


def _terminalize_unknown(operation: GlobalPostgreSQLBackupOperation, code: str, instant: datetime) -> None:
    operation.status = "unknown"
    operation.error_code = code
    operation.finished_at = instant
    operation.updated_at = instant


def _latest_validated_run(db) -> GlobalPostgreSQLBackupRun | None:
    return db.scalar(
        select(GlobalPostgreSQLBackupRun)
        .where(
            GlobalPostgreSQLBackupRun.status == "validated",
            GlobalPostgreSQLBackupRun.verified.is_(True),
            GlobalPostgreSQLBackupRun.snapshot_id.is_not(None),
        )
        .order_by(
            GlobalPostgreSQLBackupRun.scheduled_day.desc(),
            GlobalPostgreSQLBackupRun.finished_at.desc(),
            GlobalPostgreSQLBackupRun.id.desc(),
        )
        .limit(1)
    )


@router.post(CALLBACK_PATH, status_code=202)
async def receive_global_postgresql_restore_callback(request: Request, response: Response):
    response.headers.update(HEADERS)
    body_parts: list[bytes] = []
    body_size = 0
    async for chunk in request.stream():
        body_size += len(chunk)
        if body_size > MAX_BODY_BYTES:
            raise HTTPException(413, "Solicitação excede o limite.", headers=HEADERS)
        body_parts.append(chunk)
    raw_body = b"".join(body_parts)

    authorization = request.headers.get("authorization", "")
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Identidade do workflow inválida.", headers={**HEADERS, "WWW-Authenticate": "Bearer"})
    token = authorization[7:]
    if not token or len(token.encode("utf-8")) > MAX_TOKEN_BYTES:
        raise HTTPException(401, "Identidade do workflow inválida.", headers=HEADERS)
    try:
        claims = _verify_oidc_token(token, instant=now())
    except OIDCUnavailable:
        raise HTTPException(503, "Verificação do workflow temporariamente indisponível.", headers=HEADERS) from None
    except OIDCInvalid:
        raise HTTPException(401, "Identidade do workflow inválida.", headers=HEADERS) from None

    try:
        receipt_object = _strict_body(raw_body)
        canonical = _canonical_receipt(receipt_object)
    except (ValueError, TypeError):
        canonical = None
        receipt_object = None

    digest_input = canonical.encode("utf-8") if canonical is not None else raw_body
    digest = hashlib.sha256(digest_input).hexdigest()
    instant = now()
    try:
        with SessionLocal() as db:
            operation = db.scalar(
                select(GlobalPostgreSQLBackupOperation)
                .where(
                    GlobalPostgreSQLBackupOperation.action == "prepare_restore",
                    GlobalPostgreSQLBackupOperation.selective_tenant_id.is_(None),
                    GlobalPostgreSQLBackupOperation.workflow_run_id == int(claims["run_id"]),
                    GlobalPostgreSQLBackupOperation.workflow_run_attempt == int(claims["run_attempt"]),
                )
                .with_for_update()
            )
            if operation is None:
                raise HTTPException(404, "Operação vinculada não encontrada.", headers=HEADERS)

            if operation.restore_receipt_sha256 is not None:
                stored_json = operation.restore_receipt_json
                if (
                    stored_json is None
                    or hashlib.sha256(stored_json.encode("utf-8")).hexdigest()
                    != operation.restore_receipt_sha256
                ):
                    _terminalize_unknown(operation, "restore_callback_receipt_invalid", instant)
                    operation.backup_run_id = None
                    db.commit()
                    return {"accepted": False, "status": "unknown", "replayed": False}
                if (
                    digest == operation.restore_receipt_sha256
                    and canonical == operation.restore_receipt_json
                    and operation.error_code != "restore_callback_conflict"
                ):
                    return {"accepted": True, "status": operation.status, "replayed": True}
                _terminalize_unknown(operation, "restore_callback_conflict", instant)
                operation.backup_run_id = None
                db.commit()
                raise HTTPException(409, "Recibo conflitante; resultado mantido como incerto.", headers=HEADERS)

            if operation.status not in {"running", "unknown"} or operation.error_code in {
                "restore_callback_receipt_invalid", "restore_callback_conflict",
            }:
                raise HTTPException(409, "Operação não aceita novo recibo.", headers=HEADERS)

            if canonical is None or receipt_object is None:
                _terminalize_unknown(operation, "restore_callback_receipt_invalid", instant)
                db.commit()
                return {"accepted": False, "status": "unknown", "replayed": False}

            if (
                receipt_object["run_id"] != claims["run_id"]
                or receipt_object["attempt"] != claims["run_attempt"]
                or receipt_object["sha"] != claims["workflow_sha"]
            ):
                _terminalize_unknown(operation, "restore_callback_receipt_invalid", instant)
                db.commit()
                return {"accepted": False, "status": "unknown", "replayed": False}

            operation.restore_receipt_json = canonical
            operation.restore_receipt_sha256 = digest
            operation.updated_at = instant
            if receipt_object["cleanup"] != "verified":
                _terminalize_unknown(operation, "restore_cleanup_unverified", instant)
            elif receipt_object["status"] == "validated":
                latest = _latest_validated_run(db)
                if latest is None or latest.snapshot_id != receipt_object["snapshot_id"]:
                    _terminalize_unknown(operation, "restore_snapshot_not_latest", instant)
                else:
                    operation.status = "validated"
                    operation.error_code = None
                    operation.backup_run_id = latest.id
                    operation.finished_at = instant
            elif receipt_object["status"] == "failed":
                operation.status = "failed"
                operation.error_code = "restore_execution_failed"
                operation.finished_at = instant
            else:
                _terminalize_unknown(operation, "restore_result_unknown", instant)
            db.commit()
            return {"accepted": True, "status": operation.status, "replayed": False}
    except HTTPException:
        raise
    except SQLAlchemyError:
        raise HTTPException(503, "Ledger de restore temporariamente indisponível.", headers=HEADERS) from None

@router.post("/tenant-postgresql-recovery/receipt", status_code=202)
async def receive_selective_restore_receipt(request: Request, response: Response):
    from app.global_postgresql_backup_operations import operation_payload
    from app.global_postgresql_selective_receipt import persist_selective_receipt

    response.headers.update(HEADERS)
    authorization = request.headers.get("authorization", "")
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Identidade do workflow inválida.", headers=HEADERS)
    try:
        claims = _verify_oidc_token(authorization[7:], instant=now(), selective=True)
    except OIDCUnavailable:
        raise HTTPException(503, "Verificação temporariamente indisponível.", headers=HEADERS) from None
    except OIDCInvalid:
        raise HTTPException(401, "Identidade do workflow inválida.", headers=HEADERS) from None
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_BODY_BYTES:
            raise HTTPException(413, "Solicitação excede o limite.", headers=HEADERS)
        raw.extend(chunk)
    try:
        receipt = _strict_body(bytes(raw))
    except (ValueError, TypeError):
        receipt = None
    try:
        with SessionLocal() as db:
            operation = db.scalar(select(GlobalPostgreSQLBackupOperation).where(
                GlobalPostgreSQLBackupOperation.selective_tenant_id.is_not(None),
                GlobalPostgreSQLBackupOperation.selective_workflow_sha == claims["workflow_sha"],
                GlobalPostgreSQLBackupOperation.workflow_run_id == int(claims["run_id"]),
                GlobalPostgreSQLBackupOperation.workflow_run_attempt == int(claims["run_attempt"]),
                GlobalPostgreSQLBackupOperation.action == "prepare_restore",
            ).with_for_update())
            if operation is None:
                raise HTTPException(404, "Operação vinculada não encontrada.", headers=HEADERS)
            if receipt == {"outcome": "unknown"}:
                if operation_payload(operation)["status"] == "validated":
                    return {"accepted": True, "replayed": True}
                replayed = operation.status == "unknown"
                operation.backup_run_id = None
                _terminalize_unknown(operation, "restore_result_unknown", now())
                db.commit()
                return {"accepted": True, "replayed": replayed}
            try:
                replayed = not persist_selective_receipt(
                    db, receipt, run_id=int(claims["run_id"]),
                    attempt=int(claims["run_attempt"]), sha=claims["workflow_sha"],
                )
            except (ValueError, TypeError):
                operation.backup_run_id = None
                code = (
                    "restore_callback_conflict" if operation.restore_receipt_sha256 is not None
                    else "restore_callback_receipt_invalid"
                )
                _terminalize_unknown(operation, code, now())
                db.commit()
                raise HTTPException(409, "Recibo seletivo incompatível com a operação.", headers=HEADERS) from None
            db.commit()
    except SQLAlchemyError:
        raise HTTPException(503, "Ledger temporariamente indisponível.", headers=HEADERS) from None
    return {"accepted": True, "replayed": replayed}
