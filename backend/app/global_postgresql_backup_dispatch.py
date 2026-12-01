"""Despacho fixo do restore isolado por GitHub App, sem expor credenciais."""

from __future__ import annotations

import base64
import json
import os
import re
import stat
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import UUID

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

GITHUB_API_ROOT = "https://api.github.com"
GITHUB_API_VERSION = "2026-03-10"
GITHUB_REPOSITORY = "conradodeita/markina-gallery"
GITHUB_WORKFLOW = ".github/workflows/production-app-compose-bridge-install.yml"
GITHUB_WORKFLOW_REF = "main"
GITHUB_SELECTIVE_WORKFLOW = "production-tenant-postgresql-recovery.yml"
GITHUB_RESTORE_OPERATION = "global-postgresql-restore"
GITHUB_APP_PRIVATE_KEY_FILE = Path(
    "/run/secrets/global-postgresql-backup-github-app.pem"
)
APP_ID_ENV = "GLOBAL_POSTGRESQL_BACKUP_GITHUB_APP_ID"
INSTALLATION_ID_ENV = "GLOBAL_POSTGRESQL_BACKUP_GITHUB_INSTALLATION_ID"
_POSITIVE_ID = re.compile(r"^[1-9][0-9]{0,19}$")
_MAX_PRIVATE_KEY_BYTES = 16 * 1024
UTC = timezone.utc  # noqa: UP017 -- o runtime operacional ainda suporta Python 3.10.


DispatchOutcome = Literal["unavailable", "failed", "unknown"]


class GitHubAppDispatchError(RuntimeError):
    """Resultado sanitizado; nunca inclui resposta, token ou exceção HTTP."""

    def __init__(self, outcome: DispatchOutcome, error_code: str) -> None:
        self.outcome = outcome
        self.error_code = error_code
        super().__init__(error_code)


@dataclass(frozen=True)
class GitHubAppDispatchConfig:
    app_id: str
    installation_id: str
    private_key: rsa.RSAPrivateKey = field(repr=False, compare=False)


@dataclass(frozen=True)
class GitHubWorkflowRun:
    workflow_run_id: int
    workflow_run_attempt: int = 1


def _unavailable() -> GitHubAppDispatchError:
    return GitHubAppDispatchError("unavailable", "github_app_unavailable")


def load_github_app_dispatch_config(
    environ: Mapping[str, str] | None = None,
    *,
    private_key_file: Path = GITHUB_APP_PRIVATE_KEY_FILE,
    require_root_owner: bool = True,
) -> GitHubAppDispatchConfig:
    """Load the fixed server configuration; test-only path injection stays local."""
    values = os.environ if environ is None else environ
    app_id = values.get(APP_ID_ENV, "")
    installation_id = values.get(INSTALLATION_ID_ENV, "")
    if not _POSITIVE_ID.fullmatch(app_id) or not _POSITIVE_ID.fullmatch(installation_id):
        raise _unavailable()

    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(private_key_file, flags)
        try:
            details = os.fstat(descriptor)
            if not stat.S_ISREG(details.st_mode) or details.st_mode & 0o077:
                raise _unavailable()
            if require_root_owner and os.name == "posix" and details.st_uid != 0:
                raise _unavailable()
            if details.st_size <= 0 or details.st_size > _MAX_PRIVATE_KEY_BYTES:
                raise _unavailable()
            private_key_bytes = os.read(descriptor, _MAX_PRIVATE_KEY_BYTES + 1)
        finally:
            os.close(descriptor)
        if len(private_key_bytes) > _MAX_PRIVATE_KEY_BYTES:
            raise _unavailable()
        private_key = serialization.load_pem_private_key(private_key_bytes, password=None)
    except GitHubAppDispatchError:
        raise
    except (OSError, ValueError, TypeError):
        raise _unavailable() from None

    if not isinstance(private_key, rsa.RSAPrivateKey) or private_key.key_size < 2048:
        raise _unavailable()
    return GitHubAppDispatchConfig(app_id, installation_id, private_key)


def _base64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _app_jwt(config: GitHubAppDispatchConfig, *, instant: datetime) -> str:
    issued_at = int(instant.timestamp())
    header = _base64url(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode())
    claims = _base64url(json.dumps(
        {"iat": issued_at - 60, "exp": issued_at + 540, "iss": config.app_id},
        separators=(",", ":"),
    ).encode())
    signing_input = f"{header}.{claims}".encode("ascii")
    signature = config.private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{header}.{claims}.{_base64url(signature)}"


def _headers(token: str) -> dict[str, str]:
    return {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": GITHUB_API_VERSION,
    }


def _installation_token_is_scoped(payload: object, *, instant: datetime) -> str | None:
    if not isinstance(payload, dict):
        return None
    token = payload.get("token")
    expires_at = payload.get("expires_at")
    permissions = payload.get("permissions")
    repositories = payload.get("repositories")
    if not isinstance(token, str) or not token or not isinstance(permissions, dict):
        return None
    if not isinstance(expires_at, str):
        return None
    try:
        normalized_expiry = (
            f"{expires_at[:-1]}+00:00" if expires_at.endswith("Z") else expires_at
        )
        expiry = datetime.fromisoformat(normalized_expiry)
    except ValueError:
        return None
    if expiry.tzinfo is None:
        return None
    lifetime_seconds = (expiry.astimezone(UTC) - instant.astimezone(UTC)).total_seconds()
    if not 0 < lifetime_seconds <= 3630:
        return None
    if permissions.get("actions") != "write":
        return None
    if any(name not in {"actions", "metadata"} for name in permissions):
        return None
    if permissions.get("metadata", "read") != "read":
        return None
    if not isinstance(repositories, list) or len(repositories) != 1:
        return None
    repository = repositories[0]
    if not isinstance(repository, dict) or repository.get("full_name") != GITHUB_REPOSITORY:
        return None
    return token


def _json_object(response: httpx.Response) -> dict[str, object] | None:
    try:
        value = response.json()
    except (ValueError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def dispatch_global_postgresql_backup_restore(
    operation_id: UUID,
    *,
    expected_selective_sha: str | None = None,
    config_loader: Callable[[], GitHubAppDispatchConfig] = load_github_app_dispatch_config,
    client_factory: Callable[..., httpx.Client] = httpx.Client,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> GitHubWorkflowRun:
    """Dispatch only the fixed restore workflow and return its first run identity."""
    if not isinstance(operation_id, UUID):
        raise TypeError("A persisted operation UUID is required")
    if expected_selective_sha is not None and not re.fullmatch(r"[0-9a-f]{40}", expected_selective_sha):
        raise _unavailable()
    workflow = GITHUB_SELECTIVE_WORKFLOW if expected_selective_sha is not None else GITHUB_WORKFLOW
    inputs = {"operation_id": str(operation_id)}
    if expected_selective_sha is None:
        inputs["operation"] = GITHUB_RESTORE_OPERATION
    try:
        config = config_loader()
    except GitHubAppDispatchError:
        raise
    except Exception:  # noqa: BLE001 - configuration failures are deliberately opaque
        raise _unavailable() from None

    if (
        not isinstance(config, GitHubAppDispatchConfig)
        or not _POSITIVE_ID.fullmatch(config.app_id)
        or not _POSITIVE_ID.fullmatch(config.installation_id)
        or not isinstance(config.private_key, rsa.RSAPrivateKey)
        or config.private_key.key_size < 2048
    ):
        raise _unavailable()

    instant = clock()
    if instant.tzinfo is None:
        raise _unavailable()
    try:
        app_jwt = _app_jwt(config, instant=instant.astimezone(UTC))
    except Exception:  # noqa: BLE001 - key/signing details are deliberately opaque
        raise _unavailable() from None
    token_url = (
        f"{GITHUB_API_ROOT}/app/installations/{config.installation_id}/access_tokens"
    )
    dispatch_url = (
        f"{GITHUB_API_ROOT}/repos/{GITHUB_REPOSITORY}/actions/workflows/"
        f"{workflow}/dispatches"
    )
    try:
        with client_factory(
            timeout=httpx.Timeout(connect=3.0, read=10.0, write=10.0, pool=3.0),
            follow_redirects=False,
            trust_env=False,
        ) as client:
            try:
                token_response = client.post(
                    token_url,
                    headers=_headers(app_jwt),
                    json={
                        "repositories": ["markina-gallery"],
                        "permissions": {"actions": "write"},
                    },
                )
            except httpx.RequestError:
                raise GitHubAppDispatchError("failed", "github_app_auth_failed") from None
            token_payload = _json_object(token_response)
            token = _installation_token_is_scoped(token_payload, instant=instant)
            if token_response.status_code != 201 or token is None:
                raise GitHubAppDispatchError("failed", "github_app_auth_failed")

            try:
                dispatch_response = client.post(
                    dispatch_url,
                    headers=_headers(token),
                    json={"ref": GITHUB_WORKFLOW_REF, "inputs": inputs},
                )
            except httpx.RequestError:
                raise GitHubAppDispatchError("unknown", "github_dispatch_unknown") from None

            if 400 <= dispatch_response.status_code < 500 and dispatch_response.status_code not in {408, 425}:
                raise GitHubAppDispatchError("failed", "github_dispatch_rejected")
            if dispatch_response.status_code != 200:
                raise GitHubAppDispatchError("unknown", "github_dispatch_unknown")
            dispatch_payload = _json_object(dispatch_response)
            run_id = dispatch_payload.get("workflow_run_id") if dispatch_payload else None
            if isinstance(run_id, bool) or not isinstance(run_id, int) or run_id <= 0:
                raise GitHubAppDispatchError("unknown", "github_dispatch_unknown")
            if expected_selective_sha is not None:
                observed = client.get(
                    f"{GITHUB_API_ROOT}/repos/{GITHUB_REPOSITORY}/actions/runs/{run_id}",
                    headers=_headers(token),
                )
                detail = _json_object(observed)
                repository = detail.get("repository") if detail else None
                if (
                    observed.status_code != 200
                    or detail is None
                    or detail.get("id") != run_id
                    or type(detail.get("run_attempt")) is not int
                    or detail["run_attempt"] != 1
                    or detail.get("event") != "workflow_dispatch"
                    or detail.get("head_branch") != GITHUB_WORKFLOW_REF
                    or detail.get("head_sha") != expected_selective_sha
                    or detail.get("path") != f".github/workflows/{GITHUB_SELECTIVE_WORKFLOW}"
                    or not isinstance(repository, dict)
                    or repository.get("full_name") != GITHUB_REPOSITORY
                ):
                    raise GitHubAppDispatchError("unknown", "github_dispatch_unknown")
            return GitHubWorkflowRun(workflow_run_id=run_id, workflow_run_attempt=1)
    except GitHubAppDispatchError:
        raise
    except Exception:  # noqa: BLE001 - no network/library details leave the dispatcher
        raise GitHubAppDispatchError("unknown", "github_dispatch_unknown") from None
