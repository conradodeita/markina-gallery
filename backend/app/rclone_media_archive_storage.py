"""Adapter Rclone crypt isolado para objetos de arquivo frio.

Este módulo não é registrado pelo worker. Sua configuração precisa ser injetada
explicitamente; o runtime permanece sem provider Rclone por padrão.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import math
import re
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import BinaryIO, TypeVar
from uuid import UUID

from app.media_archive_storage import ArchiveDownloadReceipt, ArchiveRemoteObject

MAX_SIDECAR_BYTES = 1024
MAX_CHUNK_BYTES = 1024 * 1024
MAX_STAT_JSON_BYTES = 64 * 1024
REMOTE_ID_PREFIX = "r1_"
_ReadResult = TypeVar("_ReadResult")

_REMOTE_ID = re.compile(r"[A-Za-z0-9_-]{1,256}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_MIME_TYPE = re.compile(r"[A-Za-z0-9!#$&^_.+-]+/[A-Za-z0-9!#$&^_.+-]+\Z")
_REMOTE_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
_ROOT_SEGMENT = re.compile(r"[A-Za-z0-9._-]{1,128}\Z")
_SIDECAR_KEYS = frozenset({
    "schema_version",
    "tenant_id",
    "provider_id",
    "object_id",
    "remote_object_id",
    "mime_type",
    "size_bytes",
    "sha256",
})


class RcloneMediaArchiveError(ValueError):
    """Erro estático do adapter, sem caminho, saída ou configuração sensível."""

    def __init__(self, message: str, *, code: str = "io") -> None:
        super().__init__(message)
        self.code = code if code in {"authorization", "conflict", "config", "io", "timeout"} else "io"


class _TransientReadError(RcloneMediaArchiveError):
    """Leitura com exit 5 e nenhum byte entregue ao caller."""


class _MissingDirectoryError(RcloneMediaArchiveError):
    """Stat não distingue arquivo ausente de diretório ausente."""


@dataclass(frozen=True)
class RcloneMediaArchiveConfig:
    """Configuração explícita e completa; não é descoberta do ambiente/processo."""

    executable: Path
    config_file: Path
    remote_name: str
    media_root: str
    tenant_id: UUID
    provider_id: UUID
    chunk_bytes: int
    max_object_bytes: int
    timeout_seconds: float
    max_read_attempts: int

    def __post_init__(self) -> None:
        if (
            not isinstance(self.executable, Path)
            or not self.executable.is_absolute()
            or not self.executable.is_file()
            or self.executable.is_symlink()
            or not isinstance(self.config_file, Path)
            or not self.config_file.is_absolute()
            or not self.config_file.is_file()
            or self.config_file.is_symlink()
            or not isinstance(self.remote_name, str)
            or not _REMOTE_NAME.fullmatch(self.remote_name)
            or not isinstance(self.media_root, str)
            or not self._valid_root(self.media_root)
            or not isinstance(self.tenant_id, UUID)
            or not isinstance(self.provider_id, UUID)
            or type(self.chunk_bytes) is not int
            or not 0 < self.chunk_bytes <= MAX_CHUNK_BYTES
            or type(self.max_object_bytes) is not int
            or self.max_object_bytes <= 0
            or isinstance(self.timeout_seconds, bool)
            or not isinstance(self.timeout_seconds, (int, float))
            or not math.isfinite(self.timeout_seconds)
            or self.timeout_seconds <= 0
            or type(self.max_read_attempts) is not int
            or self.max_read_attempts < 1
        ):
            raise RcloneMediaArchiveError("A configuração protegida do provider Rclone é inválida.", code="config")

    @staticmethod
    def _valid_root(value: str) -> bool:
        if not value or value.startswith(("/", "\\")) or "\\" in value or ":" in value:
            return False
        parts = value.split("/")
        return all(part not in {"", ".", ".."} and _ROOT_SEGMENT.fullmatch(part) for part in parts)


def encode_media_archive_remote_id(object_key: str, *, tenant_id: UUID) -> str:
    """Codifica a tupla canônica de UUIDs sem incluir provider ou dados pessoais."""

    ids = _parse_object_key(object_key, tenant_id=tenant_id)
    encoded = base64.urlsafe_b64encode(":".join(ids).encode("ascii")).decode("ascii").rstrip("=")
    remote_id = f"{REMOTE_ID_PREFIX}{encoded}"
    if not _REMOTE_ID.fullmatch(remote_id):
        raise RcloneMediaArchiveError("A chave do objeto de mídia é inválida.", code="conflict")
    return remote_id


def _parse_object_key(object_key: str, *, tenant_id: UUID) -> tuple[str, str, str, str, str]:
    if not isinstance(object_key, str) or len(object_key) != 184:
        raise RcloneMediaArchiveError("A chave do objeto de mídia é inválida.", code="conflict")
    parts = object_key.split("/")
    if len(parts) != 5:
        raise RcloneMediaArchiveError("A chave do objeto de mídia é inválida.", code="conflict")
    try:
        ids = tuple(UUID(part) for part in parts)
    except (AttributeError, ValueError):
        raise RcloneMediaArchiveError("A chave do objeto de mídia é inválida.", code="conflict") from None
    canonical = tuple(str(value) for value in ids)
    if canonical != tuple(parts):
        raise RcloneMediaArchiveError("A chave do objeto de mídia é inválida.", code="conflict")
    if ids[0] != tenant_id:
        raise RcloneMediaArchiveError("A chave não pertence ao tenant configurado.", code="authorization")
    return canonical  # type: ignore[return-value]


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise RcloneMediaArchiveError("Os metadados remotos são inválidos.", code="conflict")
        result[key] = value
    return result


class RcloneMediaArchiveStorage:
    """Implementação isolada de `MediaArchiveStorage` com comandos fixos.

    O caller deve validar binding/tenant antes de construir o adapter. A classe
    não lê variáveis `RCLONE_*`, não descobre config e nunca usa shell.
    """

    def __init__(self, *, config: RcloneMediaArchiveConfig) -> None:
        if not isinstance(config, RcloneMediaArchiveConfig):
            raise RcloneMediaArchiveError("A configuração protegida do provider Rclone é inválida.", code="config")
        self._config = config

    def upload_object(
        self,
        *,
        object_key: str,
        mime_type: str,
        size_bytes: int,
        sha256: str,
        stream: BinaryIO,
    ) -> ArchiveRemoteObject:
        logical_ids = _parse_object_key(object_key, tenant_id=self._config.tenant_id)
        if (
            not isinstance(mime_type, str)
            or not _MIME_TYPE.fullmatch(mime_type)
            or type(size_bytes) is not int
            or not 0 < size_bytes <= self._config.max_object_bytes
            or not isinstance(sha256, str)
            or not _SHA256.fullmatch(sha256)
        ):
            raise RcloneMediaArchiveError("Os dados do objeto de mídia são inválidos.", code="conflict")
        self._verify_source(stream, size_bytes=size_bytes, expected_sha256=sha256)
        remote_id = _encode_ids(logical_ids)
        media_path, sidecar_path = self._remote_paths(remote_id, logical_ids)

        # A missing parent is reported differently from a missing object by
        # crypt/local. Establish only this validated namespace before stat.
        self._capture("mkdir", media_path.rsplit("/", 1)[0], max_bytes=1024)
        media_stat = self._stat(media_path)
        sidecar_stat = self._stat(sidecar_path)
        if media_stat is not None or sidecar_stat is not None:
            if media_stat is None or sidecar_stat is None:
                raise RcloneMediaArchiveError(
                    "O objeto remoto está incompleto e precisa de reconciliação.", code="conflict",
                )
            existing = self._read_object(remote_id, logical_ids=logical_ids)
            if (
                existing is None
                or existing.size_bytes != size_bytes
                or existing.mime_type != mime_type
            ):
                raise RcloneMediaArchiveError(
                    "A chave remota já existe com metadados divergentes.", code="conflict",
                )
            self._verify_remote_content(
                media_path, expected_size=size_bytes, expected_sha256=sha256,
            )
            return existing

        self._stream_to_remote(
            "rcat", media_path, stream, expected_size=size_bytes, expected_sha256=sha256,
        )
        sidecar = self._serialize_sidecar(
            logical_ids=logical_ids,
            remote_id=remote_id,
            mime_type=mime_type,
            size_bytes=size_bytes,
            sha256=sha256,
        )
        self._stream_to_remote(
            "rcat", sidecar_path, BytesIO(sidecar),
            expected_size=len(sidecar), expected_sha256=hashlib.sha256(sidecar).hexdigest(),
        )
        saved = self._read_object(remote_id, logical_ids=logical_ids)
        if saved is None or saved.size_bytes != size_bytes or saved.mime_type != mime_type:
            raise RcloneMediaArchiveError(
                "O recibo remoto não corresponde aos metadados do objeto.", code="conflict",
            )
        return saved

    def read_object(self, *, remote_id: str) -> ArchiveRemoteObject | None:
        logical_ids = self._decode_remote_id(remote_id)
        return self._read_object(remote_id, logical_ids=logical_ids)

    def download_object(
        self,
        *,
        remote_id: str,
        destination: BinaryIO,
    ) -> ArchiveDownloadReceipt:
        logical_ids = self._decode_remote_id(remote_id)
        remote = self._read_object(remote_id, logical_ids=logical_ids)
        if remote is None:
            raise RcloneMediaArchiveError("Objeto de mídia remoto não encontrado.", code="conflict")
        media_path, _ = self._remote_paths(remote_id, logical_ids)
        sidecar = self._read_sidecar(remote_id, logical_ids)
        if sidecar is None:
            raise RcloneMediaArchiveError("Os metadados do objeto remoto não estão disponíveis.", code="conflict")
        return self._stream_from_remote(
            media_path,
            destination,
            expected_size=remote.size_bytes,
            expected_sha256=sidecar["sha256"],
        )

    def delete_object(self, *, remote_id: str) -> None:
        logical_ids = self._decode_remote_id(remote_id)
        media_path, sidecar_path = self._remote_paths(remote_id, logical_ids)
        media_stat = self._stat(media_path)
        sidecar_stat = self._stat(sidecar_path)
        if media_stat is None and sidecar_stat is None:
            return
        if media_stat is None or sidecar_stat is None:
            raise RcloneMediaArchiveError(
                "O objeto remoto está incompleto e precisa de reconciliação.", code="conflict",
            )
        self._read_object(remote_id, logical_ids=logical_ids)
        self._delete_exact(media_path)
        self._delete_exact(sidecar_path)
        if self._stat(media_path) is not None or self._stat(sidecar_path) is not None:
            raise RcloneMediaArchiveError("A exclusão remota não foi confirmada.", code="conflict")

    def _remote_paths(
        self,
        remote_id: str,
        logical_ids: tuple[str, str, str, str, str],
    ) -> tuple[str, str]:
        if logical_ids[0] != str(self._config.tenant_id):
            raise RcloneMediaArchiveError("O objeto não pertence ao tenant configurado.", code="authorization")
        prefix = "/".join((self._config.media_root, *logical_ids[:4]))
        # The full logical receipt would exceed crypt's filename limit.
        media = f"{self._config.remote_name}:{prefix}/{logical_ids[4]}.bin"
        return media, f"{media}.metadata.json"

    def _decode_remote_id(self, remote_id: str) -> tuple[str, str, str, str, str]:
        if not isinstance(remote_id, str) or not _REMOTE_ID.fullmatch(remote_id):
            raise RcloneMediaArchiveError("O identificador remoto é inválido.", code="conflict")
        if not remote_id.startswith(REMOTE_ID_PREFIX):
            raise RcloneMediaArchiveError("A versão do identificador remoto não é suportada.", code="conflict")
        encoded = remote_id[len(REMOTE_ID_PREFIX):]
        try:
            payload = base64.b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
            canonical_encoded = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
            decoded = payload.decode("ascii")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            raise RcloneMediaArchiveError("O identificador remoto é inválido.", code="conflict") from None
        if canonical_encoded != encoded:
            raise RcloneMediaArchiveError("O identificador remoto é inválido.", code="conflict")
        parts = tuple(decoded.split(":"))
        if len(parts) != 5:
            raise RcloneMediaArchiveError("O identificador remoto é inválido.", code="conflict")
        try:
            ids = tuple(UUID(part) for part in parts)
        except (AttributeError, ValueError):
            raise RcloneMediaArchiveError("O identificador remoto é inválido.", code="conflict") from None
        canonical = tuple(str(value) for value in ids)
        if canonical != parts or ids[0] != self._config.tenant_id:
            raise RcloneMediaArchiveError("O identificador remoto não pertence ao tenant configurado.", code="authorization")
        return canonical  # type: ignore[return-value]

    def _serialize_sidecar(
        self,
        *,
        logical_ids: tuple[str, str, str, str, str],
        remote_id: str,
        mime_type: str,
        size_bytes: int,
        sha256: str,
    ) -> bytes:
        payload = {
            "schema_version": 1,
            "tenant_id": logical_ids[0],
            "provider_id": str(self._config.provider_id),
            "object_id": logical_ids[4],
            "remote_object_id": remote_id,
            "mime_type": mime_type,
            "size_bytes": size_bytes,
            "sha256": sha256,
        }
        raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        if len(raw) > MAX_SIDECAR_BYTES:
            raise RcloneMediaArchiveError("Os metadados do objeto excedem o limite.", code="conflict")
        return raw

    def _parse_sidecar(
        self,
        raw: bytes,
        *,
        remote_id: str,
        logical_ids: tuple[str, str, str, str, str],
    ) -> dict[str, object]:
        if not isinstance(raw, bytes) or len(raw) > MAX_SIDECAR_BYTES:
            raise RcloneMediaArchiveError("Os metadados do objeto são inválidos.", code="conflict")
        try:
            payload = json.loads(
                raw.decode("utf-8"),
                object_pairs_hook=_reject_duplicate_keys,
                parse_constant=lambda _value: (_ for _ in ()).throw(ValueError("nonfinite")),
            )
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            raise RcloneMediaArchiveError("Os metadados do objeto são inválidos.", code="conflict") from None
        if not isinstance(payload, dict) or set(payload) != _SIDECAR_KEYS:
            raise RcloneMediaArchiveError("Os metadados do objeto são inválidos.", code="conflict")
        if (
            type(payload["schema_version"]) is not int
            or payload["schema_version"] != 1
            or payload["tenant_id"] != logical_ids[0]
            or payload["provider_id"] != str(self._config.provider_id)
            or payload["object_id"] != logical_ids[4]
            or payload["remote_object_id"] != remote_id
            or not isinstance(payload["mime_type"], str)
            or not _MIME_TYPE.fullmatch(payload["mime_type"])
            or type(payload["size_bytes"]) is not int
            or not 0 < payload["size_bytes"] <= self._config.max_object_bytes
            or not isinstance(payload["sha256"], str)
            or not _SHA256.fullmatch(payload["sha256"])
        ):
            raise RcloneMediaArchiveError("Os metadados do objeto não correspondem ao binding.", code="conflict")
        return payload

    def _read_sidecar(
        self,
        remote_id: str,
        logical_ids: tuple[str, str, str, str, str],
    ) -> dict[str, object] | None:
        _, sidecar_path = self._remote_paths(remote_id, logical_ids)
        stat = self._stat(sidecar_path)
        if stat is None:
            return None
        if stat["size"] > MAX_SIDECAR_BYTES:
            raise RcloneMediaArchiveError("Os metadados do objeto excedem o limite.", code="conflict")
        raw = self._capture("cat", sidecar_path, max_bytes=MAX_SIDECAR_BYTES)
        if len(raw) != stat["size"]:
            raise RcloneMediaArchiveError("Os metadados do objeto estão truncados.", code="conflict")
        return self._parse_sidecar(raw, remote_id=remote_id, logical_ids=logical_ids)

    def _read_object(
        self,
        remote_id: str,
        *,
        logical_ids: tuple[str, str, str, str, str],
    ) -> ArchiveRemoteObject | None:
        media_path, sidecar_path = self._remote_paths(remote_id, logical_ids)
        media_stat = self._stat(media_path)
        sidecar_stat = self._stat(sidecar_path)
        if media_stat is None and sidecar_stat is None:
            return None
        if media_stat is None or sidecar_stat is None:
            raise RcloneMediaArchiveError(
                "O objeto remoto está incompleto e precisa de reconciliação.", code="conflict",
            )
        sidecar = self._read_sidecar(remote_id, logical_ids)
        if sidecar is None or sidecar["size_bytes"] != media_stat["size"]:
            raise RcloneMediaArchiveError("Os metadados remotos não correspondem ao objeto.", code="conflict")
        return ArchiveRemoteObject(remote_id, media_stat["size"], sidecar["mime_type"])

    def _stat(self, remote_path: str) -> dict[str, int] | None:
        try:
            raw = self._capture("lsjson", remote_path, option="--stat", max_bytes=MAX_STAT_JSON_BYTES, allow_missing=True)
        except _MissingDirectoryError:
            parent, basename = remote_path.rsplit("/", 1)
            listing = self._capture(
                "lsjson", parent,
                option=("--files-only", "--max-depth", "1", "--include", f"/{basename}"),
                max_bytes=MAX_STAT_JSON_BYTES,
            )
            # Only a successful exact-name lookup with no matches proves absence.
            if listing is not None and re.fullmatch(rb"\[\s*\]\s*", listing.strip()):
                return None
            raise RcloneMediaArchiveError("A consulta de objeto é ambígua.", code="conflict") from None
        if raw is None:
            return None
        try:
            item = json.loads(
                raw.decode("utf-8"),
                object_pairs_hook=_reject_duplicate_keys,
                parse_constant=lambda _value: (_ for _ in ()).throw(ValueError("nonfinite")),
            )
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            raise RcloneMediaArchiveError("A consulta de objeto retornou metadados inválidos.", code="conflict") from None
        expected_name = remote_path.rsplit("/", 1)[-1]
        if (
            not isinstance(item, dict)
            or item.get("Name") != expected_name
            or item.get("IsDir") is not False
            or type(item.get("Size")) is not int
            or item["Size"] < 0
        ):
            # Bucket remotes may report a missing object as an empty directory;
            # that is not authoritative proof that the object is absent.
            raise RcloneMediaArchiveError("A consulta de objeto é ambígua.", code="conflict")
        return {"size": item["Size"]}

    def _capture(
        self,
        command: str,
        remote_path: str,
        *,
        max_bytes: int,
        option: str | tuple[str, ...] | None = None,
        allow_missing: bool = False,
    ) -> bytes | None:
        return self._retry_read(lambda deadline: self._capture_once(
            command, remote_path, max_bytes=max_bytes, option=option,
            allow_missing=allow_missing, deadline=deadline,
        ))

    def _retry_read(self, read: Callable[[float], _ReadResult]) -> _ReadResult:
        deadline = time.monotonic() + self._config.timeout_seconds
        attempt = 1
        while True:
            if time.monotonic() >= deadline:
                raise RcloneMediaArchiveError("O tempo limite do provider Rclone foi excedido.", code="timeout")
            try:
                return read(deadline)
            except _TransientReadError:
                if attempt >= self._config.max_read_attempts:
                    raise
                attempt += 1

    def _capture_once(
        self,
        command: str,
        remote_path: str,
        *,
        deadline: float,
        max_bytes: int,
        option: str | tuple[str, ...] | None = None,
        allow_missing: bool = False,
    ) -> bytes | None:
        args = [str(self._config.executable), "--config", str(self._config.config_file), command]
        if option is not None:
            args.extend((option,) if isinstance(option, str) else option)
            args.append(remote_path)
        else:
            args.append(remote_path)
        process = self._start(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
        timer, timed_out = self._watchdog(process, deadline)
        output = bytearray()
        try:
            if process.stdout is None:
                raise RcloneMediaArchiveError("O subprocesso Rclone não iniciou corretamente.")
            while True:
                chunk = process.stdout.read(min(8192, max_bytes + 1 - len(output)))
                if not chunk:
                    break
                output.extend(chunk)
                if len(output) > max_bytes:
                    raise RcloneMediaArchiveError("A resposta do subprocesso excede o limite.", code="conflict")
            return_code = self._wait(process, deadline)
            self._raise_if_timed_out(timed_out)
        except RcloneMediaArchiveError:
            self._stop(process)
            if timed_out.is_set():
                raise RcloneMediaArchiveError(
                    "O tempo limite do provider Rclone foi excedido.", code="timeout",
                ) from None
            raise
        except (OSError, TypeError, ValueError, subprocess.SubprocessError):
            self._stop(process)
            if timed_out.is_set():
                raise RcloneMediaArchiveError(
                    "O tempo limite do provider Rclone foi excedido.", code="timeout",
                ) from None
            raise RcloneMediaArchiveError("A operação Rclone falhou.") from None
        finally:
            timer.cancel()
        if allow_missing and return_code == 4 and not output:
            return None
        if allow_missing and return_code == 3 and not output:
            raise _MissingDirectoryError("A ausência do objeto requer confirmação.")
        if return_code == 5:
            raise _TransientReadError("Falha temporária durante a leitura Rclone.")
        if return_code != 0:
            raise RcloneMediaArchiveError("A operação Rclone falhou.")
        return bytes(output)

    def _stream_to_remote(
        self,
        command: str,
        remote_path: str,
        stream: BinaryIO,
        *,
        expected_size: int,
        expected_sha256: str,
    ) -> None:
        args = [str(self._config.executable), "--config", str(self._config.config_file), command, remote_path]
        process = self._start(args, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
        deadline = time.monotonic() + float(self._config.timeout_seconds)
        timer, timed_out = self._watchdog(process, deadline)
        digest = hashlib.sha256()
        total = 0
        try:
            if process.stdin is None:
                raise RcloneMediaArchiveError("O subprocesso Rclone não iniciou corretamente.")
            while True:
                chunk = stream.read(self._config.chunk_bytes)
                if not isinstance(chunk, (bytes, bytearray, memoryview)):
                    raise RcloneMediaArchiveError("A fonte de mídia retornou bytes inválidos.", code="conflict")
                if not chunk:
                    break
                data = bytes(chunk)
                total += len(data)
                if total > expected_size or total > self._config.max_object_bytes:
                    raise RcloneMediaArchiveError("O tamanho da fonte excede o limite.", code="conflict")
                digest.update(data)
                view = memoryview(data)
                while view:
                    written = process.stdin.write(view)
                    if not isinstance(written, int) or written <= 0:
                        raise RcloneMediaArchiveError("Não foi possível transmitir o objeto.")
                    view = view[written:]
            if total != expected_size or digest.hexdigest() != expected_sha256:
                raise RcloneMediaArchiveError("A fonte não corresponde ao tamanho e hash esperados.", code="conflict")
            process.stdin.close()
            return_code = self._wait(process, deadline)
            self._raise_if_timed_out(timed_out)
        except RcloneMediaArchiveError:
            self._stop(process)
            if timed_out.is_set():
                raise RcloneMediaArchiveError(
                    "O tempo limite do provider Rclone foi excedido.", code="timeout",
                ) from None
            raise
        except (OSError, TypeError, ValueError, subprocess.SubprocessError):
            self._stop(process)
            if timed_out.is_set():
                raise RcloneMediaArchiveError(
                    "O tempo limite do provider Rclone foi excedido.", code="timeout",
                ) from None
            raise RcloneMediaArchiveError("A operação Rclone falhou.") from None
        finally:
            timer.cancel()
        if return_code != 0:
            raise RcloneMediaArchiveError("A operação Rclone falhou.")

    def _stream_from_remote(
        self,
        remote_path: str,
        destination: BinaryIO,
        *,
        expected_size: int,
        expected_sha256: str,
    ) -> ArchiveDownloadReceipt:
        return self._retry_read(lambda deadline: self._stream_from_remote_once(
            remote_path, destination, expected_size=expected_size,
            expected_sha256=expected_sha256, deadline=deadline,
        ))

    def _stream_from_remote_once(
        self,
        remote_path: str,
        destination: BinaryIO,
        *,
        deadline: float,
        expected_size: int,
        expected_sha256: str,
    ) -> ArchiveDownloadReceipt:
        args = [str(self._config.executable), "--config", str(self._config.config_file), "cat", remote_path]
        process = self._start(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
        timer, timed_out = self._watchdog(process, deadline)
        digest = hashlib.sha256()
        total = 0
        try:
            if process.stdout is None:
                raise RcloneMediaArchiveError("O subprocesso Rclone não iniciou corretamente.")
            while True:
                chunk = process.stdout.read(self._config.chunk_bytes)
                if not isinstance(chunk, bytes):
                    raise RcloneMediaArchiveError("O subprocesso Rclone retornou bytes inválidos.", code="conflict")
                if not chunk:
                    break
                total += len(chunk)
                if total > expected_size or total > self._config.max_object_bytes:
                    raise RcloneMediaArchiveError("O objeto remoto excede o tamanho esperado.", code="conflict")
                written = destination.write(chunk)
                if written is not None and written != len(chunk):
                    raise RcloneMediaArchiveError("Não foi possível gravar o staging privado.")
                digest.update(chunk)
            return_code = self._wait(process, deadline)
            self._raise_if_timed_out(timed_out)
        except RcloneMediaArchiveError:
            self._stop(process)
            if timed_out.is_set():
                raise RcloneMediaArchiveError(
                    "O tempo limite do provider Rclone foi excedido.", code="timeout",
                ) from None
            raise
        except (OSError, TypeError, ValueError, subprocess.SubprocessError):
            self._stop(process)
            if timed_out.is_set():
                raise RcloneMediaArchiveError(
                    "O tempo limite do provider Rclone foi excedido.", code="timeout",
                ) from None
            raise RcloneMediaArchiveError("A operação Rclone falhou.") from None
        finally:
            timer.cancel()
        actual_sha256 = digest.hexdigest()
        if return_code == 5 and total == 0:
            raise _TransientReadError("Falha temporária durante a leitura Rclone.")
        if return_code != 0:
            raise RcloneMediaArchiveError("A operação Rclone falhou.")
        if total != expected_size or actual_sha256 != expected_sha256:
            raise RcloneMediaArchiveError("O objeto remoto não corresponde ao manifesto.", code="conflict")
        return ArchiveDownloadReceipt(total, actual_sha256)

    def _verify_remote_content(self, remote_path: str, *, expected_size: int, expected_sha256: str) -> None:
        self._stream_from_remote(
            remote_path,
            _DiscardingWriter(),
            expected_size=expected_size,
            expected_sha256=expected_sha256,
        )

    def _delete_exact(self, remote_path: str) -> None:
        args = [str(self._config.executable), "--config", str(self._config.config_file), "deletefile", remote_path]
        process = self._start(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        deadline = time.monotonic() + float(self._config.timeout_seconds)
        timer, timed_out = self._watchdog(process, deadline)
        try:
            return_code = self._wait(process, deadline)
            self._raise_if_timed_out(timed_out)
        except RcloneMediaArchiveError:
            self._stop(process)
            if timed_out.is_set():
                raise RcloneMediaArchiveError(
                    "O tempo limite do provider Rclone foi excedido.", code="timeout",
                ) from None
            raise
        except (OSError, TypeError, ValueError, subprocess.SubprocessError):
            self._stop(process)
            if timed_out.is_set():
                raise RcloneMediaArchiveError(
                    "O tempo limite do provider Rclone foi excedido.", code="timeout",
                ) from None
            raise RcloneMediaArchiveError("A operação Rclone falhou.") from None
        finally:
            timer.cancel()
        if return_code not in {0, 4}:
            raise RcloneMediaArchiveError("A operação Rclone falhou.")

    def _start(self, args: list[str], *, stdin: int, stdout: int) -> subprocess.Popen[bytes]:
        try:
            return subprocess.Popen(
                [*args, "--retries", "1", "--low-level-retries", "1"],
                stdin=stdin,
                stdout=stdout,
                stderr=subprocess.DEVNULL,
                shell=False,
                cwd=str(self._config.config_file.parent),
                env={},
                bufsize=0,
            )
        except (OSError, TypeError, ValueError):
            raise RcloneMediaArchiveError("O subprocesso Rclone não pôde ser iniciado.") from None

    def _watchdog(
        self,
        process: subprocess.Popen[bytes],
        deadline: float,
    ) -> tuple[threading.Timer, threading.Event]:
        timed_out = threading.Event()
        timer = threading.Timer(
            max(0.0, deadline - time.monotonic()), self._kill_after_timeout, args=(process, timed_out),
        )
        timer.daemon = True
        timer.start()
        return timer, timed_out

    @classmethod
    def _kill_after_timeout(cls, process: subprocess.Popen[bytes], timed_out: threading.Event) -> None:
        if process.poll() is None:
            timed_out.set()
            cls._kill_safely(process)

    @staticmethod
    def _raise_if_timed_out(timed_out: threading.Event) -> None:
        if timed_out.is_set():
            raise RcloneMediaArchiveError(
                "O tempo limite do provider Rclone foi excedido.", code="timeout",
            )

    @staticmethod
    def _kill_safely(process: subprocess.Popen[bytes]) -> None:
        try:
            if process.poll() is None:
                process.kill()
        except (OSError, ProcessLookupError, subprocess.SubprocessError):
            pass

    @classmethod
    def _stop(cls, process: subprocess.Popen[bytes]) -> None:
        cls._kill_safely(process)
        try:
            process.wait(timeout=1)
        except (OSError, subprocess.SubprocessError, TimeoutError):
            raise RcloneMediaArchiveError(
                "O encerramento do subprocesso Rclone não pôde ser confirmado.", code="io",
            ) from None

    @classmethod
    def _wait(cls, process: subprocess.Popen[bytes], deadline: float) -> int:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            cls._stop(process)
            raise RcloneMediaArchiveError("O tempo limite do provider Rclone foi excedido.", code="timeout")
        try:
            return process.wait(timeout=remaining)
        except subprocess.TimeoutExpired:
            cls._stop(process)
            raise RcloneMediaArchiveError("O tempo limite do provider Rclone foi excedido.", code="timeout") from None

    def _verify_source(self, stream: BinaryIO, *, size_bytes: int, expected_sha256: str) -> None:
        try:
            seekable = getattr(stream, "seekable", None)
            if not callable(seekable) or not seekable():
                raise RcloneMediaArchiveError("A fonte de mídia precisa permitir releitura.", code="conflict")
            stream.seek(0)
            digest = hashlib.sha256()
            total = 0
            while True:
                chunk = stream.read(self._config.chunk_bytes)
                if not isinstance(chunk, (bytes, bytearray, memoryview)):
                    raise RcloneMediaArchiveError("A fonte de mídia retornou bytes inválidos.", code="conflict")
                if not chunk:
                    break
                data = bytes(chunk)
                total += len(data)
                if total > size_bytes or total > self._config.max_object_bytes:
                    raise RcloneMediaArchiveError("O tamanho da fonte excede o limite.", code="conflict")
                digest.update(data)
            if total != size_bytes or digest.hexdigest() != expected_sha256:
                raise RcloneMediaArchiveError("A fonte não corresponde ao tamanho e hash esperados.", code="conflict")
            stream.seek(0)
        except RcloneMediaArchiveError:
            raise
        except (AttributeError, OSError, TypeError, ValueError):
            raise RcloneMediaArchiveError("Não foi possível conferir a fonte de mídia.") from None


def _encode_ids(logical_ids: tuple[str, str, str, str, str]) -> str:
    payload = ":".join(logical_ids).encode("ascii")
    encoded = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    remote_id = f"{REMOTE_ID_PREFIX}{encoded}"
    if not _REMOTE_ID.fullmatch(remote_id):
        raise RcloneMediaArchiveError("A chave do objeto de mídia é inválida.", code="conflict")
    return remote_id


class _DiscardingWriter:
    """Sink que evita acumular o objeto remoto em memória durante idempotência."""

    def write(self, data: bytes) -> int:
        return len(data)
