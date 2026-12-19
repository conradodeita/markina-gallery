#!/usr/bin/env python3
"""Fixed, protected operations for app preflight support.

This program is invoked only by the protected workflow through the existing
production SSH channel. It intentionally has no user-selectable paths,
commands, repositories, services, or refs.
"""
from __future__ import annotations

import argparse
import ast
import contextlib
import hashlib
import io
import json
import math
import os
import platform
import posixpath
import re
import shutil
import socket
import stat
import subprocess
import sys
import types
import uuid
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.request import urlopen

# O helper executado no host usa Python 3.10, anterior a datetime.UTC.
UTC = timezone.utc  # noqa: UP017, RUF100 -- O helper do host mantém compatibilidade com Python 3.10.

try:  # Linux-only host operations; the transaction coordinator is portable for local tests.
    import fcntl
    import grp
    import pwd
except ImportError:  # pragma: no cover - exercised by Windows development worktrees.
    fcntl = None  # type: ignore[assignment]
    grp = None  # type: ignore[assignment]
    pwd = None  # type: ignore[assignment]


REPOSITORY = "conradodeita/markina-gallery"
PROJECT_ROOT = Path("/opt/markina-gallery")
EXPECTED_HOST = "clearbudget-vnic"
MAIN_REF = "refs/remotes/origin/main"
BRIDGE_PATH = Path("/usr/local/sbin/markina-gallery-app-compose-bridge")
WRAPPER_PATH = Path("/usr/local/sbin/markina-gallery-preflight-ssh-wrapper")
BACKUPS_DIR = Path("/var/backups/markina-gallery")
STATE_DIR = Path("/var/lib/markina-gallery/app-compose-bridge")
LOCK_DIR = Path("/var/lib/markina-gallery/deploy-state")
LOCK_PATH = LOCK_DIR / "production-release.lock"
BACKUP_RUNTIME_DIR = Path("/opt/pyp-backup-runtime")
BACKUP_CONFIG_DIR = Path("/etc/pyp-backup")
BACKUP_STATE_DIR = Path("/var/lib/pyp-backup")
BACKUP_SYSTEMD_DIR = Path("/etc/systemd/system")
BACKUP_UNITS = ("pyp-platform-backup.service", "pyp-platform-backup.timer")
BACKUP_RETIREMENT_UNEXPECTED_ROOT_CODES = {
    "runtime": "backup_retirement_unexpected_runtime_layout",
    "config": "backup_retirement_unexpected_config_layout",
    "state": "backup_retirement_unexpected_state_layout",
}
MOUNTINFO_PATH = Path("/proc/self/mountinfo")
PICKER_CONFIG_PATH = Path("/etc/pyp-google-drive/picker-config.json")
PUBLIC_HEALTH_URLS = {
    "root": "https://markina.pickyourpic.com.br/",
    "healthz": "https://markina.pickyourpic.com.br/healthz",
    "api": "https://markina.pickyourpic.com.br/api/health",
}
TARGETS = ("bridge", "wrapper")
SAFE_DIRECTORY_STATES = {"ready", "creatable"}
SUPPORT_DIRECTORY_DIAGNOSTICS = {
    "ready", "creatable", "parent_invalid", "unavailable", "target_symlink",
    "target_type_invalid", "target_owner_invalid", "target_group_invalid", "target_mode_invalid",
}
TARGET_DIRECTORY_DIAGNOSTIC_ORDER = (
    "target_type_invalid", "target_owner_invalid", "target_group_invalid", "target_mode_invalid",
)
TARGET_PATHS = {"bridge": BRIDGE_PATH, "wrapper": WRAPPER_PATH}
TARGET_SOURCES = {
    "bridge": "scripts/production_app_compose_bridge.py",
    "wrapper": "scripts/production-preflight-ssh-wrapper.sh",
}
HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
OBJECT_ID = re.compile(r"^[0-9a-f]{64}$")
VALID_MODES = {
    "support-inventory", "prepare-support", "repair-support-backups-mode",
    "restore-support-inventory", "restore-support",
    "backup-retirement-inventory", "backup-capacity-inventory", "retire-backup-runtime",
    "global-postgresql-restore", "global-postgresql-restore-cleanup",
}
GLOBAL_POSTGRESQL_RESTORE_HELPER = "scripts/restore_global_postgresql_backup.py"
GLOBAL_POSTGRESQL_RESTORE_HELPER_MAX_BYTES = 512 * 1024
GLOBAL_POSTGRESQL_BACKUP_ENGINE = "backend/app/global_postgresql_backup.py"
GLOBAL_POSTGRESQL_BACKUP_ENGINE_MAX_BYTES = 2 * 1024 * 1024
GLOBAL_POSTGRESQL_BACKUP_TOOLS_LOCK = "backend/backup-tools.lock"
GLOBAL_POSTGRESQL_BACKUP_TOOLS_LOCK_MAX_BYTES = 64 * 1024
GLOBAL_POSTGRESQL_RESTORE_OPERATIONS = {
    "global-postgresql-restore": "execute_protected_restore",
    "global-postgresql-restore-cleanup": "cleanup_protected_restore",
}
CAPACITY_CONTAINER_STATES = (
    "created", "restarting", "running", "paused", "exited", "dead", "removing",
)
CAPACITY_DOCKER_SOCKET = "unix:///var/run/docker.sock"
CAPACITY_POSTGRES_HEALTH_STATES = {"healthy", "unhealthy", "starting", "none"}
CAPACITY_POSTGRES_VERSION = re.compile(r"^[0-9]+(?:\.[0-9]+){0,2}(?:[A-Za-z][A-Za-z0-9._+-]*)?$")
CAPACITY_VOLUME_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,254}$")
CAPACITY_NETWORK_ID = re.compile(r"^[0-9a-f]{12,64}$")
CAPACITY_CONTAINER_ID = re.compile(r"^[0-9a-f]{12,64}$")
INTERNAL_ERROR_CODES: tuple[tuple[type[BaseException], str], ...] = (
    (UnicodeError, "support_internal_encoding_error"),
    (subprocess.SubprocessError, "support_internal_command_error"),
    (OSError, "support_internal_io_error"),
    (AssertionError, "support_internal_assertion_error"),
    (AttributeError, "support_internal_attribute_error"),
    (ImportError, "support_internal_import_error"),
    (LookupError, "support_internal_lookup_error"),
    (NameError, "support_internal_name_error"),
    (ArithmeticError, "support_internal_arithmetic_error"),
    (RuntimeError, "support_internal_runtime_error"),
    (TypeError, "support_internal_type_error"),
    (ValueError, "support_internal_value_error"),
)
ZERO_SHA = "0" * 40


class SupportError(Exception):
    """A fixed, non-sensitive operation error."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _internal_error_code(error: BaseException) -> str:
    for error_type, code in INTERNAL_ERROR_CODES:
        if isinstance(error, error_type):
            return code
    return "support_internal_error"


def _canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value)).hexdigest()


def _parse_retirement_witness_inventory(output: bytes) -> dict[str, Any]:
    try:
        lines = output.decode("ascii").splitlines()
    except UnicodeDecodeError:
        raise SupportError("backup_retirement_witness_inventory_invalid") from None
    scalars: dict[str, str] = {}
    active_ids: list[str] = []
    witnesses: list[dict[str, str]] = []
    legacy_witnesses: list[tuple[str, str, str]] = []
    for line in lines:
        if line.startswith("witness_attestation="):
            fields = line.partition("=")[2].split("|")
            if len(fields) != 7:
                raise SupportError("backup_retirement_witness_inventory_invalid")
            identity, name, image, service, configuration, lifecycle, registered = fields
            if (not OBJECT_ID.fullmatch(identity)
                    or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,254}", name)
                    or not re.fullmatch(r"sha256:[0-9a-f]{64}", image)
                    or service not in {"api", "web"}
                    or not HEX64.fullmatch(configuration) or not HEX64.fullmatch(lifecycle)
                    or registered not in {"true", "false"}):
                raise SupportError("backup_retirement_witness_inventory_invalid")
            witnesses.append({"id": identity, "name": name, "image": image, "service": service,
                              "configuration": configuration, "lifecycle": lifecycle,
                              "registered": registered == "true"})
        elif line.startswith("witness="):
            fields = line.partition("=")[2].split("|")
            if (len(fields) != 3 or not OBJECT_ID.fullmatch(fields[0])
                    or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,254}", fields[1])
                    or not re.fullmatch(r"sha256:[0-9a-f]{64}", fields[2])):
                raise SupportError("backup_retirement_witness_inventory_invalid")
            legacy_witnesses.append((fields[0], fields[1], fields[2]))
        elif line.startswith("active_id="):
            identity = line.partition("=")[2]
            if not OBJECT_ID.fullmatch(identity):
                raise SupportError("backup_retirement_witness_inventory_invalid")
            active_ids.append(identity)
        else:
            key, separator, value = line.partition("=")
            if (not separator or key not in {"witness_fingerprint", "witness_registered", "active_count", "witness_count"}
                    or key in scalars):
                raise SupportError("backup_retirement_witness_inventory_invalid")
            scalars[key] = value
    if set(scalars) != {"witness_fingerprint", "witness_registered", "active_count", "witness_count"}:
        raise SupportError("backup_retirement_witness_inventory_invalid")
    if not HEX64.fullmatch(scalars["witness_fingerprint"]) or scalars["witness_registered"] not in {"true", "false"}:
        raise SupportError("backup_retirement_witness_inventory_invalid")
    try:
        active_count = int(scalars["active_count"])
        witness_count = int(scalars["witness_count"])
    except ValueError:
        raise SupportError("backup_retirement_witness_inventory_invalid") from None
    if (str(active_count) != scalars["active_count"] or active_count != 2
            or len(active_ids) != active_count or len(set(active_ids)) != active_count
            or str(witness_count) != scalars["witness_count"] or not 0 <= witness_count <= 1024
            or len(witnesses) != witness_count or len(legacy_witnesses) != witness_count
            or len({entry["id"] for entry in witnesses}) != witness_count
            or set(active_ids) & {entry["id"] for entry in witnesses}
            or sorted(legacy_witnesses) != sorted((entry["id"], entry["name"], entry["image"])
                                                  for entry in witnesses)):
        raise SupportError("backup_retirement_witness_inventory_invalid")
    witnesses.sort(key=lambda item: item["id"])
    return {"registered": scalars["witness_registered"] == "true",
            "fingerprint": scalars["witness_fingerprint"], "active_ids": sorted(active_ids),
            "witness_count": witness_count, "witnesses": witnesses}


def _parse_capacity_meminfo(output: bytes) -> tuple[int, int]:
    try:
        lines = output.decode("ascii").splitlines()
    except UnicodeDecodeError:
        raise SupportError("backup_capacity_memory_invalid") from None
    values: dict[str, int] = {}
    for line in lines:
        match = re.fullmatch(r"(MemTotal|MemAvailable):\s+([0-9]+)\s+kB", line)
        if not match:
            continue
        name, raw_value = match.groups()
        if name in values:
            raise SupportError("backup_capacity_memory_invalid")
        values[name] = int(raw_value)
    total_kib = values.get("MemTotal")
    available_kib = values.get("MemAvailable")
    if (total_kib is None or available_kib is None or total_kib <= 0
            or available_kib > total_kib):
        raise SupportError("backup_capacity_memory_invalid")
    return total_kib * 1024, available_kib * 1024


def _parse_capacity_container_states(output: bytes) -> dict[str, int]:
    try:
        states = output.decode("ascii").splitlines()
    except UnicodeDecodeError:
        raise SupportError("backup_capacity_container_inventory_invalid") from None
    counts = {state: 0 for state in CAPACITY_CONTAINER_STATES}
    for state in states:
        if state not in counts:
            raise SupportError("backup_capacity_container_inventory_invalid")
        counts[state] += 1
    return counts


def _parse_capacity_ports(output: bytes) -> list[int]:
    try:
        lines = output.decode("ascii").splitlines()
    except UnicodeDecodeError:
        raise SupportError("backup_capacity_port_inventory_invalid") from None
    ports: set[int] = set()
    for entry in (part.strip() for line in lines for part in line.split(",")):
        if not entry or "->" not in entry:
            continue
        local, remote = entry.split("->", 1)
        match = re.fullmatch(r"([0-9]{1,5})(?:-([0-9]{1,5}))?/(?:tcp|udp)", remote)
        host = re.fullmatch(r"([0-9]{1,5})(?:-([0-9]{1,5}))?", local.rsplit(":", 1)[-1])
        if match is None or host is None:
            raise SupportError("backup_capacity_port_inventory_invalid")
        host_first, host_last = int(host[1]), int(host[2] or host[1])
        remote_first, remote_last = int(match[1]), int(match[2] or match[1])
        if not (1 <= host_first <= host_last <= 65535 and 1 <= remote_first <= remote_last <= 65535):
            raise SupportError("backup_capacity_port_inventory_invalid")
        if host_last - host_first != remote_last - remote_first:
            raise SupportError("backup_capacity_port_inventory_invalid")
        ports.update(range(host_first, host_last + 1))
    return sorted(ports)


def _parse_capacity_host_listeners(output: bytes) -> dict[str, list[int]]:
    try:
        lines = output.decode("ascii").splitlines()
    except UnicodeDecodeError:
        raise SupportError("backup_capacity_listener_inventory_invalid") from None
    ports: dict[str, set[int]] = {"tcp": set(), "udp": set()}
    for line in lines:
        fields = line.split()
        if len(fields) < 6:
            raise SupportError("backup_capacity_listener_inventory_invalid")
        protocol = fields[0].removesuffix("6")
        if protocol not in ports:
            raise SupportError("backup_capacity_listener_inventory_invalid")
        expected_state = "LISTEN" if protocol == "tcp" else "UNCONN"
        if fields[1] != expected_state:
            raise SupportError("backup_capacity_listener_inventory_invalid")
        raw_port = fields[4].rsplit(":", 1)[-1]
        if not raw_port.isdigit():
            raise SupportError("backup_capacity_listener_inventory_invalid")
        port = int(raw_port)
        if not 1 <= port <= 65535:
            raise SupportError("backup_capacity_listener_inventory_invalid")
        ports[protocol].add(port)
    return {protocol: sorted(values) for protocol, values in ports.items()}


def _parse_capacity_counted_output(output: bytes, *, volume: bool) -> int:
    try:
        values = output.decode("ascii").splitlines()
    except UnicodeDecodeError:
        raise SupportError("backup_capacity_resource_inventory_invalid") from None
    pattern = CAPACITY_VOLUME_NAME if volume else CAPACITY_NETWORK_ID
    if any(not pattern.fullmatch(value) for value in values):
        raise SupportError("backup_capacity_resource_inventory_invalid")
    return len(values)


def _parse_capacity_container_ids(output: bytes) -> list[str]:
    try:
        values = output.decode("ascii").splitlines()
    except UnicodeDecodeError:
        raise SupportError("backup_capacity_postgres_identity_invalid") from None
    if (any(not CAPACITY_CONTAINER_ID.fullmatch(value) for value in values)
            or len(set(values)) != len(values)):
        raise SupportError("backup_capacity_postgres_identity_invalid")
    return values


def _parse_capacity_postgres_state(output: bytes) -> tuple[str, str]:
    try:
        value = output.decode("ascii").strip()
    except UnicodeDecodeError:
        raise SupportError("backup_capacity_postgres_identity_invalid") from None
    fields = value.split("|")
    if (len(fields) != 4 or fields[0] != "markina-gallery" or fields[1] != "db"
            or fields[2] not in CAPACITY_CONTAINER_STATES
            or fields[3] not in CAPACITY_POSTGRES_HEALTH_STATES):
        raise SupportError("backup_capacity_postgres_identity_invalid")
    return fields[2], fields[3]


def _parse_capacity_postgres_version(output: bytes) -> str:
    try:
        lines = output.decode("ascii").splitlines()
    except UnicodeDecodeError:
        raise SupportError("backup_capacity_postgres_version_invalid") from None
    if len(lines) != 1 or not CAPACITY_POSTGRES_VERSION.fullmatch(lines[0].strip()):
        raise SupportError("backup_capacity_postgres_version_invalid")
    return lines[0].strip()


def _parse_picker_free_runtime_inventory(output: bytes) -> dict[str, Any]:
    try:
        lines = output.decode("ascii").splitlines()
    except UnicodeDecodeError:
        raise SupportError("backup_retirement_picker_free_inventory_invalid") from None
    expected = {
        "recovery_fingerprint", "schema_status", "interrupted_sha", "recovery_picker_free",
        "recovery_recipe_sha256", "recovery_receipt_sha256", "recovery_active_base_id",
        "recovery_active_base_manifest_sha256", "recovery_active_base_pointer_sha256",
    }
    for service in ("api", "web"):
        expected |= {
            f"recovery_phase_{service}", f"recovery_container_{service}", f"recovery_image_{service}",
            f"recovery_health_{service}", f"recovery_running_{service}",
            f"recovery_picker_bind_removed_{service}",
        }
    values: dict[str, str] = {}
    for line in lines:
        key, separator, value = line.partition("=")
        if not separator or key not in expected or key in values:
            raise SupportError("backup_retirement_picker_free_inventory_invalid")
        values[key] = value
    if set(values) != expected:
        raise SupportError("backup_retirement_picker_free_inventory_invalid")
    if values["recovery_picker_free"] != "true":
        raise SupportError("backup_retirement_picker_free_recovery_missing")
    if (not HEX64.fullmatch(values["recovery_fingerprint"])
            or values["schema_status"] != "verified"
            or not HEX40.fullmatch(values["interrupted_sha"])
            or not HEX64.fullmatch(values["recovery_recipe_sha256"])
            or not HEX64.fullmatch(values["recovery_receipt_sha256"])
            or not HEX64.fullmatch(values["recovery_active_base_id"])
            or not HEX64.fullmatch(values["recovery_active_base_manifest_sha256"])
            or not HEX64.fullmatch(values["recovery_active_base_pointer_sha256"])):
        raise SupportError("backup_retirement_picker_free_inventory_invalid")
    services: dict[str, dict[str, Any]] = {}
    for service in ("api", "web"):
        container_id = values[f"recovery_container_{service}"]
        image_id = values[f"recovery_image_{service}"]
        if (values[f"recovery_phase_{service}"] != "healthy"
                or not OBJECT_ID.fullmatch(container_id)
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id)
                or values[f"recovery_health_{service}"] != "healthy"
                or values[f"recovery_running_{service}"] != "true"
                or values[f"recovery_picker_bind_removed_{service}"] not in {"true", "false"}):
            raise SupportError("backup_retirement_picker_free_inventory_invalid")
        services[service] = {
            "phase": "healthy", "container_id": container_id, "image_id": image_id,
            "health": "healthy", "running": True,
            "picker_bind_removed": values[f"recovery_picker_bind_removed_{service}"] == "true",
        }
    active_ids = [services[service]["container_id"] for service in ("api", "web")]
    if len(set(active_ids)) != len(active_ids):
        raise SupportError("backup_retirement_picker_free_inventory_invalid")
    return {
        "fingerprint": values["recovery_fingerprint"], "schema_status": "verified",
        "interrupted_sha": values["interrupted_sha"], "picker_free": True,
        "recipe_sha256": values["recovery_recipe_sha256"],
        "receipt_sha256": values["recovery_receipt_sha256"],
        "runtime_base": values["recovery_active_base_id"],
        "runtime_manifest_sha256": values["recovery_active_base_manifest_sha256"],
        "runtime_pointer_sha256": values["recovery_active_base_pointer_sha256"],
        "active_ids": sorted(active_ids), "services": services,
    }


def _retirement_witness_record_matches(record: dict[str, Any], witness: dict[str, str]) -> bool:
    try:
        state = record["State"]
        labels = record["Config"]["Labels"]
        network_settings = record["NetworkSettings"]
        networks = network_settings.get("Networks") or {}
        name = record["Name"].lstrip("/")
        if (not isinstance(state, dict) or state.get("Running") is not False
                or state.get("Status") not in {"created", "exited"}
                or not isinstance(labels, dict) or not isinstance(networks, dict)):
            return False
        network_projection = {}
        for network_name, values in networks.items():
            if not isinstance(network_name, str) or not isinstance(values, dict):
                return False
            network_projection[network_name] = {
                key: values.get(key) for key in ("Aliases", "IPAMConfig", "DriverOpts", "GwPriority")
            }
        configuration = _digest({
            "config": record.get("Config"), "host": record.get("HostConfig"),
            "mounts": record.get("Mounts"), "networks": network_projection,
        })
        lifecycle = _digest({key: state.get(key) for key in ("Status", "StartedAt", "FinishedAt", "ExitCode")})
        current = {"id": record.get("Id"), "image": record.get("Image"), "name": name,
                   "service": labels.get("com.docker.compose.service"),
                   "configuration": configuration, "lifecycle": lifecycle}
        expected = {key: witness[key] for key in current}
        return current == expected
    except (KeyError, AttributeError, TypeError, ValueError):
        return False


def _file_digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _safe_sha(value: str, pattern: re.Pattern[str], code: str) -> str:
    if not pattern.fullmatch(value):
        raise SupportError(code)
    return value


def _safe_execution_id(run_id: str, attempt: str) -> tuple[str, str]:
    if not re.fullmatch(r"[1-9][0-9]{0,19}", run_id) or not re.fullmatch(r"[1-9][0-9]{0,3}", attempt):
        raise SupportError("support_execution_identity_invalid")
    return run_id, attempt


def _valid_global_postgresql_restore_timestamp(value: object) -> bool:
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z", value
    ):
        return False
    try:
        # Formato UTC explícito, compatível também com Python 3.10 no host.
        instant = datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=UTC)
    except ValueError:
        return False
    return instant.utcoffset() == UTC.utcoffset(instant)


def _load_pinned_global_postgresql_backup_engine(source: bytes, support_sha: str) -> types.ModuleType:
    if not HEX40.fullmatch(support_sha) or not source or len(source) > GLOBAL_POSTGRESQL_BACKUP_ENGINE_MAX_BYTES:
        raise SupportError("global_postgresql_backup_engine_invalid")
    try:
        source_text = source.decode("utf-8")
        filename = f"<git-blob:{support_sha}:{GLOBAL_POSTGRESQL_BACKUP_ENGINE}>"
        tree = ast.parse(source_text, filename=filename)
    except (SyntaxError, UnicodeDecodeError, ValueError):
        raise SupportError("global_postgresql_backup_engine_invalid") from None

    stdlib = sys.stdlib_module_names | {"__future__"}
    type_checking_imports: set[ast.AST] = set()
    has_type_checking_symbol = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "typing"
        and any(alias.name == "TYPE_CHECKING" for alias in node.names)
        for node in ast.walk(tree)
    )
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING":
            type_checking_imports.update(
                child for child in ast.walk(ast.Module(body=node.body, type_ignores=[]))
                if isinstance(child, (ast.Import, ast.ImportFrom))
            )
    if type_checking_imports and not has_type_checking_symbol:
        raise SupportError("global_postgresql_backup_dependency_invalid")
    for node in ast.walk(tree):
        if node in type_checking_imports:
            continue
        if isinstance(node, ast.Import):
            imported = (alias.name.split(".", 1)[0] for alias in node.names)
            if any(name not in stdlib for name in imported):
                raise SupportError("global_postgresql_backup_engine_dependency_invalid")
        elif isinstance(node, ast.ImportFrom):
            root = node.module.split(".", 1)[0] if node.module else ""
            if node.level or root not in stdlib:
                raise SupportError("global_postgresql_backup_engine_dependency_invalid")

    source_digest = hashlib.sha256(source).hexdigest()[:16]
    module_name = f"_pyp_global_postgresql_backup_{support_sha}_{source_digest}"
    existing = sys.modules.get(module_name)
    if existing is not None:
        if getattr(existing, "__pyp_source_sha__", None) == support_sha:
            return existing
        raise SupportError("global_postgresql_backup_engine_invalid")

    module = types.ModuleType(module_name)
    module.__file__ = filename
    sys.modules[module_name] = module
    try:
        exec(compile(tree, filename, "exec"), module.__dict__)  # noqa: S102 -- source is a fixed blob at the approved SHA
        module.__pyp_source_sha__ = support_sha
        module.__pyp_source_digest__ = source_digest
    except Exception:  # noqa: BLE001 -- source-loading errors are sanitized
        sys.modules.pop(module_name, None)
        raise SupportError("global_postgresql_backup_engine_invalid") from None
    return module


def _parse_global_postgresql_restore_receipt(
    output: str,
    *,
    run_id: str,
    attempt: str,
    support_sha: str,
    cleanup: bool,
    result_code: int,
) -> str:
    if len(output) > 4096 or output.count("\n") > 1:
        raise SupportError("global_postgresql_restore_receipt_invalid")
    try:
        receipt = json.loads(output)
    except (json.JSONDecodeError, TypeError):
        raise SupportError("global_postgresql_restore_receipt_invalid") from None
    expected_keys = {
        "run_id", "attempt", "sha", "status", "error_code", "snapshot_id", "snapshot_created_at_utc",
        "archive_sha256", "archive_size_bytes", "target_identity", "started_at_utc", "completed_at_utc",
        "duration_ms", "postgres_version", "schema_head", "cleanup",
    }
    if not isinstance(receipt, dict) or set(receipt) != expected_keys:
        raise SupportError("global_postgresql_restore_receipt_invalid")
    if (receipt["run_id"] != run_id or receipt["attempt"] != attempt or receipt["sha"] != support_sha
            or not isinstance(receipt["status"], str) or not isinstance(receipt["error_code"], str)
            or not isinstance(receipt["postgres_version"], str)
            or not isinstance(receipt["schema_head"], str)
            or not isinstance(receipt["cleanup"], str)
            or receipt["cleanup"] not in {"verified", "unverified"}
            or not isinstance(receipt["snapshot_id"], str)
            or not isinstance(receipt["snapshot_created_at_utc"], str)
            or not isinstance(receipt["archive_sha256"], str)
            or type(receipt["archive_size_bytes"]) is not int
            or receipt["archive_size_bytes"] < 0
            or not isinstance(receipt["target_identity"], str)
            or type(receipt["duration_ms"]) is not int
            or receipt["duration_ms"] < 0
            or not _valid_global_postgresql_restore_timestamp(receipt["started_at_utc"])
            or not _valid_global_postgresql_restore_timestamp(receipt["completed_at_utc"])
            or (receipt["error_code"] and not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", receipt["error_code"]))
            or (receipt["postgres_version"]
                and not re.fullmatch(r"[0-9]+(?:\.[0-9]+){0,2}", receipt["postgres_version"]))
            or (receipt["schema_head"] and not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", receipt["schema_head"]))):
        raise SupportError("global_postgresql_restore_receipt_invalid")
    has_snapshot = bool(receipt["snapshot_id"])
    if has_snapshot:
        if (
            not re.fullmatch(r"[0-9a-f]{8,64}", receipt["snapshot_id"])
            or not _valid_global_postgresql_restore_timestamp(receipt["snapshot_created_at_utc"])
            or not re.fullmatch(r"[0-9a-f]{64}", receipt["archive_sha256"])
            or receipt["archive_size_bytes"] <= 0
        ):
            raise SupportError("global_postgresql_restore_receipt_invalid")
    elif receipt["snapshot_created_at_utc"] or receipt["archive_sha256"] or receipt["archive_size_bytes"] != 0:
        raise SupportError("global_postgresql_restore_receipt_invalid")
    expected_target = f"pyp-global-pg-restore-{run_id}-{attempt}"
    if receipt["target_identity"] and receipt["target_identity"] != expected_target:
        raise SupportError("global_postgresql_restore_receipt_invalid")
    if cleanup:
        if receipt["status"] not in {"cleanup_verified", "cleanup_unverified"}:
            raise SupportError("global_postgresql_restore_receipt_invalid")
        if ((receipt["status"] == "cleanup_verified" and receipt["cleanup"] != "verified")
                or (receipt["status"] == "cleanup_unverified" and receipt["cleanup"] != "unverified")):
            raise SupportError("global_postgresql_restore_receipt_invalid")
        expected_success = receipt["status"] == "cleanup_verified" and receipt["cleanup"] == "verified"
        if receipt["status"] == "cleanup_verified" and receipt["error_code"]:
            raise SupportError("global_postgresql_restore_receipt_invalid")
        if (
            has_snapshot
            or receipt["target_identity"] != expected_target
            or receipt["postgres_version"]
            or receipt["schema_head"]
        ):
            raise SupportError("global_postgresql_restore_receipt_invalid")
    else:
        if receipt["status"] not in {"validated", "failed", "unknown"}:
            raise SupportError("global_postgresql_restore_receipt_invalid")
        if receipt["status"] == "validated" and (
            receipt["cleanup"] != "verified"
            or receipt["error_code"]
            or not receipt["postgres_version"]
            or not receipt["schema_head"]
            or not has_snapshot
            or receipt["target_identity"] != expected_target
        ):
            raise SupportError("global_postgresql_restore_receipt_invalid")
        expected_success = receipt["status"] == "validated" and receipt["cleanup"] == "verified"
    if (result_code == 0) != expected_success or result_code not in {0, 1}:
        raise SupportError("global_postgresql_restore_result_invalid")
    return json.dumps(receipt, sort_keys=True, separators=(",", ":"))


def _safe_retirement_mount_path(value: str) -> bool:
    return (
        len(value) <= 512
        and re.fullmatch(r"/[A-Za-z0-9._/-]{1,511}", value) is not None
        and "//" not in value
        and all(part not in {".", ".."} for part in value.split("/"))
    )


def _retirement_mount_path_overlaps(path: str, protected_path: str) -> bool:
    """Match a protected file or a directory bind that covers/intersects it."""
    normalized_path = posixpath.normpath(path)
    normalized_protected = posixpath.normpath(protected_path)
    try:
        common = posixpath.commonpath((normalized_path, normalized_protected))
    except ValueError:
        return False
    return common in {normalized_path, normalized_protected}


def _mountinfo_mountpoints_under(root: str | Path, contents: str) -> list[str]:
    """Return mountpoints at or below a fixed tree, including same-device binds."""
    target = posixpath.normpath(os.fspath(root))
    if not target.startswith("/"):
        raise ValueError("mountinfo_target_invalid")
    lines = contents.splitlines()
    if not lines:
        raise ValueError("mountinfo_empty")
    if any(not line for line in lines):
        raise ValueError("mountinfo_record_invalid")
    nested: set[str] = set()
    for line in lines:
        left, separator, right = line.partition(" - ")
        fields = left.split()
        post_fields = right.split()
        if (not separator or len(fields) < 6 or len(post_fields) < 3
                or not fields[0].isdigit() or not fields[1].isdigit()
                or re.fullmatch(r"[0-9]+:[0-9]+", fields[2]) is None):
            raise ValueError("mountinfo_record_invalid")
        encoded_mountpoint = fields[4]
        if re.search(r"\\(?!040|011|012|134)", encoded_mountpoint):
            raise ValueError("mountinfo_escape_invalid")
        decoded_escapes = {"040": " ", "011": chr(9), "012": chr(10), "134": chr(92)}
        mountpoint = re.sub(
            r"\\(040|011|012|134)",
            lambda match, escapes=decoded_escapes: escapes[match.group(1)],
            encoded_mountpoint,
        )
        if not mountpoint.startswith("/") or "\x00" in mountpoint:
            raise ValueError("mountinfo_path_invalid")
        mountpoint = posixpath.normpath(mountpoint)
        try:
            common = posixpath.commonpath((target, mountpoint))
        except ValueError:
            continue
        if common == target:
            relative = posixpath.relpath(mountpoint, target)
            nested.add("." if relative == "." else relative)
    return sorted(nested)


def _static_error(result: subprocess.CompletedProcess[bytes], code: str) -> subprocess.CompletedProcess[bytes]:
    if result.returncode != 0:
        raise SupportError(code)
    return result


class LocalSupportHost:
    """Root-side fixed-path adapter. Tests exercise the coordinator separately."""

    def __init__(self) -> None:
        self._lock_file = None

    @contextlib.contextmanager
    def lock(self) -> Iterator[None]:
        self._assert_root()
        if fcntl is None:
            raise SupportError("support_platform_unsupported")
        self._assert_directory(LOCK_DIR, owner="ubuntu", group="ubuntu", mode=0o700)
        self._assert_file(LOCK_PATH, owner="ubuntu", group="ubuntu", mode=0o600, links=1)
        for marker in ("app-in-flight.sha", "web-in-flight.sha", "app-rollback-in-flight.sha", "web-pending.identity"):
            if (LOCK_DIR / marker).exists() or (LOCK_DIR / marker).is_symlink():
                raise SupportError("support_release_in_flight")
        try:
            with LOCK_PATH.open("rb") as handle:
                try:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    raise SupportError("support_release_lock_busy") from None
                self._lock_file = handle
                yield
        except SupportError:
            raise
        except OSError:
            raise SupportError("support_release_lock_unavailable") from None
        finally:
            self._lock_file = None

    @staticmethod
    def _assert_root() -> None:
        if os.geteuid() != 0:
            raise SupportError("support_privilege_invalid")

    @staticmethod
    def _assert_directory(path: Path, *, owner: str, group: str, mode: int) -> None:
        if pwd is None or grp is None:
            raise SupportError("support_platform_unsupported")
        try:
            info = path.lstat()
            actual_owner = pwd.getpwuid(info.st_uid).pw_name
            actual_group = grp.getgrgid(info.st_gid).gr_name
        except (OSError, KeyError):
            raise SupportError("support_state_directory_invalid") from None
        if not stat.S_ISDIR(info.st_mode) or actual_owner != owner or actual_group != group or stat.S_IMODE(info.st_mode) != mode:
            raise SupportError("support_state_directory_invalid")

    @staticmethod
    def _assert_file(path: Path, *, owner: str, group: str, mode: int, links: int) -> os.stat_result:
        if pwd is None or grp is None:
            raise SupportError("support_platform_unsupported")
        try:
            info = path.lstat()
            actual_owner = pwd.getpwuid(info.st_uid).pw_name
            actual_group = grp.getgrgid(info.st_gid).gr_name
        except (OSError, KeyError):
            raise SupportError("support_state_file_invalid") from None
        if (not stat.S_ISREG(info.st_mode) or actual_owner != owner or actual_group != group
                or stat.S_IMODE(info.st_mode) != mode or info.st_nlink != links):
            raise SupportError("support_state_file_invalid")
        return info

    @staticmethod
    def _run(args: list[str], *, input_data: bytes | None = None, cwd: Path | None = None,
             timeout: int = 60, code: str = "support_command_failed") -> subprocess.CompletedProcess[bytes]:
        try:
            result = subprocess.run(
                args, cwd=str(cwd or PROJECT_ROOT), input=input_data,
                capture_output=True, timeout=timeout,
                check=False, env={**os.environ, "LC_ALL": "C", "LANG": "C"},
            )
        except (OSError, subprocess.TimeoutExpired):
            raise SupportError(code) from None
        return _static_error(result, code)

    def _git(self, args: list[str], *, input_data: bytes | None = None,
             allow_failure: bool = False) -> tuple[int, bytes]:
        try:
            result = subprocess.run(
                ["git", *args], cwd=str(PROJECT_ROOT), input=input_data,
                capture_output=True, timeout=60,
                check=False, env={**os.environ, "LC_ALL": "C", "LANG": "C"},
            )
        except (OSError, subprocess.TimeoutExpired):
            raise SupportError("support_git_unavailable") from None
        if result.returncode != 0 and not allow_failure:
            raise SupportError("support_git_state_invalid")
        return result.returncode, result.stdout

    def _assert_host_repository(self) -> str:
        self._assert_root()
        try:
            host = socket.gethostname().split(".", 1)[0]
            root = Path.cwd().resolve(strict=True)
        except OSError:
            raise SupportError("support_identity_unavailable") from None
        if host != EXPECTED_HOST or root != PROJECT_ROOT:
            raise SupportError("support_identity_mismatch")
        _, remote_bytes = self._git(["remote", "get-url", "origin"])
        try:
            remote = remote_bytes.decode("ascii").strip()
        except UnicodeDecodeError:
            raise SupportError("support_remote_invalid") from None
        allowed = {
            f"https://github.com/{REPOSITORY}.git",
            f"ssh://github.com/{REPOSITORY}.git",
            f"git@github.com:{REPOSITORY}.git",
        }
        if remote not in allowed:
            raise SupportError("support_remote_invalid")
        return remote

    def _remote_main_sha(self) -> str:
        _, value = self._git(["ls-remote", "origin", "refs/heads/main"])
        try:
            lines = value.decode("ascii").splitlines()
        except UnicodeDecodeError:
            raise SupportError("support_remote_main_invalid") from None
        if len(lines) != 1:
            raise SupportError("support_remote_main_invalid")
        parts = lines[0].split("\t")
        if len(parts) != 2 or parts[1] != "refs/heads/main" or not HEX40.fullmatch(parts[0]):
            raise SupportError("support_remote_main_invalid")
        return parts[0]

    def _ref_sha(self) -> str | None:
        status, value = self._git(["show-ref", "--verify", "--hash", MAIN_REF], allow_failure=True)
        if status == 1 and not value.strip():
            return None
        if status != 0:
            raise SupportError("support_local_ref_invalid")
        try:
            sha = value.decode("ascii").strip()
        except UnicodeDecodeError:
            raise SupportError("support_local_ref_invalid") from None
        if not HEX40.fullmatch(sha):
            raise SupportError("support_local_ref_invalid")
        return sha

    @staticmethod
    def _assert_parent_directory(path: Path) -> None:
        current = path.parent
        while current != current.parent:
            try:
                info = current.lstat()
            except OSError:
                raise SupportError("support_target_directory_invalid") from None
            if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode) or info.st_uid != 0 or info.st_gid != 0:
                raise SupportError("support_target_directory_invalid")
            current = current.parent

    def target_state(self, name: str) -> dict[str, Any]:
        path = TARGET_PATHS[name]
        self._assert_parent_directory(path)
        try:
            before = path.lstat()
        except FileNotFoundError:
            return {"present": False}
        except OSError:
            raise SupportError("support_target_unreadable") from None
        try:
            owner = pwd.getpwuid(before.st_uid).pw_name
            group = grp.getgrgid(before.st_gid).gr_name
        except KeyError:
            raise SupportError("support_target_metadata_invalid") from None
        if (not stat.S_ISREG(before.st_mode) or owner != "root" or group != "root"
                or stat.S_IMODE(before.st_mode) != 0o755 or before.st_nlink != 1):
            raise SupportError("support_target_metadata_invalid")
        try:
            content = path.read_bytes()
            after = path.lstat()
        except OSError:
            raise SupportError("support_target_unreadable") from None
        if ((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
                != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)):
            raise SupportError("support_target_changed_during_read")
        return {
            "present": True,
            "sha256": _file_digest(content),
            "uid": before.st_uid,
            "gid": before.st_gid,
            "mode": stat.S_IMODE(before.st_mode),
            "links": before.st_nlink,
        }

    def _container_digest(self) -> str:
        ids_result = self._run(["docker", "ps", "-aq", "--no-trunc"], code="support_container_inventory_failed")
        ids_bytes = ids_result.stdout
        try:
            ids = ids_bytes.decode("ascii").splitlines()
        except UnicodeDecodeError:
            raise SupportError("support_container_inventory_invalid") from None
        if any(not OBJECT_ID.fullmatch(item) for item in ids) or len(ids) != len(set(ids)):
            raise SupportError("support_container_inventory_invalid")
        rows: list[dict[str, str]] = []
        if ids:
            inspect_result = self._run(["docker", "inspect", *sorted(ids)], code="support_container_inventory_failed")
            inspected = inspect_result.stdout
            try:
                records = json.loads(inspected)
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise SupportError("support_container_inventory_invalid") from None
            if not isinstance(records, list) or len(records) != len(ids):
                raise SupportError("support_container_inventory_invalid")
            for item in records:
                try:
                    container_id = item["Id"]
                    image_id = item["Image"]
                    state = item["State"]["Status"]
                    started = item["State"]["StartedAt"]
                except (KeyError, TypeError):
                    raise SupportError("support_container_inventory_invalid") from None
                if (not isinstance(container_id, str) or not isinstance(image_id, str)
                        or not isinstance(state, str) or not isinstance(started, str)
                        or container_id not in ids or not OBJECT_ID.fullmatch(container_id)
                        or not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id)
                        or state not in {"created", "running", "paused", "restarting", "removing", "exited", "dead"}
                        or not started or len(started) > 64):
                    raise SupportError("support_container_inventory_invalid")
                rows.append({"id": container_id, "image": image_id, "state": state, "started": started})
        if {row["id"] for row in rows} != set(ids):
            raise SupportError("support_container_inventory_invalid")
        rows.sort(key=lambda row: row["id"])
        return _file_digest(_canonical_json(rows))

    @staticmethod
    def _retirement_entry_metadata(path: Path, info: os.stat_result, *, kind: str,
                                   symlink_target: str | None = None) -> dict[str, Any]:
        if info.st_uid != 0 or info.st_gid != 0:
            raise SupportError("backup_retirement_target_owner_invalid")
        if kind == "directory":
            if not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700:
                raise SupportError("backup_retirement_target_mode_or_type_invalid")
        elif kind == "file":
            if (not stat.S_ISREG(info.st_mode)
                    or stat.S_IMODE(info.st_mode) not in {0o400, 0o600, 0o644, 0o700}
                    or info.st_nlink != 1):
                raise SupportError("backup_retirement_target_mode_or_type_invalid")
        elif kind == "symlink":
            if not stat.S_ISLNK(info.st_mode) or info.st_nlink != 1 or symlink_target is None:
                raise SupportError("backup_retirement_target_mode_or_type_invalid")
        else:
            raise SupportError("backup_retirement_target_mode_or_type_invalid")
        return {
            "kind": kind,
            "uid": info.st_uid,
            "gid": info.st_gid,
            "mode": stat.S_IMODE(info.st_mode),
            "links": info.st_nlink,
            "size": info.st_size,
            "mtime_ns": info.st_mtime_ns,
            "device": info.st_dev,
            "inode": info.st_ino,
            **({"target": symlink_target} if symlink_target is not None else {}),
        }

    def _retirement_mountpoints(self, root: Path) -> list[str]:
        try:
            contents = MOUNTINFO_PATH.read_text(encoding="utf-8", errors="surrogateescape")
        except (OSError, UnicodeError):
            raise SupportError("backup_retirement_mount_inventory_unavailable") from None
        try:
            return _mountinfo_mountpoints_under(root, contents)
        except (TypeError, ValueError):
            raise SupportError("backup_retirement_mount_inventory_invalid") from None

    def _assert_no_nested_mounts(self, root: Path) -> None:
        if self._retirement_mountpoints(root) or os.path.ismount(root):
            raise SupportError("backup_retirement_nested_mount")

    def _retirement_tree_state(self, root: Path, *, allow_symlinks: bool = False,
                               allowed_root_names: set[str] | None = None,
                               unexpected_root_category: str | None = None) -> dict[str, Any]:
        self._assert_parent_directory(root)
        try:
            root_info = root.lstat()
        except FileNotFoundError:
            return {"present": False, "entries": [], "nested_mounts": []}
        except OSError:
            raise SupportError("backup_retirement_target_unreadable") from None
        self._assert_no_nested_mounts(root)
        root_state = self._retirement_entry_metadata(root, root_info, kind="directory")
        entries: list[dict[str, Any]] = []
        pending = [(root, "")]
        root_names: set[str] = set()
        while pending:
            directory, prefix = pending.pop()
            try:
                children = sorted(os.scandir(directory), key=lambda entry: entry.name)
            except OSError:
                raise SupportError("backup_retirement_target_unreadable") from None
            for child in children:
                relative = f"{prefix}/{child.name}" if prefix else child.name
                if not prefix:
                    root_names.add(child.name)
                path = Path(child.path)
                try:
                    info = path.lstat()
                except OSError:
                    raise SupportError("backup_retirement_target_changed") from None
                if stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode):
                    if os.path.ismount(path):
                        raise SupportError("backup_retirement_nested_mount")
                    state = self._retirement_entry_metadata(path, info, kind="directory")
                    entries.append({"path": relative, **state})
                    pending.append((path, relative))
                elif stat.S_ISREG(info.st_mode):
                    if stat.S_IMODE(info.st_mode) not in {0o400, 0o600, 0o700}:
                        raise SupportError("backup_retirement_target_mode_or_type_invalid")
                    state = self._retirement_entry_metadata(path, info, kind="file")
                    entries.append({"path": relative, **state})
                elif stat.S_ISLNK(info.st_mode) and allow_symlinks:
                    try:
                        target = os.readlink(path)
                    except OSError:
                        raise SupportError("backup_retirement_target_changed") from None
                    state = self._retirement_entry_metadata(path, info, kind="symlink", symlink_target=target)
                    if relative == "current":
                        if re.fullmatch(r"releases/[0-9a-f]{40}", target) is None:
                            raise SupportError("backup_retirement_current_link_invalid")
                        releases = root / "releases"
                        try:
                            releases_info = releases.lstat()
                        except OSError:
                            raise SupportError("backup_retirement_current_link_invalid") from None
                        self._retirement_entry_metadata(releases, releases_info, kind="directory")
                        release = root / target
                        try:
                            release_info = release.lstat()
                        except OSError:
                            raise SupportError("backup_retirement_current_link_invalid") from None
                        self._retirement_entry_metadata(release, release_info, kind="directory")
                    elif re.fullmatch(r"releases/[0-9a-f]{40}/venv/lib64", relative):
                        if target != "lib":
                            raise SupportError("backup_retirement_target_mode_or_type_invalid")
                        library = path.with_name("lib")
                        try:
                            library_info = library.lstat()
                        except OSError:
                            raise SupportError("backup_retirement_target_changed") from None
                        self._retirement_entry_metadata(library, library_info, kind="directory")
                    else:
                        raise SupportError("backup_retirement_target_mode_or_type_invalid")
                    entries.append({"path": relative, **state})
                else:
                    raise SupportError("backup_retirement_target_mode_or_type_invalid")
                try:
                    after = path.lstat()
                except OSError:
                    raise SupportError("backup_retirement_target_changed") from None
                if ((info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid,
                     info.st_size, info.st_mtime_ns, info.st_nlink)
                        != (after.st_dev, after.st_ino, after.st_mode, after.st_uid, after.st_gid,
                            after.st_size, after.st_mtime_ns, after.st_nlink)):
                    raise SupportError("backup_retirement_target_changed")
        if allowed_root_names is not None and not root_names.issubset(allowed_root_names):
            error_code = BACKUP_RETIREMENT_UNEXPECTED_ROOT_CODES.get(unexpected_root_category or "")
            if error_code is None:
                raise SupportError("backup_retirement_inventory_invalid")
            raise SupportError(error_code)
        entries.sort(key=lambda item: item["path"])
        try:
            root_after = root.lstat()
        except OSError:
            raise SupportError("backup_retirement_target_changed") from None
        if ((root_info.st_dev, root_info.st_ino, root_info.st_mode, root_info.st_uid, root_info.st_gid,
             root_info.st_size, root_info.st_mtime_ns)
                != (root_after.st_dev, root_after.st_ino, root_after.st_mode, root_after.st_uid, root_after.st_gid,
                    root_after.st_size, root_after.st_mtime_ns)):
            raise SupportError("backup_retirement_target_changed")
        self._assert_no_nested_mounts(root)
        return {"present": True, "root": root_state, "entries": entries, "nested_mounts": []}

    def _retirement_file_state(self, path: Path, *, expected_mode: int) -> dict[str, Any]:
        self._assert_parent_directory(path)
        try:
            before = path.lstat()
        except FileNotFoundError:
            return {"present": False}
        except OSError:
            raise SupportError("backup_retirement_target_unreadable") from None
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != 0 or before.st_gid != 0
                or stat.S_IMODE(before.st_mode) != expected_mode or before.st_nlink != 1):
            raise SupportError("backup_retirement_target_mode_or_type_invalid")
        return {"present": True, **self._retirement_entry_metadata(path, before, kind="file")}

    @staticmethod
    def _backup_state_summary(state: dict[str, Any]) -> dict[str, int]:
        if state.get("present") is False:
            return {
                "encrypted_artifacts": 0, "partial_artifacts": 0,
                "catalog_files": 0, "files": 0, "bytes": 0,
            }
        entries = state.get("entries")
        if state.get("present") is not True or not isinstance(entries, list):
            raise SupportError("backup_retirement_state_inventory_invalid")
        uuid_pattern = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
        catalog_pattern = re.compile(
            rf"(?:day-[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}\.json(?:\.lock)?|{uuid_pattern}\.events(?:\.lock)?)"
        )
        artifact_pattern = re.compile(rf"{uuid_pattern}\.(?:pypb|building)")
        encrypted = partial = catalog = files = total_bytes = 0
        for entry in entries:
            if not isinstance(entry, dict):
                raise SupportError("backup_retirement_state_inventory_invalid")
            path = entry.get("path")
            kind = entry.get("kind")
            if path in {"catalog", "artifacts"} and kind == "directory":
                continue
            if not isinstance(path, str) or kind != "file":
                raise SupportError("backup_retirement_state_entry_unexpected")
            size = entry.get("size")
            if type(size) is not int or size < 0 or entry.get("mode") != 0o600:
                raise SupportError("backup_retirement_state_entry_unexpected")
            if path == "service.lock":
                pass
            elif path.startswith("catalog/") and catalog_pattern.fullmatch(path.removeprefix("catalog/")):
                catalog += 1
            elif path.startswith("artifacts/"):
                name = path.removeprefix("artifacts/")
                if not artifact_pattern.fullmatch(name):
                    raise SupportError("backup_retirement_state_entry_unexpected")
                if name.endswith(".pypb"):
                    encrypted += 1
                else:
                    partial += 1
            else:
                raise SupportError("backup_retirement_state_entry_unexpected")
            files += 1
            total_bytes += size
        return {
            "encrypted_artifacts": encrypted,
            "partial_artifacts": partial,
            "catalog_files": catalog,
            "files": files,
            "bytes": total_bytes,
        }

    def _retirement_unit_state(self, name: str) -> dict[str, str]:
        path = BACKUP_SYSTEMD_DIR / name
        file_state = self._retirement_file_state(path, expected_mode=0o644)
        try:
            result = subprocess.run(
                ["/usr/bin/systemctl", "show", "--no-pager", "--property=LoadState",
                 "--property=ActiveState", "--property=UnitFileState", "--property=FragmentPath",
                 "--property=DropInPaths", name],
                capture_output=True, timeout=15, check=False,
                env={**os.environ, "LC_ALL": "C", "LANG": "C"},
            )
        except (OSError, subprocess.TimeoutExpired):
            raise SupportError("backup_retirement_unit_state_unavailable") from None
        if result.returncode != 0:
            raise SupportError("backup_retirement_unit_state_unavailable")
        try:
            values = dict(line.split("=", 1) for line in result.stdout.decode("ascii").splitlines() if "=" in line)
        except UnicodeDecodeError:
            raise SupportError("backup_retirement_unit_state_invalid") from None
        load_state = values.get("LoadState", "")
        active_state = values.get("ActiveState", "")
        unit_file_state = values.get("UnitFileState", "")
        fragment_path = values.get("FragmentPath", "")
        drop_in_paths = values.get("DropInPaths", "")
        if (load_state not in {"loaded", "not-found"}
                or active_state not in {"inactive", "failed"}
                or unit_file_state not in {"", "disabled", "static", "indirect", "not-found"}
                or (fragment_path and fragment_path != str(BACKUP_SYSTEMD_DIR / name))
                or drop_in_paths):
            raise SupportError("backup_retirement_unit_state_invalid")
        if (not file_state["present"] and load_state == "not-found" and active_state == "inactive"
                and values.get("UnitFileState") == "" and not fragment_path):
            unit_file_state = "not-found"
        return {"file": "present" if file_state["present"] else "absent",
                "load": load_state, "active": active_state, "enabled": unit_file_state,
                "fragment": fragment_path}

    def _retirement_bridge_inventory(self, support_sha: str, operation: str, error_code: str) -> bytes:
        if operation not in {"handoff-witness-inventory", "handoff-recovery-inventory"}:
            raise SupportError("backup_retirement_witness_helper_invalid")
        self._assert_file(BRIDGE_PATH, owner="root", group="root", mode=0o755, links=1)
        _, expected_bytes = self._git(["rev-parse", f"{support_sha}:scripts/production_app_compose_bridge.py"])
        actual_result = self._run(["git", "hash-object", "--", str(BRIDGE_PATH)],
                                  code=error_code)
        try:
            expected = expected_bytes.decode("ascii").strip()
            actual = actual_result.stdout.decode("ascii").strip()
        except UnicodeDecodeError:
            raise SupportError("backup_retirement_witness_helper_invalid") from None
        if not HEX40.fullmatch(expected) or actual != expected:
            raise SupportError("backup_retirement_witness_helper_mismatch")
        mode = "rollback-inventory" if operation == "handoff-recovery-inventory" else "inventory"
        result = self._run(
            [str(BRIDGE_PATH), "--mode", mode, "--sha", support_sha, operation],
            timeout=180, code=error_code,
        )
        return result.stdout

    def _retirement_witness_state(self, support_sha: str) -> dict[str, Any]:
        output = self._retirement_bridge_inventory(
            support_sha, "handoff-witness-inventory", "backup_retirement_witness_inventory_failed",
        )
        return _parse_retirement_witness_inventory(output)

    def _retirement_recovery_state(self, support_sha: str) -> dict[str, Any]:
        output = self._retirement_bridge_inventory(
            support_sha, "handoff-recovery-inventory", "backup_retirement_picker_free_inventory_failed",
        )
        return _parse_picker_free_runtime_inventory(output)

    def _retirement_container_state(self, support_sha: str) -> tuple[
            str, str, list[dict[str, str]], dict[str, Any], dict[str, Any]]:
        recovery_state = self._retirement_recovery_state(support_sha)
        witness_state = self._retirement_witness_state(support_sha)
        active_ids = set(witness_state["active_ids"])
        recovery_active_ids = set(recovery_state["active_ids"])
        if active_ids != recovery_active_ids:
            raise SupportError("backup_retirement_picker_free_runtime_changed")
        recovery_services = {value["container_id"]: value for value in recovery_state["services"].values()}
        registered_witnesses = {record["id"]: record for record in witness_state["witnesses"]
                                if record["registered"]}
        result = self._run(["docker", "ps", "-aq", "--no-trunc"], code="backup_retirement_container_inventory_failed")
        try:
            ids = result.stdout.decode("ascii").splitlines()
        except UnicodeDecodeError:
            raise SupportError("backup_retirement_container_inventory_invalid") from None
        if any(not OBJECT_ID.fullmatch(item) for item in ids) or len(ids) != len(set(ids)):
            raise SupportError("backup_retirement_container_inventory_invalid")
        witness_ids = {record["id"] for record in witness_state["witnesses"]}
        if not set(witness_state["active_ids"]).issubset(ids) or not witness_ids.issubset(ids):
            raise SupportError("backup_retirement_container_inventory_changed")
        if not ids:
            raise SupportError("backup_retirement_container_inventory_changed")
        inspected = self._run(["docker", "inspect", *sorted(ids)], code="backup_retirement_container_inventory_failed")
        try:
            records = json.loads(inspected.stdout)
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise SupportError("backup_retirement_container_inventory_invalid") from None
        if not isinstance(records, list) or len(records) != len(ids):
            raise SupportError("backup_retirement_container_inventory_invalid")
        config_source = str(PICKER_CONFIG_PATH)
        config_target = "/run/secrets/google-drive-picker-config.json"
        rows: list[dict[str, str]] = []
        picker_mounts: list[dict[str, str]] = []
        verified_witness_ids: set[str] = set()
        for record in records:
            if not isinstance(record, dict) or not isinstance(record.get("Mounts"), list):
                raise SupportError("backup_retirement_container_inventory_invalid")
            try:
                container_id = record["Id"]
                image_id = record["Image"]
                state = record["State"]["Status"]
                started = record["State"]["StartedAt"]
                state_running = record["State"]["Running"]
            except (KeyError, TypeError):
                raise SupportError("backup_retirement_container_inventory_invalid") from None
            if (not isinstance(container_id, str) or not isinstance(image_id, str)
                    or not isinstance(state, str) or not isinstance(started, str)
                    or type(state_running) is not bool
                    or container_id not in ids or not OBJECT_ID.fullmatch(container_id)
                    or not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id)
                    or state not in {"created", "running", "paused", "restarting", "removing", "exited", "dead"}
                    or not started or len(started) > 64):
                raise SupportError("backup_retirement_container_inventory_invalid")
            recovery_service = recovery_services.get(container_id)
            if recovery_service and (image_id != recovery_service["image_id"] or state != "running"
                    or state_running is not True or not isinstance(record["State"].get("Health"), dict)
                    or record["State"]["Health"].get("Status") != "healthy"):
                raise SupportError("backup_retirement_picker_free_runtime_changed")
            witness = registered_witnesses.get(container_id)
            is_verified_witness = bool(witness and container_id not in active_ids
                                       and _retirement_witness_record_matches(record, witness))
            if is_verified_witness:
                verified_witness_ids.add(container_id)
            rows.append({"id": container_id, "image": image_id, "state": state, "started": started})
            mount_rows: list[dict[str, Any]] = []
            for mount in record["Mounts"]:
                if not isinstance(mount, dict):
                    raise SupportError("backup_retirement_container_inventory_invalid")
                source = mount.get("Source")
                target = mount.get("Destination")
                mount_type = mount.get("Type")
                read_write = mount.get("RW")
                if (not isinstance(source, str) or len(source) > 4096
                        or not isinstance(target, str) or not target or len(target) > 4096
                        or not isinstance(mount_type, str)
                        or mount_type not in {"bind", "volume", "tmpfs"}
                        or type(read_write) is not bool):
                    raise SupportError("backup_retirement_container_inventory_invalid")
                mount_rows.append({
                    "type": mount_type, "source": source, "target": target, "rw": read_write,
                })
                if (_retirement_mount_path_overlaps(source, config_source)
                        or _retirement_mount_path_overlaps(target, config_target)):
                    if (not _safe_retirement_mount_path(source)
                            or not _safe_retirement_mount_path(target)):
                        raise SupportError("backup_retirement_container_inventory_invalid")
                    if is_verified_witness:
                        continue
                    config = record.get("Config")
                    labels = config.get("Labels") if isinstance(config, dict) else None
                    labels = labels if isinstance(labels, dict) else {}
                    service = labels.get("com.docker.compose.service")
                    config_files = labels.get("com.docker.compose.project.config_files")
                    if (not isinstance(service, str)
                            or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", service)):
                        service = "unknown"
                    if (not isinstance(config_files, str)
                            or not re.fullmatch(r"[A-Za-z0-9_./,-]{1,1024}", config_files)):
                        config_files = "unknown"
                    picker_mounts.append({
                        "container": container_id[:12],
                        "source": source,
                        "target": target,
                        "service": service,
                        "compose_files": config_files,
                    })
            rows[-1]["mounts"] = _canonical_json(sorted(
                mount_rows, key=lambda item: (item["target"], item["type"], item["source"], item["rw"]),
            )).decode("utf-8")
        if {row["id"] for row in rows} != set(ids):
            raise SupportError("backup_retirement_container_inventory_invalid")
        rows.sort(key=lambda row: row["id"])
        picker_mounts.sort(key=lambda item: (item["container"], item["source"], item["target"]))
        witness_summary = {
            "registered": witness_state["registered"],
            "fingerprint": witness_state["fingerprint"],
            "inventory_count": witness_state["witness_count"],
            "registered_count": len(registered_witnesses),
            "active_count": len(active_ids),
            "verified_count": len(verified_witness_ids),
        }
        return (_file_digest(_canonical_json(rows)), "present" if picker_mounts else "absent",
                picker_mounts, witness_summary, recovery_state)

    @staticmethod
    def _retirement_health_state() -> dict[str, str]:
        result: dict[str, str] = {}
        for name, url in PUBLIC_HEALTH_URLS.items():
            try:
                with urlopen(url, timeout=12) as response:
                    result[name] = "healthy" if 200 <= response.status < 300 else "unhealthy"
            except (OSError, URLError, TimeoutError):
                result[name] = "unavailable"
        return result

    def collect_backup_retirement_snapshot(self, support_sha: str,
                                           connection_binding: str) -> dict[str, Any]:
        _safe_sha(support_sha, HEX40, "support_sha_invalid")
        _safe_sha(connection_binding, HEX64, "support_connection_invalid")
        remote = self._assert_host_repository()
        if self._remote_main_sha() != support_sha:
            raise SupportError("support_main_changed")
        _, status = self._git(["status", "--porcelain"])
        if status.strip():
            raise SupportError("backup_retirement_checkout_dirty")
        state_directory_state, _ = self.state_directory_status()
        backup_directory_state, _ = self.backup_directory_status()
        runtime = self._retirement_tree_state(
            BACKUP_RUNTIME_DIR, allow_symlinks=True,
            allowed_root_names={"current", "releases", "rollback", "install-journal.json"},
            unexpected_root_category="runtime",
        )
        config = self._retirement_tree_state(
            BACKUP_CONFIG_DIR, allowed_root_names={"destination.json", "keyring.json", "source.json"},
            unexpected_root_category="config",
        )
        state = self._retirement_tree_state(
            BACKUP_STATE_DIR, allowed_root_names={"artifacts", "catalog", "service.lock"},
            unexpected_root_category="state",
        )
        state_summary = self._backup_state_summary(state)
        units = {name: self._retirement_unit_state(name) for name in BACKUP_UNITS}
        try:
            with os.scandir(BACKUP_SYSTEMD_DIR) as entries:
                unit_related_names = {
                    entry.name for entry in entries if entry.name.startswith("pyp-platform-backup.")
                }
        except OSError:
            raise SupportError("backup_retirement_unit_inventory_unavailable") from None
        if unit_related_names - set(BACKUP_UNITS):
            raise SupportError("backup_retirement_unexpected_unit_entry")
        picker = self._retirement_file_state(PICKER_CONFIG_PATH, expected_mode=0o400)
        containers_sha256, picker_mount, picker_mount_details, picker_witnesses, picker_free_recovery = (
            self._retirement_container_state(support_sha))
        return {
            "host": EXPECTED_HOST,
            "repository": remote,
            "support_sha": support_sha,
            "remote_main_sha": support_sha,
            "connection_binding": connection_binding,
            "checkout_clean": True,
            "support_state_directory": state_directory_state,
            "support_receipt_directory": backup_directory_state,
            "runtime": runtime,
            "config": config,
            "state": state,
            "state_summary": state_summary,
            "units": units,
            "picker_config": picker,
            "picker_mount": picker_mount,
            "picker_mount_details": picker_mount_details,
            "picker_witnesses": picker_witnesses,
            "picker_free_recovery": picker_free_recovery,
            "containers_sha256": containers_sha256,
            "health": self._retirement_health_state(),
            "incomplete_install": bool(
                runtime["present"] and any(
                    item["path"] == "install-journal.json"
                    or item["path"].startswith("releases/.staging-")
                    or re.fullmatch(r"\.current-[0-9a-f]{40}", item["path"]) is not None
                    for item in runtime["entries"]
                )
            ),
        }

    @staticmethod
    def _backup_capacity_docker_args(*arguments: str) -> list[str]:
        return ["docker", "--host", CAPACITY_DOCKER_SOCKET, *arguments]

    def _assert_backup_capacity_docker_local_context(self) -> None:
        endpoint_result = self._run(
            ["docker", "context", "inspect", "default", "--format", "{{.Endpoints.docker.Host}}"],
            timeout=10, code="backup_capacity_docker_context_unavailable",
        )
        try:
            endpoint = endpoint_result.stdout.decode("ascii").strip()
        except UnicodeDecodeError:
            raise SupportError("backup_capacity_docker_endpoint_invalid") from None
        if endpoint != CAPACITY_DOCKER_SOCKET:
            raise SupportError("backup_capacity_docker_endpoint_not_local")

    def collect_backup_capacity_snapshot(self, support_sha: str,
                                         connection_binding: str) -> dict[str, Any]:
        _safe_sha(support_sha, HEX40, "support_sha_invalid")
        _safe_sha(connection_binding, HEX64, "support_connection_invalid")
        self._assert_host_repository()
        if self._remote_main_sha() != support_sha:
            raise SupportError("support_main_changed")
        _, status = self._git(["status", "--porcelain"])
        if status.strip():
            raise SupportError("backup_capacity_checkout_dirty")

        try:
            cpu_count = os.cpu_count()
            loads = os.getloadavg()
            architecture = {
                "x86_64": "amd64", "amd64": "amd64",
                "aarch64": "arm64", "arm64": "arm64",
            }.get(platform.machine().lower(), "other")
            memory_total_bytes, memory_available_bytes = _parse_capacity_meminfo(
                Path("/proc/meminfo").read_bytes(),
            )
        except SupportError:
            raise
        except (OSError, AttributeError, ValueError):
            raise SupportError("backup_capacity_host_measurement_unavailable") from None
        if (type(cpu_count) is not int or cpu_count < 1 or len(loads) != 3
                or any(not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0
                       for value in loads)):
            raise SupportError("backup_capacity_host_measurement_unavailable")
        load_milli = [round(value * 1000) for value in loads]

        self._assert_backup_capacity_docker_local_context()
        root_result = self._run(
            self._backup_capacity_docker_args("info", "--format", "{{.DockerRootDir}}"),
            timeout=20, code="backup_capacity_docker_root_unavailable",
        )
        try:
            root_text = root_result.stdout.decode("utf-8").strip()
            if (not root_text or not posixpath.isabs(root_text)
                    or any(not character.isprintable() for character in root_text)):
                raise ValueError
            filesystem = os.statvfs(root_text)
            root_block_bytes = filesystem.f_frsize or filesystem.f_bsize
            root_total_bytes = int(filesystem.f_blocks * root_block_bytes)
            root_available_bytes = int(filesystem.f_bavail * root_block_bytes)
            root_total_inodes = int(filesystem.f_files)
            root_available_inodes = int(filesystem.f_favail)
        except (OSError, UnicodeDecodeError, ValueError, AttributeError):
            raise SupportError("backup_capacity_docker_root_unavailable") from None
        if (root_block_bytes <= 0 or root_total_bytes <= 0
                or not 0 <= root_available_bytes <= root_total_bytes
                or root_total_inodes < 0 or not 0 <= root_available_inodes <= root_total_inodes):
            raise SupportError("backup_capacity_docker_root_unavailable")

        container_states = _parse_capacity_container_states(self._run(
            self._backup_capacity_docker_args("ps", "--all", "--format", "{{.State}}"),
            timeout=20, code="backup_capacity_container_inventory_unavailable",
        ).stdout)
        docker_ports = _parse_capacity_ports(self._run(
            self._backup_capacity_docker_args("ps", "--all", "--format", "{{.Ports}}"),
            timeout=20, code="backup_capacity_port_inventory_unavailable",
        ).stdout)
        volume_count = _parse_capacity_counted_output(self._run(
            self._backup_capacity_docker_args("volume", "ls", "--quiet"),
            timeout=20, code="backup_capacity_resource_inventory_unavailable",
        ).stdout, volume=True)
        network_count = _parse_capacity_counted_output(self._run(
            self._backup_capacity_docker_args("network", "ls", "--quiet"),
            timeout=20, code="backup_capacity_resource_inventory_unavailable",
        ).stdout, volume=False)
        listeners = _parse_capacity_host_listeners(self._run(
            ["ss", "-H", "-lntu"], timeout=20,
            code="backup_capacity_listener_inventory_unavailable",
        ).stdout)

        postgres_ids = _parse_capacity_container_ids(self._run(
            self._backup_capacity_docker_args("ps", "--all", "--quiet",
                                               "--filter", "label=com.docker.compose.project=markina-gallery",
                                               "--filter", "label=com.docker.compose.service=db"),
            timeout=20, code="backup_capacity_postgres_inventory_unavailable",
        ).stdout)
        if not postgres_ids:
            postgres_state, postgres_health = "absent", "unavailable"
            postgres_version, version_status = "unavailable", "unavailable"
        elif len(postgres_ids) > 1:
            postgres_state, postgres_health = "ambiguous", "unavailable"
            postgres_version, version_status = "unavailable", "unavailable"
        else:
            observed_state = self._run(
                self._backup_capacity_docker_args("inspect", "--format",
                                                  (
                     '{{index .Config.Labels "com.docker.compose.project"}}|'
                     '{{index .Config.Labels "com.docker.compose.service"}}|'
                     '{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}'
                 ),
                                                  postgres_ids[0]),
                timeout=20, code="backup_capacity_postgres_inventory_unavailable",
            ).stdout
            postgres_state, postgres_health = _parse_capacity_postgres_state(observed_state)
            postgres_version, version_status = "unavailable", "unavailable"
            if postgres_state == "running" and postgres_health == "healthy":
                try:
                    version_output = self._run(
                        self._backup_capacity_docker_args("exec", "--user", "postgres",
                                                          postgres_ids[0], "sh", "-c",
                                                          (
                             'unset PGPASSWORD; exec psql --no-psqlrc --tuples-only --no-align '
                             '--set=ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" '
                             '--command "SHOW server_version"'
                                                          )),
                        timeout=15, code="backup_capacity_postgres_version_unavailable",
                    ).stdout
                    postgres_version = _parse_capacity_postgres_version(version_output)
                    version_status = "verified"
                except SupportError:
                    postgres_version, version_status = "unavailable", "unavailable"

        postgres = {
            "container_count": len(postgres_ids),
            "state": postgres_state,
            "health": postgres_health,
            "server_version": postgres_version,
            "version_status": version_status,
        }
        complete = (postgres_state == "running" and postgres_health == "healthy"
                    and version_status == "verified")
        return {
            "schema": "pyp-backup-capacity-inventory-v1",
            "support_sha": support_sha,
            "connection_binding": connection_binding,
            "collected_at": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "architecture": architecture,
            "cpu_count": cpu_count,
            "cpu_load_milli": load_milli,
            "memory_total_bytes": memory_total_bytes,
            "memory_available_bytes": memory_available_bytes,
            "docker": {
                "container_states": container_states,
                "volume_count": volume_count,
                "network_count": network_count,
                "published_host_ports": docker_ports,
                "listening_tcp_ports": listeners["tcp"],
                "listening_udp_ports": listeners["udp"],
                "root_total_bytes": root_total_bytes,
                "root_available_bytes": root_available_bytes,
                "root_total_inodes": root_total_inodes,
                "root_available_inodes": root_available_inodes,
            },
            "postgres": postgres,
            "completeness": "complete" if complete else "partial",
            "assessment": "review_required",
        }

    def remove_backup_retirement_targets(self) -> None:
        self._assert_root()
        try:
            directories = (BACKUP_CONFIG_DIR, BACKUP_STATE_DIR, BACKUP_RUNTIME_DIR)
            # Check every deletion tree before the first filesystem or unit mutation.
            for directory in directories:
                self._assert_no_nested_mounts(directory)
            # A timer remains disabled and the service remains stopped. No
            # container or database command is issued by this removal.
            for directory in directories:
                if directory.exists() and not directory.is_symlink():
                    self._assert_no_nested_mounts(directory)
                    shutil.rmtree(directory)
            for name in BACKUP_UNITS:
                (BACKUP_SYSTEMD_DIR / name).unlink(missing_ok=True)
            self._run(["/usr/bin/systemctl", "daemon-reload"], code="backup_retirement_systemd_reload_failed")
            PICKER_CONFIG_PATH.unlink(missing_ok=True)
        except SupportError:
            raise
        except OSError:
            raise SupportError("backup_retirement_partial") from None

    def collect_snapshot(self, support_sha: str, connection_binding: str) -> dict[str, Any]:
        _safe_sha(support_sha, HEX40, "support_sha_invalid")
        _safe_sha(connection_binding, HEX64, "support_connection_invalid")
        remote = self._assert_host_repository()
        remote_sha = self._remote_main_sha()
        if remote_sha != support_sha:
            raise SupportError("support_main_changed")
        state_directory_state, state_directory_diagnostics = self.state_directory_status()
        backup_directory_state, backup_directory_diagnostics = self.backup_directory_status()
        return {
            "host": EXPECTED_HOST,
            "repository": remote,
            "support_sha": support_sha,
            "remote_main_sha": remote_sha,
            "connection_binding": connection_binding,
            "origin_main_ref": self._ref_sha(),
            "bridge": self.target_state("bridge"),
            "wrapper": self.target_state("wrapper"),
            "state_directory_state": state_directory_state,
            "state_directory_diagnostics": state_directory_diagnostics,
            "backup_directory_state": backup_directory_state,
            "backup_directory_diagnostics": backup_directory_diagnostics,
            "containers_sha256": self._container_digest(),
        }

    def _refs_digest(self) -> str:
        _, data = self._git(["for-each-ref", "--format=%(refname) %(objectname)"])
        return _file_digest(data)

    def refs_digest(self) -> str:
        return self._refs_digest()

    def load_candidates(self, support_sha: str) -> dict[str, dict[str, Any]]:
        refs_before = self._refs_digest()
        remote_before = self._remote_main_sha()
        if remote_before != support_sha:
            raise SupportError("support_main_changed")
        self._git(["fetch", "--no-tags", "--no-write-fetch-head", "--refmap=", "origin", "refs/heads/main"])
        if self._refs_digest() != refs_before:
            raise SupportError("support_fetch_changed_refs")
        if self._remote_main_sha() != support_sha:
            raise SupportError("support_main_changed")
        result: dict[str, dict[str, Any]] = {}
        for name in TARGETS:
            source = TARGET_SOURCES[name]
            _, blob_value = self._git(["rev-parse", f"{support_sha}:{source}"])
            try:
                blob = blob_value.decode("ascii").strip()
            except UnicodeDecodeError:
                raise SupportError("support_candidate_invalid") from None
            if not re.fullmatch(r"[0-9a-f]{40,64}", blob):
                raise SupportError("support_candidate_invalid")
            _, content = self._git(["cat-file", "blob", f"{support_sha}:{source}"])
            _, actual_blob_value = self._git(["hash-object", "--stdin"], input_data=content)
            if actual_blob_value.decode("ascii").strip() != blob:
                raise SupportError("support_candidate_invalid")
            result[name] = {"blob": blob, "content": content, "sha256": _file_digest(content),
                            "state": {"present": True, "sha256": _file_digest(content),
                                      "uid": 0, "gid": 0, "mode": 0o755, "links": 1}}
        return result

    @staticmethod
    def _validate_wrapper_content(content: bytes) -> None:
        result = LocalSupportHost._run(["bash", "-n"], input_data=content, code="support_wrapper_syntax_invalid")
        _ = result
        try:
            smoke = subprocess.run(
                ["sudo", "-n", "-H", "-u", "ubuntu", "env", "SSH_ORIGINAL_COMMAND=id", "bash", "-s"],
                input=content, capture_output=True, timeout=30, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise SupportError("support_wrapper_allowlist_check_failed") from None
        output = smoke.stdout + smoke.stderr
        if smoke.returncode == 0 or re.search(rb"\buid=\d+", output) or re.search(rb"\bgid=\d+", output):
            raise SupportError("support_wrapper_arbitrary_command_accepted")

    @staticmethod
    def _validate_bridge_content(content: bytes) -> None:
        try:
            compile(content.decode("utf-8"), "production_app_compose_bridge.py", "exec")
        except (UnicodeDecodeError, SyntaxError, ValueError):
            raise SupportError("support_bridge_syntax_invalid") from None

    def validate_candidates(self, candidates: dict[str, dict[str, Any]]) -> None:
        self._validate_bridge_content(candidates["bridge"]["content"])
        self._validate_wrapper_content(candidates["wrapper"]["content"])

    @staticmethod
    def _fixed_directory_status(path: Path, *, mode: int, parent_mode: int | None = None,
                                check_parent_chain: bool = False) -> tuple[str, list[str]]:
        parent = path.parent
        current = parent
        while True:
            try:
                info = current.lstat()
            except FileNotFoundError:
                return "parent_invalid", ["parent_invalid"]
            except OSError:
                return "unavailable", ["unavailable"]
            expected_parent_mode = parent_mode if current == parent else None
            if (not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode)
                    or info.st_uid != 0 or info.st_gid != 0
                    or (expected_parent_mode is not None
                        and stat.S_IMODE(info.st_mode) != expected_parent_mode)):
                return "parent_invalid", ["parent_invalid"]
            if not check_parent_chain or current == current.parent:
                break
            current = current.parent
        try:
            target = path.lstat()
        except FileNotFoundError:
            return "creatable", ["creatable"]
        except OSError:
            return "unavailable", ["unavailable"]
        if stat.S_ISLNK(target.st_mode):
            return "directory_invalid", ["target_symlink"]
        diagnostics = []
        if not stat.S_ISDIR(target.st_mode):
            diagnostics.append("target_type_invalid")
        if target.st_uid != 0:
            diagnostics.append("target_owner_invalid")
        if target.st_gid != 0:
            diagnostics.append("target_group_invalid")
        if stat.S_IMODE(target.st_mode) != mode:
            diagnostics.append("target_mode_invalid")
        diagnostics.sort(key=TARGET_DIRECTORY_DIAGNOSTIC_ORDER.index)
        if diagnostics:
            return "directory_invalid", diagnostics
        return "ready", ["ready"]

    @staticmethod
    def _fixed_directory_state(path: Path, *, mode: int, parent_mode: int | None = None,
                               check_parent_chain: bool = False) -> str:
        state, _diagnostics = LocalSupportHost._fixed_directory_status(
            path, mode=mode, parent_mode=parent_mode, check_parent_chain=check_parent_chain,
        )
        return state

    @staticmethod
    def state_directory_status() -> tuple[str, list[str]]:
        return LocalSupportHost._fixed_directory_status(
            STATE_DIR, mode=0o700, check_parent_chain=True,
        )

    @staticmethod
    def backup_directory_status() -> tuple[str, list[str]]:
        return LocalSupportHost._fixed_directory_status(
            BACKUPS_DIR, mode=0o700, parent_mode=0o755,
        )

    @staticmethod
    def state_directory_state() -> str:
        return LocalSupportHost.state_directory_status()[0]

    @staticmethod
    def backup_directory_state() -> str:
        return LocalSupportHost.backup_directory_status()[0]

    def repair_backup_directory_mode(self) -> None:
        """Set the fixed backup directory to 0700 through a verified directory fd."""
        if (os.name != "posix" or not hasattr(os, "O_DIRECTORY") or not hasattr(os, "O_NOFOLLOW")
                or not hasattr(os, "fchmod")):
            raise SupportError("support_platform_unsupported")

        parent_fd: int | None = None
        target_fd: int | None = None
        mutation_attempted = False

        def valid_parent(info: os.stat_result) -> bool:
            return (stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)
                    and info.st_uid == 0 and info.st_gid == 0
                    and stat.S_IMODE(info.st_mode) == 0o755)

        def valid_target(info: os.stat_result) -> bool:
            return (stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)
                    and info.st_uid == 0 and info.st_gid == 0
                    and stat.S_IMODE(info.st_mode) != 0o700)

        def same_object(left: os.stat_result, right: os.stat_result) -> bool:
            return left.st_dev == right.st_dev and left.st_ino == right.st_ino

        try:
            if self.backup_directory_status() != ("directory_invalid", ["target_mode_invalid"]):
                raise SupportError("support_backup_directory_invalid")

            parent_before = BACKUPS_DIR.parent.lstat()
            if not valid_parent(parent_before):
                raise SupportError("support_backup_directory_invalid")
            parent_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
            parent_fd = os.open(BACKUPS_DIR.parent, parent_flags)
            parent_open = os.fstat(parent_fd)
            if not valid_parent(parent_open) or not same_object(parent_before, parent_open):
                raise SupportError("support_backup_directory_invalid")

            target_before = os.stat(BACKUPS_DIR.name, dir_fd=parent_fd, follow_symlinks=False)
            if not valid_target(target_before):
                raise SupportError("support_backup_directory_invalid")
            target_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
            target_fd = os.open(BACKUPS_DIR.name, target_flags, dir_fd=parent_fd)
            target_open = os.fstat(target_fd)
            if not valid_target(target_open) or not same_object(target_before, target_open):
                raise SupportError("support_backup_directory_invalid")

            # Revalidate both fixed names immediately before the only mutation.
            parent_current = BACKUPS_DIR.parent.lstat()
            target_current = os.stat(BACKUPS_DIR.name, dir_fd=parent_fd, follow_symlinks=False)
            if (not valid_parent(parent_current) or not same_object(parent_open, parent_current)
                    or not valid_target(target_current) or not same_object(target_open, target_current)
                    or self.backup_directory_status() != ("directory_invalid", ["target_mode_invalid"])):
                raise SupportError("support_backup_directory_invalid")

            mutation_attempted = True
            os.fchmod(target_fd, 0o700)

            parent_after = BACKUPS_DIR.parent.lstat()
            target_after = os.stat(BACKUPS_DIR.name, dir_fd=parent_fd, follow_symlinks=False)
            target_open_after = os.fstat(target_fd)
            if (not valid_parent(parent_after) or not same_object(parent_open, parent_after)
                    or not stat.S_ISDIR(target_open_after.st_mode)
                    or stat.S_ISLNK(target_open_after.st_mode)
                    or target_open_after.st_uid != 0 or target_open_after.st_gid != 0
                    or stat.S_IMODE(target_open_after.st_mode) != 0o700
                    or not same_object(target_open, target_open_after)
                    or not stat.S_ISDIR(target_after.st_mode) or stat.S_ISLNK(target_after.st_mode)
                    or target_after.st_uid != 0 or target_after.st_gid != 0
                    or stat.S_IMODE(target_after.st_mode) != 0o700
                    or not same_object(target_open, target_after)):
                raise SupportError("support_backup_mode_unverified")
        except SupportError:
            if mutation_attempted:
                raise SupportError("support_backup_mode_unverified") from None
            raise
        except BaseException:  # noqa: BLE001 - the fixed CLI must not expose host details.
            if mutation_attempted:
                raise SupportError("support_backup_mode_unverified") from None
            raise SupportError("support_backup_directory_invalid") from None
        finally:
            for descriptor in (target_fd, parent_fd):
                if descriptor is not None:
                    try:
                        os.close(descriptor)
                    except OSError:
                        pass

    def ensure_state_directories(self) -> None:
        state = self.state_directory_state()
        if state == "creatable":
            try:
                STATE_DIR.mkdir(mode=0o700)
            except FileExistsError:
                pass
            except OSError:
                raise SupportError("support_state_directory_invalid") from None
            state = self.state_directory_state()
        if state != "ready":
            raise SupportError("support_state_directory_invalid")

    def check_no_staging(self) -> None:
        paths = []
        for path in TARGET_PATHS.values():
            for phase in ("prepare", "prepare-rollback", "restore", "restore-rollback"):
                paths.append(path.parent / f".{path.name}.support-{phase}.new")
        for path in paths:
            if path.exists() or path.is_symlink():
                raise SupportError("support_staging_exists")

    def preserve_targets(self, snapshot: dict[str, Any], operation_id: str, label: str) -> dict[str, str | None]:
        self.ensure_state_directories()
        self._ensure_backups_directory()
        result: dict[str, str | None] = {}
        for name in TARGETS:
            state = snapshot[name]
            if not state["present"]:
                result[name] = None
                continue
            data = self._read_target_exact(name, state)
            filename = f"preflight-support-{label}-{operation_id}-{name}"
            destination = BACKUPS_DIR / filename
            try:
                descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
                with os.fdopen(descriptor, "wb") as handle:
                    os.fchown(handle.fileno(), 0, 0)
                    os.fchmod(handle.fileno(), 0o600)
                    handle.write(data)
                    handle.flush()
                    os.fsync(handle.fileno())
            except FileExistsError:
                raise SupportError("support_backup_exists") from None
            except OSError:
                raise SupportError("support_backup_write_failed") from None
            self._fsync_directory(BACKUPS_DIR)
            self._assert_file(destination, owner="root", group="root", mode=0o600, links=1)
            if _file_digest(destination.read_bytes()) != state["sha256"]:
                raise SupportError("support_backup_verification_failed")
            result[name] = filename
        return result

    @staticmethod
    def _ensure_backups_directory(*, create: bool = True) -> None:
        state = LocalSupportHost.backup_directory_state()
        if state == "creatable" and create:
            try:
                BACKUPS_DIR.mkdir(mode=0o700)
            except FileExistsError:
                pass
            except OSError:
                raise SupportError("support_backup_directory_invalid") from None
            state = LocalSupportHost.backup_directory_state()
        if state != "ready":
            raise SupportError("support_backup_directory_invalid")

    @staticmethod
    def _fsync_directory(path: Path) -> None:
        try:
            descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        except OSError:
            raise SupportError("support_durability_failed") from None

    def create_receipt(self, payload: dict[str, Any]) -> str:
        self.ensure_state_directories()
        operation_id = payload.get("operation_id")
        kind = payload.get("kind")
        if not isinstance(operation_id, str) or not re.fullmatch(r"[0-9a-f]{32}", operation_id):
            raise SupportError("support_receipt_invalid")
        if kind not in {
            "preparation-intent", "preparation-complete", "restoration-intent", "restoration-complete",
            "backup-runtime-retirement-intent", "backup-runtime-retirement-complete",
            "backup-runtime-retirement-incomplete",
        }:
            raise SupportError("support_receipt_invalid")
        filename = f"preflight-support-{kind}-{operation_id}.json"
        destination = STATE_DIR / filename
        staging = STATE_DIR / f".{filename}.new"
        content = _canonical_json(payload) + b"\n"
        try:
            descriptor = os.open(staging, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
            with os.fdopen(descriptor, "wb") as handle:
                os.fchown(handle.fileno(), 0, 0)
                os.fchmod(handle.fileno(), 0o600)
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.link(staging, destination, follow_symlinks=False)
            os.unlink(staging)
            self._fsync_directory(STATE_DIR)
        except FileExistsError:
            raise SupportError("support_receipt_or_staging_exists") from None
        except OSError:
            raise SupportError("support_receipt_write_failed") from None
        self._assert_file(destination, owner="root", group="root", mode=0o600, links=1)
        if destination.read_bytes() != content:
            raise SupportError("support_receipt_verification_failed")
        return _file_digest(content)

    def read_receipt(self, receipt_sha256: str) -> dict[str, Any]:
        _safe_sha(receipt_sha256, HEX64, "support_receipt_invalid")
        self._assert_directory(STATE_DIR, owner="root", group="root", mode=0o700)
        matches: list[dict[str, Any]] = []
        try:
            files = list(STATE_DIR.iterdir())
        except OSError:
            raise SupportError("support_receipt_invalid") from None
        for path in files:
            if path.name.startswith(".preflight-support-"):
                raise SupportError("support_receipt_invalid")
            if not path.name.startswith("preflight-support-"):
                continue
            if not re.fullmatch(
                    r"preflight-support-(?:preparation|restoration)-(?:intent|complete)-[0-9a-f]{32}\.json"
                    r"|preflight-support-backup-runtime-retirement-(?:intent|complete|incomplete)-[0-9a-f]{32}\.json",
                    path.name):
                raise SupportError("support_receipt_invalid")
            self._assert_file(path, owner="root", group="root", mode=0o600, links=1)
            try:
                content = path.read_bytes()
                after = path.lstat()
            except OSError:
                raise SupportError("support_receipt_invalid") from None
            if after.st_size != len(content) or after.st_nlink != 1:
                raise SupportError("support_receipt_invalid")
            if _file_digest(content) == receipt_sha256:
                try:
                    value = json.loads(content)
                except (UnicodeDecodeError, json.JSONDecodeError):
                    raise SupportError("support_receipt_invalid") from None
                if isinstance(value, dict):
                    matches.append(value)
        if len(matches) != 1:
            raise SupportError("support_receipt_missing_or_ambiguous")
        return matches[0]

    def current_ref(self) -> str | None:
        return self._ref_sha()

    def update_ref(self, expected: str | None, desired: str | None) -> None:
        if expected == desired:
            if self.current_ref() != expected:
                raise SupportError("support_ref_changed")
            return
        if self.current_ref() != expected:
            raise SupportError("support_ref_changed")
        if desired is None:
            args = ["update-ref", "-d", MAIN_REF, expected]
        else:
            args = ["update-ref", MAIN_REF, desired, expected or ZERO_SHA]
        self._git(args)
        if self.current_ref() != desired:
            raise SupportError("support_ref_verification_failed")

    def _read_target_exact(self, name: str, expected: dict[str, Any]) -> bytes:
        if not expected.get("present"):
            raise SupportError("support_target_expected_absent")
        path = TARGET_PATHS[name]
        current = self.target_state(name)
        if current != expected:
            raise SupportError("support_target_changed")
        try:
            return path.read_bytes()
        except OSError:
            raise SupportError("support_target_unreadable") from None

    def install_file(self, name: str, expected: dict[str, Any], content: bytes, phase: str) -> None:
        if self.target_state(name) != expected:
            raise SupportError("support_target_changed")
        path = TARGET_PATHS[name]
        stage = path.parent / f".{path.name}.support-{phase}.new"
        try:
            descriptor = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o755)
            with os.fdopen(descriptor, "wb") as handle:
                os.fchown(handle.fileno(), 0, 0)
                os.fchmod(handle.fileno(), 0o755)
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            self._fsync_directory(path.parent)
            if self.target_state(name) != expected:
                raise SupportError("support_target_changed")
            os.replace(stage, path)
            self._fsync_directory(path.parent)
        except FileExistsError:
            raise SupportError("support_staging_exists") from None
        except SupportError:
            raise
        except OSError:
            raise SupportError("support_target_swap_failed") from None

    def restore_file(self, name: str, expected_current: dict[str, Any], desired: dict[str, Any],
                     backup_name: str | None, phase: str) -> None:
        if self.target_state(name) != expected_current:
            raise SupportError("support_target_unexpected")
        path = TARGET_PATHS[name]
        if not desired.get("present"):
            try:
                path.unlink()
                self._fsync_directory(path.parent)
            except OSError:
                raise SupportError("support_target_restore_failed") from None
            if self.target_state(name) != desired:
                raise SupportError("support_target_restore_unverified")
            return
        if not isinstance(backup_name, str) or not re.fullmatch(r"preflight-support-[a-z-]+-[0-9a-f]{32}-[a-z]+", backup_name):
            raise SupportError("support_backup_invalid")
        backup = BACKUPS_DIR / backup_name
        try:
            self._assert_file(backup, owner="root", group="root", mode=0o600, links=1)
            content = backup.read_bytes()
        except (OSError, SupportError):
            raise SupportError("support_backup_invalid") from None
        if _file_digest(content) != desired.get("sha256"):
            raise SupportError("support_backup_invalid")
        self.install_file(name, expected_current, content, phase)
        if self.target_state(name) != desired:
            raise SupportError("support_target_restore_unverified")

    def validate_installed(self, support_sha: str, expected_states: dict[str, Any],
                           containers_sha256: str) -> None:
        if self.current_ref() != support_sha:
            raise SupportError("support_ref_verification_failed")
        for name, expected in expected_states.items():
            if self.target_state(name) != expected:
                raise SupportError("support_target_verification_failed")
        if self._container_digest() != containers_sha256:
            raise SupportError("support_containers_changed")
        self._smoke_installed(support_sha)

    def _smoke_installed(self, support_sha: str) -> None:
        bridge = TARGET_PATHS["bridge"]
        result = subprocess.run(["sudo", "-n", "/usr/bin/python3.10", "-B", str(bridge),
                                 "--mode", "inventory", "--sha", support_sha, "hashes"],
                                cwd=str(PROJECT_ROOT), capture_output=True,
                                timeout=60, check=False)
        if result.returncode != 0:
            raise SupportError("support_bridge_allowlist_check_failed")
        denied = subprocess.run(["sudo", "-n", "/usr/bin/python3.10", "-B", str(bridge),
                                 "--mode", "inventory", "--sha", support_sha, "compose", "--",
                                 "exec", "-T", "api", "sh"], cwd=str(PROJECT_ROOT),
                                capture_output=True, timeout=30, check=False)
        if denied.returncode == 0 or re.search(rb"\buid=\d+", denied.stdout + denied.stderr):
            raise SupportError("support_bridge_arbitrary_command_accepted")
        self._validate_wrapper_content(TARGET_PATHS["wrapper"].read_bytes())

    def assert_state(self, expected: dict[str, Any]) -> None:
        if self.current_ref() != expected.get("origin_main_ref"):
            raise SupportError("support_state_verification_failed")
        for name in TARGETS:
            if self.target_state(name) != expected.get(name):
                raise SupportError("support_state_verification_failed")
        if self._container_digest() != expected.get("containers_sha256"):
            raise SupportError("support_containers_changed")

    def assert_previous_ref_ancestor(self, old_ref: str | None, target_sha: str) -> None:
        if old_ref is None:
            return
        status, _ = self._git(["cat-file", "-e", f"{old_ref}^{{commit}}"], allow_failure=True)
        if status != 0:
            raise SupportError("support_previous_ref_object_missing")
        status, _ = self._git(["merge-base", "--is-ancestor", old_ref, target_sha], allow_failure=True)
        if status != 0:
            raise SupportError("support_previous_ref_not_ancestor")

    def assert_previous_ref_object(self, ref_sha: str | None) -> None:
        if ref_sha is None:
            return
        if not HEX40.fullmatch(ref_sha):
            raise SupportError("support_previous_ref_invalid")
        status, _ = self._git(["cat-file", "-e", f"{ref_sha}^{{commit}}"], allow_failure=True)
        if status != 0:
            raise SupportError("support_previous_ref_object_missing")

    def validate_restored(self, desired: dict[str, Any], containers_sha256: str) -> None:
        if self.current_ref() != desired.get("origin_main_ref"):
            raise SupportError("support_restore_unverified")
        for name in TARGETS:
            state = desired.get(name)
            if self.target_state(name) != state:
                raise SupportError("support_restore_unverified")
            if state and state.get("present"):
                content = self._read_target_exact(name, state)
                if name == "bridge":
                    self._validate_bridge_content(content)
                    self._validate_bridge_allowlist(content, desired.get("origin_main_ref"))
                else:
                    self._validate_wrapper_content(content)
        if self._container_digest() != containers_sha256:
            raise SupportError("support_containers_changed")

    @staticmethod
    def _validate_bridge_allowlist(content: bytes, support_sha: str | None) -> None:
        bootstrap = b"import sys\nsource=sys.stdin.buffer.read()\nexec(compile(source, 'production_app_compose_bridge.py', 'exec'), {'__name__':'__main__'})"
        try:
            denied = subprocess.run(
                ["sudo", "-n", "/usr/bin/python3.10", "-B", "-c", bootstrap.decode("ascii"),
                 "--mode", "inventory", "--sha", support_sha or ZERO_SHA,
                 "compose", "--", "exec", "-T", "api", "sh"],
                input=content, capture_output=True, timeout=30, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise SupportError("support_bridge_allowlist_check_failed") from None
        if denied.returncode == 0 or re.search(rb"\buid=\d+", denied.stdout + denied.stderr):
            raise SupportError("support_bridge_arbitrary_command_accepted")

    def assert_no_other_refs_changed(self, expected_digest: str) -> None:
        if self._refs_digest() != expected_digest:
            raise SupportError("support_other_refs_changed")

    def read_preparation(self, receipt_sha256: str) -> tuple[dict[str, Any], dict[str, Any]]:
        complete, intent = _load_preparation_receipt(self, receipt_sha256)
        self._ensure_backups_directory(create=False)
        snapshot = intent.get("snapshot")
        backups = intent.get("backup_names")
        if not isinstance(snapshot, dict) or not isinstance(backups, dict):
            raise SupportError("support_preparation_receipt_invalid")
        for name in TARGETS:
            state = snapshot.get(name)
            backup_name = backups.get(name)
            if not isinstance(state, dict) or not isinstance(state.get("present"), bool):
                raise SupportError("support_preparation_receipt_invalid")
            if not state["present"]:
                if backup_name is not None:
                    raise SupportError("support_preparation_receipt_invalid")
                continue
            if (not isinstance(backup_name, str)
                    or not re.fullmatch(r"preflight-support-prepare-[0-9a-f]{32}-[a-z]+", backup_name)):
                raise SupportError("support_preparation_receipt_invalid")
            backup = BACKUPS_DIR / backup_name
            self._assert_file(backup, owner="root", group="root", mode=0o600, links=1)
            try:
                if _file_digest(backup.read_bytes()) != state.get("sha256"):
                    raise SupportError("support_preparation_backup_invalid")
            except OSError:
                raise SupportError("support_preparation_backup_invalid") from None
        return complete, intent


class SupportCoordinator:
    """Transactional coordinator shared by the production adapter and tests."""

    def __init__(self, host: Any):
        self.host = host

    def inventory(self, support_sha: str, connection_binding: str) -> tuple[str, dict[str, Any]]:
        with self.host.lock():
            snapshot = self.host.collect_snapshot(support_sha, connection_binding)
            return _digest(snapshot), snapshot

    @staticmethod
    def _assert_backup_retirement_ready(snapshot: dict[str, Any]) -> None:
        if snapshot.get("checkout_clean") is not True:
            raise SupportError("backup_retirement_checkout_dirty")
        if (snapshot.get("support_state_directory") != "ready"
                or snapshot.get("support_receipt_directory") != "ready"):
            raise SupportError("backup_retirement_receipt_storage_unavailable")
        if snapshot.get("incomplete_install") is True:
            raise SupportError("backup_retirement_install_incomplete")
        if snapshot.get("picker_mount") != "absent":
            raise SupportError("backup_retirement_picker_mount_present")
        if snapshot.get("picker_mount_details") != []:
            raise SupportError("backup_retirement_picker_mount_present")
        witnesses = snapshot.get("picker_witnesses")
        if (not isinstance(witnesses, dict)
                or set(witnesses) != {"registered", "fingerprint", "inventory_count", "registered_count",
                                     "active_count", "verified_count"}
                or type(witnesses.get("registered")) is not bool
                or not isinstance(witnesses.get("fingerprint"), str)
                or not HEX64.fullmatch(witnesses["fingerprint"])
                or any(type(witnesses.get(name)) is not int or witnesses[name] < 0
                       for name in ("inventory_count", "registered_count", "active_count", "verified_count"))
                or witnesses["active_count"] != 2
                or witnesses["registered_count"] > witnesses["inventory_count"]
                or witnesses["verified_count"] > witnesses["registered_count"]):
            raise SupportError("backup_retirement_witness_inventory_invalid")
        recovery = snapshot.get("picker_free_recovery")
        recovery_fields = {
            "fingerprint", "schema_status", "interrupted_sha", "picker_free", "recipe_sha256", "receipt_sha256",
            "runtime_base", "runtime_manifest_sha256", "runtime_pointer_sha256", "active_ids", "services",
        }
        if (not isinstance(recovery, dict) or set(recovery) != recovery_fields
                or recovery.get("schema_status") != "verified" or recovery.get("picker_free") is not True
                or any(not isinstance(recovery.get(name), str) or not HEX64.fullmatch(recovery[name])
                       for name in ("fingerprint", "recipe_sha256", "receipt_sha256", "runtime_base",
                                    "runtime_manifest_sha256", "runtime_pointer_sha256"))
                or not isinstance(recovery.get("interrupted_sha"), str)
                or not HEX40.fullmatch(recovery["interrupted_sha"])):
            raise SupportError("backup_retirement_picker_free_recovery_missing")
        services = recovery.get("services")
        active_ids = recovery.get("active_ids")
        if (not isinstance(services, dict) or set(services) != {"api", "web"}
                or not isinstance(active_ids, list) or len(active_ids) != 2
                or len(set(active_ids)) != 2):
            raise SupportError("backup_retirement_picker_free_inventory_invalid")
        observed_ids = []
        for item in services.values():
            if (not isinstance(item, dict)
                    or set(item) != {"phase", "container_id", "image_id", "health", "running", "picker_bind_removed"}
                    or item.get("phase") != "healthy" or item.get("health") != "healthy"
                    or item.get("running") is not True or type(item.get("picker_bind_removed")) is not bool
                    or not isinstance(item.get("container_id"), str)
                    or not OBJECT_ID.fullmatch(item["container_id"])
                    or not isinstance(item.get("image_id"), str)
                    or not re.fullmatch(r"sha256:[0-9a-f]{64}", item["image_id"])):
                raise SupportError("backup_retirement_picker_free_inventory_invalid")
            observed_ids.append(item["container_id"])
        if sorted(observed_ids) != sorted(active_ids):
            raise SupportError("backup_retirement_picker_free_inventory_invalid")
        state_summary = snapshot.get("state_summary")
        if (not isinstance(state_summary, dict)
                or set(state_summary) != {"encrypted_artifacts", "partial_artifacts", "catalog_files", "files", "bytes"}
                or any(type(value) is not int or value < 0 for value in state_summary.values())):
            raise SupportError("backup_retirement_state_inventory_invalid")
        if snapshot.get("health") != {name: "healthy" for name in PUBLIC_HEALTH_URLS}:
            raise SupportError("backup_retirement_application_unhealthy")
        units = snapshot.get("units")
        if not isinstance(units, dict) or set(units) != set(BACKUP_UNITS):
            raise SupportError("backup_retirement_unit_state_invalid")
        for name, state in units.items():
            if not isinstance(state, dict) or state.get("active") != "inactive":
                raise SupportError("backup_retirement_unit_active")
            if state.get("file") == "present":
                if state.get("load") != "loaded" or state.get("fragment") != str(BACKUP_SYSTEMD_DIR / name):
                    raise SupportError("backup_retirement_unit_state_invalid")
            elif state.get("load") != "not-found":
                raise SupportError("backup_retirement_unit_state_invalid")
            allowed_enabled = {"disabled", "not-found"}
            if name.endswith(".service"):
                allowed_enabled |= {"static", "indirect"}
            if state.get("enabled") not in allowed_enabled:
                raise SupportError("backup_retirement_unit_enabled")
        for target in ("runtime", "config", "state"):
            value = snapshot.get(target)
            if not isinstance(value, dict) or type(value.get("present")) is not bool:
                raise SupportError("backup_retirement_inventory_invalid")
            nested_mounts = value.get("nested_mounts")
            if not isinstance(nested_mounts, list):
                raise SupportError("backup_retirement_mount_inventory_invalid")
            if nested_mounts:
                raise SupportError("backup_retirement_nested_mount")
        config = snapshot["config"]
        config_entries = config.get("entries")
        if not isinstance(config_entries, list):
            raise SupportError("backup_retirement_inventory_invalid")
        config_files: set[str] = set()
        for entry in config_entries:
            if not isinstance(entry, dict):
                raise SupportError("backup_retirement_inventory_invalid")
            path = entry.get("path")
            if (not isinstance(path, str)
                    or path not in {"destination.json", "keyring.json", "source.json"}
                    or entry.get("kind") != "file"
                    or entry.get("mode") != 0o400
                    or path in config_files):
                raise SupportError("backup_retirement_unexpected_config_entry")
            config_files.add(path)
        if config.get("present") is False and config_entries:
            raise SupportError("backup_retirement_inventory_invalid")

    def backup_retirement_inventory(self, support_sha: str,
                                    connection_binding: str) -> tuple[str, dict[str, Any]]:
        with self.host.lock():
            snapshot = self.host.collect_backup_retirement_snapshot(support_sha, connection_binding)
            return _digest(snapshot), snapshot

    @staticmethod
    def _assert_backup_capacity_snapshot(snapshot: dict[str, Any]) -> None:
        expected = {
            "schema", "support_sha", "connection_binding", "collected_at", "architecture",
            "cpu_count", "cpu_load_milli", "memory_total_bytes", "memory_available_bytes",
            "docker", "postgres", "completeness", "assessment",
        }
        if not isinstance(snapshot, dict) or set(snapshot) != expected:
            raise SupportError("backup_capacity_inventory_invalid")
        if (snapshot.get("schema") != "pyp-backup-capacity-inventory-v1"
                or not isinstance(snapshot.get("support_sha"), str)
                or not HEX40.fullmatch(snapshot["support_sha"])
                or not isinstance(snapshot.get("connection_binding"), str)
                or not HEX64.fullmatch(snapshot["connection_binding"])
                or not isinstance(snapshot.get("architecture"), str)
                or snapshot["architecture"] not in {"amd64", "arm64", "other"}
                or snapshot.get("assessment") != "review_required"):
            raise SupportError("backup_capacity_inventory_invalid")
        collected_at = snapshot.get("collected_at")
        if not isinstance(collected_at, str) or not collected_at.endswith("Z"):
            raise SupportError("backup_capacity_inventory_invalid")
        try:
            # Python 3.10 não interpreta o sufixo Z sem normalização explícita.
            parsed_time = datetime.fromisoformat(
                collected_at.replace("Z", "+00:00")  # noqa: FURB162, RUF100 -- Python 3.10 requires explicit normalization.
            )
        except (TypeError, ValueError):
            raise SupportError("backup_capacity_inventory_invalid") from None
        if parsed_time.utcoffset() != UTC.utcoffset(parsed_time):
            raise SupportError("backup_capacity_inventory_invalid")
        cpu_count = snapshot.get("cpu_count")
        loads = snapshot.get("cpu_load_milli")
        total_memory = snapshot.get("memory_total_bytes")
        available_memory = snapshot.get("memory_available_bytes")
        if (type(cpu_count) is not int or cpu_count < 1
                or not isinstance(loads, list) or len(loads) != 3
                or any(type(value) is not int or value < 0 for value in loads)
                or type(total_memory) is not int or total_memory <= 0
                or type(available_memory) is not int
                or not 0 <= available_memory <= total_memory):
            raise SupportError("backup_capacity_inventory_invalid")

        docker = snapshot.get("docker")
        docker_fields = {
            "container_states", "volume_count", "network_count", "published_host_ports",
            "listening_tcp_ports", "listening_udp_ports", "root_total_bytes", "root_available_bytes",
            "root_total_inodes", "root_available_inodes",
        }
        if not isinstance(docker, dict) or set(docker) != docker_fields:
            raise SupportError("backup_capacity_inventory_invalid")
        states = docker.get("container_states")
        if (not isinstance(states, dict) or set(states) != set(CAPACITY_CONTAINER_STATES)
                or any(type(value) is not int or value < 0 for value in states.values())):
            raise SupportError("backup_capacity_inventory_invalid")
        for name in ("volume_count", "network_count"):
            if type(docker.get(name)) is not int or docker[name] < 0:
                raise SupportError("backup_capacity_inventory_invalid")
        for name in ("published_host_ports", "listening_tcp_ports", "listening_udp_ports"):
            ports = docker.get(name)
            if (not isinstance(ports, list)
                    or any(type(port) is not int or not 1 <= port <= 65535 for port in ports)
                    or ports != sorted(set(ports))):
                raise SupportError("backup_capacity_inventory_invalid")
        total_disk = docker.get("root_total_bytes")
        available_disk = docker.get("root_available_bytes")
        total_inodes = docker.get("root_total_inodes")
        available_inodes = docker.get("root_available_inodes")
        if (type(total_disk) is not int or total_disk <= 0 or type(available_disk) is not int
                or not 0 <= available_disk <= total_disk or type(total_inodes) is not int
                or total_inodes < 0 or type(available_inodes) is not int
                or not 0 <= available_inodes <= total_inodes):
            raise SupportError("backup_capacity_inventory_invalid")

        postgres = snapshot.get("postgres")
        postgres_fields = {"container_count", "state", "health", "server_version", "version_status"}
        if not isinstance(postgres, dict) or set(postgres) != postgres_fields:
            raise SupportError("backup_capacity_inventory_invalid")
        count = postgres.get("container_count")
        state = postgres.get("state")
        health = postgres.get("health")
        version = postgres.get("server_version")
        version_status = postgres.get("version_status")
        if (type(count) is not int or count < 0 or not isinstance(state, str) or not isinstance(health, str)
                or state not in set(CAPACITY_CONTAINER_STATES) | {"absent", "ambiguous"}
                or health not in CAPACITY_POSTGRES_HEALTH_STATES | {"unavailable"}):
            raise SupportError("backup_capacity_inventory_invalid")
        if ((count == 0 and state != "absent") or (count > 1 and state != "ambiguous")
                or (count == 1 and state in {"absent", "ambiguous"})
                or (count != 1 and health != "unavailable")):
            raise SupportError("backup_capacity_inventory_invalid")
        if version_status == "verified":
            if (state != "running" or health != "healthy" or not isinstance(version, str)
                    or not CAPACITY_POSTGRES_VERSION.fullmatch(version)):
                raise SupportError("backup_capacity_inventory_invalid")
        elif version_status != "unavailable" or version != "unavailable":
            raise SupportError("backup_capacity_inventory_invalid")
        complete = state == "running" and health == "healthy" and version_status == "verified"
        if snapshot.get("completeness") != ("complete" if complete else "partial"):
            raise SupportError("backup_capacity_inventory_invalid")

    def backup_capacity_inventory(self, support_sha: str,
                                  connection_binding: str) -> tuple[str, dict[str, Any]]:
        with self.host.lock():
            snapshot = self.host.collect_backup_capacity_snapshot(support_sha, connection_binding)
            self._assert_backup_capacity_snapshot(snapshot)
            return _digest(snapshot), snapshot

    def global_postgresql_restore(self, support_sha: str, connection_binding: str,
                                  run_id: str, attempt: str,
                                  *, cleanup: bool, expected_snapshot_id: str = "") -> tuple[int, str]:
        _safe_sha(support_sha, HEX40, "support_sha_invalid")
        _safe_sha(connection_binding, HEX64, "support_connection_invalid")
        _safe_execution_id(run_id, attempt)
        if expected_snapshot_id:
            if cleanup:
                raise SupportError("support_arguments_invalid")
            _safe_sha(expected_snapshot_id, HEX64, "expected_snapshot_id_invalid")
        operation = "global-postgresql-restore-cleanup" if cleanup else "global-postgresql-restore"
        entrypoint = GLOBAL_POSTGRESQL_RESTORE_OPERATIONS[operation]
        with self.host.lock():
            self.host._assert_host_repository()
            current_main_sha = self.host._remote_main_sha()
            if current_main_sha != support_sha:
                if not cleanup:
                    raise SupportError("support_main_changed")
                ancestor_status, _ = self.host._git(
                    ["merge-base", "--is-ancestor", support_sha, current_main_sha], allow_failure=True,
                )
                if ancestor_status != 0:
                    raise SupportError("support_main_changed")
            _, checkout_status = self.host._git(["status", "--porcelain"])
            if checkout_status.strip():
                raise SupportError("support_checkout_dirty")
            pinned_paths = (
                (GLOBAL_POSTGRESQL_RESTORE_HELPER, GLOBAL_POSTGRESQL_RESTORE_HELPER_MAX_BYTES,
                 "global_postgresql_restore_helper_unavailable"),
                (GLOBAL_POSTGRESQL_BACKUP_ENGINE, GLOBAL_POSTGRESQL_BACKUP_ENGINE_MAX_BYTES,
                 "global_postgresql_backup_engine_unavailable"),
                (GLOBAL_POSTGRESQL_BACKUP_TOOLS_LOCK, GLOBAL_POSTGRESQL_BACKUP_TOOLS_LOCK_MAX_BYTES,
                 "global_postgresql_backup_tools_lock_unavailable"),
            )
            pinned_blobs: dict[str, bytes] = {}
            for path, max_bytes, error_code in pinned_paths:
                status, source = self.host._git(
                    ["cat-file", "blob", f"{support_sha}:{path}"], allow_failure=True,
                )
                if status != 0 or not source or len(source) > max_bytes:
                    raise SupportError(error_code)
                pinned_blobs[path] = source
            try:
                engine = _load_pinned_global_postgresql_backup_engine(
                    pinned_blobs[GLOBAL_POSTGRESQL_BACKUP_ENGINE], support_sha,
                )
                tool_lock = pinned_blobs[GLOBAL_POSTGRESQL_BACKUP_TOOLS_LOCK].decode("utf-8")
            except UnicodeDecodeError:
                raise SupportError("global_postgresql_backup_tools_lock_invalid") from None
            if not tool_lock or "\x00" in tool_lock:
                raise SupportError("global_postgresql_backup_tools_lock_invalid")
            try:
                source_text = pinned_blobs[GLOBAL_POSTGRESQL_RESTORE_HELPER].decode("utf-8")
            except UnicodeDecodeError:
                raise SupportError("global_postgresql_restore_helper_unavailable")
            try:
                filename = str(PROJECT_ROOT / GLOBAL_POSTGRESQL_RESTORE_HELPER)
                namespace: dict[str, Any] = {
                    "__name__": "pyp_pinned_global_postgresql_restore",
                    "__file__": filename,
                    "backup": engine,
                    "_pyp_pinned_backup_engine_sha": support_sha,
                    "_pyp_pinned_backup_tools_lock": tool_lock,
                }
                output = io.StringIO()
                errors = io.StringIO()
                fixed_environment = {
                    "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
                    "HOME": "/root",
                    "LC_ALL": "C",
                    "LANG": "C",
                    "GITHUB_RUN_ID": run_id,
                    "GITHUB_RUN_ATTEMPT": attempt,
                    "GITHUB_SHA": support_sha,
                }
                previous_environment = dict(os.environ)
                try:
                    os.environ.clear()
                    os.environ.update(fixed_environment)
                    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                        exec(compile(source_text, filename, "exec"), namespace)  # noqa: S102 -- blob is pinned to exact CI-approved main SHA
                        method = namespace.get(entrypoint)
                        if not callable(method):
                            raise SupportError("global_postgresql_restore_helper_invalid")
                        snapshot_selector = (
                            {"expected_snapshot_id": expected_snapshot_id} if expected_snapshot_id else {}
                        )
                        result_code = method(run_id, attempt, support_sha, **snapshot_selector)
                finally:
                    os.environ.clear()
                    os.environ.update(previous_environment)
            except SupportError:
                raise
            except Exception:  # noqa: BLE001 -- sanitize any unexpected pinned-helper failure
                raise SupportError("global_postgresql_restore_execution_failed") from None
        receipt = _parse_global_postgresql_restore_receipt(
            output.getvalue(), run_id=run_id, attempt=attempt, support_sha=support_sha,
            cleanup=cleanup, result_code=result_code,
        )
        return result_code, receipt

    def retire_backup_runtime(self, support_sha: str, connection_binding: str,
                              approval_fingerprint: str) -> str:
        _safe_sha(approval_fingerprint, HEX64, "support_fingerprint_invalid")
        with self.host.lock():
            before = self.host.collect_backup_retirement_snapshot(support_sha, connection_binding)
            if _digest(before) != approval_fingerprint:
                raise SupportError("backup_retirement_fingerprint_changed")
            self._assert_backup_retirement_ready(before)
            operation_id = uuid.uuid4().hex
            intent = {
                "schema": "pyp-backup-runtime-retirement-v1",
                "kind": "backup-runtime-retirement-intent",
                "operation_id": operation_id,
                "status": "started",
                "support_sha": support_sha,
                "fingerprint": approval_fingerprint,
            }
            self.host.create_receipt(intent)
            try:
                latest = self.host.collect_backup_retirement_snapshot(support_sha, connection_binding)
                if _digest(latest) != approval_fingerprint:
                    raise SupportError("backup_retirement_fingerprint_changed")
                self._assert_backup_retirement_ready(latest)
                self.host.remove_backup_retirement_targets()
                after = self.host.collect_backup_retirement_snapshot(support_sha, connection_binding)
                self._assert_backup_retirement_ready(after)
                if (any(after[name]["present"] for name in ("runtime", "config", "state"))
                        or any(state.get("file") != "absent" or state.get("load") != "not-found"
                               for state in after["units"].values())
                        or after["picker_config"].get("present") is True
                        or after["picker_mount"] != "absent"
                        or after["picker_mount_details"] != []
                        or after["picker_witnesses"] != before["picker_witnesses"]
                        or after["picker_free_recovery"] != before["picker_free_recovery"]
                        or after["containers_sha256"] != before["containers_sha256"]):
                    raise SupportError("backup_retirement_postcheck_failed")
                completed = {
                    "schema": "pyp-backup-runtime-retirement-v1",
                    "kind": "backup-runtime-retirement-complete",
                    "operation_id": operation_id,
                    "status": "complete",
                    "support_sha": support_sha,
                    "approved_fingerprint": approval_fingerprint,
                    "postcheck_fingerprint": _digest(after),
                    "removed": ["runtime", "config", "state", "systemd_units", "picker_config"],
                }
                return self.host.create_receipt(completed)
            except BaseException:  # noqa: BLE001 - cleanup is irreversible and uncertain state is terminal.
                try:
                    self.host.create_receipt({
                        "schema": "pyp-backup-runtime-retirement-v1",
                        "kind": "backup-runtime-retirement-incomplete",
                        "operation_id": operation_id,
                        "status": "incomplete",
                        "support_sha": support_sha,
                        "approved_fingerprint": approval_fingerprint,
                    })
                except BaseException:  # noqa: BLE001 - never disclose host exception details.
                    raise SupportError("backup_retirement_incomplete") from None
                raise SupportError("backup_retirement_incomplete") from None

    def repair_backup_directory_mode(self, support_sha: str, connection_binding: str,
                                     approval_fingerprint: str) -> None:
        _safe_sha(approval_fingerprint, HEX64, "support_fingerprint_invalid")
        with self.host.lock():
            before = self.host.collect_snapshot(support_sha, connection_binding)
            if _digest(before) != approval_fingerprint:
                raise SupportError("support_fingerprint_changed")
            if (before.get("backup_directory_state") != "directory_invalid"
                    or before.get("backup_directory_diagnostics") != ["target_mode_invalid"]):
                raise SupportError("support_backup_directory_invalid")

            self.host.repair_backup_directory_mode()
            try:
                after = self.host.collect_snapshot(support_sha, connection_binding)
                expected = dict(before)
                expected["backup_directory_state"] = "ready"
                expected["backup_directory_diagnostics"] = ["ready"]
                if after != expected:
                    raise SupportError("support_backup_mode_unverified")
            except BaseException:  # noqa: BLE001 - post-mutation uncertainty is terminal and sanitized.
                raise SupportError("support_backup_mode_unverified") from None

    def prepare(self, support_sha: str, connection_binding: str, approval_fingerprint: str) -> str:
        _safe_sha(approval_fingerprint, HEX64, "support_fingerprint_invalid")
        with self.host.lock():
            snapshot = self.host.collect_snapshot(support_sha, connection_binding)
            if _digest(snapshot) != approval_fingerprint:
                raise SupportError("support_fingerprint_changed")
            self._assert_storage_preconditions(snapshot)
            self.host.check_no_staging()
            refs_before_fetch = self.host.refs_digest()
            candidates = self.host.load_candidates(support_sha)
            self.host.assert_no_other_refs_changed(refs_before_fetch)
            self.host.validate_candidates(candidates)
            self.host.assert_previous_ref_ancestor(snapshot["origin_main_ref"], support_sha)
            operation_id = uuid.uuid4().hex
            backups = self.host.preserve_targets(snapshot, operation_id, "prepare")
            candidate_states = {name: candidates[name]["state"] for name in TARGETS}
            intent = {
                "schema": "pyp-app-preflight-support-v1", "kind": "preparation-intent",
                "operation_id": operation_id, "status": "pending", "snapshot": snapshot,
                "support_fingerprint": approval_fingerprint,
                "candidate_blobs": {name: candidates[name]["blob"] for name in TARGETS},
                "candidate_states": candidate_states, "backup_names": backups,
            }
            intent_digest = self.host.create_receipt(intent)
            mutated = False
            try:
                mutated = True
                self.host.update_ref(snapshot["origin_main_ref"], support_sha)
                self.host.install_file("bridge", snapshot["bridge"], candidates["bridge"]["content"], "prepare")
                self.host.install_file("wrapper", snapshot["wrapper"], candidates["wrapper"]["content"], "prepare")
                self.host.validate_installed(support_sha, candidate_states, snapshot["containers_sha256"])
                completed = {
                    "schema": "pyp-app-preflight-support-v1", "kind": "preparation-complete",
                    "operation_id": operation_id, "status": "complete", "intent_sha256": intent_digest,
                    "support_sha": support_sha, "connection_binding": connection_binding,
                    "prepared_state": {"origin_main_ref": support_sha, **candidate_states,
                                       "containers_sha256": snapshot["containers_sha256"]},
                }
                return self.host.create_receipt(completed)
            except BaseException:
                if not mutated:
                    raise
                try:
                    self._compensate(
                        original={"origin_main_ref": snapshot["origin_main_ref"], **{n: snapshot[n] for n in TARGETS}},
                        candidate={"origin_main_ref": support_sha, **candidate_states},
                        backups=backups,
                        operation_id=operation_id,
                        phase="prepare-rollback",
                    )
                    self.host.assert_state({"origin_main_ref": snapshot["origin_main_ref"],
                                            **{n: snapshot[n] for n in TARGETS},
                                            "containers_sha256": snapshot["containers_sha256"]})
                except BaseException:  # noqa: BLE001 - compensation must also run after cancellation signals.
                    raise SupportError("support_preparation_rollback_unverified") from None
                raise SupportError("support_preparation_failed_rolled_back") from None

    def restore_inventory(self, support_sha: str, connection_binding: str,
                          preparation_receipt_sha256: str) -> tuple[str, dict[str, Any]]:
        _safe_sha(preparation_receipt_sha256, HEX64, "support_receipt_invalid")
        with self.host.lock():
            complete, intent = self.host.read_preparation(preparation_receipt_sha256)
            self.host.assert_previous_ref_object(intent["snapshot"]["origin_main_ref"])
            snapshot = self.host.collect_snapshot(support_sha, connection_binding)
            self._assert_prepared_active(snapshot, complete)
            view = {"snapshot": snapshot, "preparation_receipt_sha256": preparation_receipt_sha256,
                    "preparation_intent_sha256": complete["intent_sha256"]}
            return _digest(view), view

    def restore(self, support_sha: str, connection_binding: str, approval_fingerprint: str,
                preparation_receipt_sha256: str) -> str:
        _safe_sha(approval_fingerprint, HEX64, "support_fingerprint_invalid")
        _safe_sha(preparation_receipt_sha256, HEX64, "support_receipt_invalid")
        with self.host.lock():
            complete, intent = self.host.read_preparation(preparation_receipt_sha256)
            self.host.assert_previous_ref_object(intent["snapshot"]["origin_main_ref"])
            snapshot = self.host.collect_snapshot(support_sha, connection_binding)
            self._assert_prepared_active(snapshot, complete)
            view = {"snapshot": snapshot, "preparation_receipt_sha256": preparation_receipt_sha256,
                    "preparation_intent_sha256": complete["intent_sha256"]}
            if _digest(view) != approval_fingerprint:
                raise SupportError("support_restore_fingerprint_changed")
            self._assert_storage_preconditions(snapshot)
            self.host.check_no_staging()
            self.host.assert_previous_ref_object(snapshot["origin_main_ref"])
            operation_id = uuid.uuid4().hex
            backups = self.host.preserve_targets(snapshot, operation_id, "restore")
            intent_restore = {
                "schema": "pyp-app-preflight-support-v1", "kind": "restoration-intent",
                "operation_id": operation_id, "status": "pending", "snapshot": snapshot,
                "support_fingerprint": approval_fingerprint,
                "preparation_receipt_sha256": preparation_receipt_sha256,
                "desired_state": {"origin_main_ref": intent["snapshot"]["origin_main_ref"],
                                  **{name: intent["snapshot"][name] for name in TARGETS}},
                "backup_names": backups,
            }
            intent_digest = self.host.create_receipt(intent_restore)
            original = {"origin_main_ref": snapshot["origin_main_ref"], **{n: snapshot[n] for n in TARGETS}}
            desired = intent_restore["desired_state"]
            mutated = False
            try:
                for name in ("wrapper", "bridge"):
                    mutated = True
                    self.host.restore_file(name, snapshot[name], desired[name],
                                           intent["backup_names"].get(name), "restore")
                mutated = True
                self.host.update_ref(snapshot["origin_main_ref"], desired["origin_main_ref"])
                self.host.validate_restored(desired, snapshot["containers_sha256"])
                completed = {
                    "schema": "pyp-app-preflight-support-v1", "kind": "restoration-complete",
                    "operation_id": operation_id, "status": "complete", "intent_sha256": intent_digest,
                    "preparation_receipt_sha256": preparation_receipt_sha256,
                    "restored_state": {**desired, "containers_sha256": snapshot["containers_sha256"]},
                }
                return self.host.create_receipt(completed)
            except BaseException:
                if not mutated:
                    raise
                try:
                    self._compensate(original=original, candidate=desired, backups=backups,
                                     operation_id=operation_id, phase="restore-rollback")
                    self.host.assert_state({**original, "containers_sha256": snapshot["containers_sha256"]})
                except BaseException:  # noqa: BLE001 - compensation must also run after cancellation signals.
                    raise SupportError("support_restore_fallback_unverified") from None
                raise SupportError("support_restore_failed_rolled_back") from None

    @staticmethod
    def _assert_storage_preconditions(snapshot: dict[str, Any]) -> None:
        if snapshot.get("state_directory_state") not in SAFE_DIRECTORY_STATES:
            raise SupportError("support_state_directory_invalid")
        if snapshot.get("backup_directory_state") not in SAFE_DIRECTORY_STATES:
            raise SupportError("support_backup_directory_invalid")

    @staticmethod
    def _assert_prepared_active(snapshot: dict[str, Any], complete: dict[str, Any]) -> None:
        expected = complete.get("prepared_state")
        if (complete.get("status") != "complete" or complete.get("kind") != "preparation-complete"
                or not isinstance(expected, dict)):
            raise SupportError("support_preparation_receipt_invalid")
        actual = {"origin_main_ref": snapshot["origin_main_ref"],
                 **{name: snapshot[name] for name in TARGETS},
                 "containers_sha256": snapshot["containers_sha256"]}
        if actual != expected:
            raise SupportError("support_prepared_state_changed")

    def _compensate(self, *, original: dict[str, Any], candidate: dict[str, Any],
                    backups: dict[str, str | None], operation_id: str, phase: str) -> None:
        # One pass in reverse mutation order; unknown states are never overwritten.
        for name in ("wrapper", "bridge", "origin_main_ref"):
            if name == "origin_main_ref":
                current = self.host.current_ref()
                old = original[name]
                attempted = candidate[name]
                if current == old:
                    continue
                if current != attempted:
                    raise SupportError("support_rollback_target_unexpected")
                self.host.update_ref(attempted, old)
                continue
            current = self.host.target_state(name)
            old = original[name]
            attempted = candidate[name]
            if current == old:
                continue
            if current != attempted:
                raise SupportError("support_rollback_target_unexpected")
            self.host.restore_file(name, attempted, old, backups.get(name), phase)


def _load_preparation_receipt(host: LocalSupportHost, digest: str) -> tuple[dict[str, Any], dict[str, Any]]:
    complete = host.read_receipt(digest)
    if (complete.get("schema") != "pyp-app-preflight-support-v1"
            or complete.get("kind") != "preparation-complete" or complete.get("status") != "complete"):
        raise SupportError("support_preparation_receipt_invalid")
    intent_digest = complete.get("intent_sha256")
    _safe_sha(intent_digest if isinstance(intent_digest, str) else "", HEX64, "support_preparation_receipt_invalid")
    intent = host.read_receipt(intent_digest)
    if (intent.get("schema") != "pyp-app-preflight-support-v1"
            or intent.get("kind") != "preparation-intent" or intent.get("status") != "pending"
            or intent.get("operation_id") != complete.get("operation_id")):
        raise SupportError("support_preparation_receipt_invalid")
    fingerprint = intent.get("support_fingerprint")
    _safe_sha(fingerprint if isinstance(fingerprint, str) else "", HEX64,
              "support_preparation_receipt_invalid")
    if _digest(intent.get("snapshot")) != fingerprint:
        raise SupportError("support_preparation_receipt_invalid")
    names = intent.get("backup_names")
    if not isinstance(names, dict) or set(names) != set(TARGETS):
        raise SupportError("support_preparation_receipt_invalid")
    for name in TARGETS:
        filename = names.get(name)
        if filename is not None and (not isinstance(filename, str)
                or not re.fullmatch(r"preflight-support-prepare-[0-9a-f]{32}-[a-z]+", filename)):
            raise SupportError("support_preparation_receipt_invalid")
    return complete, intent


class SafeArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise SupportError("support_arguments_invalid")


def _validate_mode_arguments(args: argparse.Namespace) -> None:
    approval = args.approval_fingerprint
    receipt = args.receipt_sha256
    execution_id = args.execution_id
    execution_attempt = args.execution_attempt
    expected_snapshot_id = getattr(args, "expected_snapshot_id", "")
    if expected_snapshot_id:
        if args.mode != "global-postgresql-restore":
            raise SupportError("support_arguments_invalid")
        _safe_sha(expected_snapshot_id, HEX64, "expected_snapshot_id_invalid")
    if args.mode in GLOBAL_POSTGRESQL_RESTORE_OPERATIONS:
        if approval or receipt:
            raise SupportError("support_arguments_invalid")
        _safe_execution_id(execution_id, execution_attempt)
        return
    if execution_id or execution_attempt:
        raise SupportError("support_arguments_invalid")
    if args.mode == "support-inventory":
        if approval or receipt:
            raise SupportError("support_arguments_invalid")
        return
    if args.mode == "prepare-support":
        if not approval or receipt:
            raise SupportError("support_arguments_invalid")
        _safe_sha(approval, HEX64, "support_fingerprint_invalid")
        return
    if args.mode == "repair-support-backups-mode":
        if not approval or receipt:
            raise SupportError("support_arguments_invalid")
        _safe_sha(approval, HEX64, "support_fingerprint_invalid")
        return
    if args.mode == "restore-support-inventory":
        if approval or not receipt:
            raise SupportError("support_arguments_invalid")
        _safe_sha(receipt, HEX64, "support_receipt_invalid")
        return
    if args.mode == "restore-support":
        if not approval or not receipt:
            raise SupportError("support_arguments_invalid")
        _safe_sha(approval, HEX64, "support_fingerprint_invalid")
        _safe_sha(receipt, HEX64, "support_receipt_invalid")
        return
    if args.mode == "backup-retirement-inventory":
        if approval or receipt:
            raise SupportError("support_arguments_invalid")
        return
    if args.mode == "backup-capacity-inventory":
        if approval or receipt:
            raise SupportError("support_arguments_invalid")
        return
    if args.mode == "retire-backup-runtime":
        if not approval or receipt:
            raise SupportError("support_arguments_invalid")
        _safe_sha(approval, HEX64, "support_fingerprint_invalid")
        return
    raise SupportError("support_arguments_invalid")


def _format_directory_diagnostics(value: Any) -> str:
    if (not isinstance(value, (list, tuple)) or not value
            or any(not isinstance(item, str) or item not in SUPPORT_DIRECTORY_DIAGNOSTICS for item in value)
            or len(set(value)) != len(value)):
        raise SupportError("support_directory_diagnostics_invalid")
    return ",".join(value)


def main(argv: list[str] | None = None) -> int:
    try:
        parser = SafeArgumentParser(add_help=False, allow_abbrev=False)
        parser.add_argument("--mode", required=True, choices=sorted(VALID_MODES))
        parser.add_argument("--support-sha", required=True)
        parser.add_argument("--connection-binding", required=True)
        parser.add_argument("--approval-fingerprint", default="")
        parser.add_argument("--receipt-sha256", default="")
        parser.add_argument("--execution-id", default="")
        parser.add_argument("--execution-attempt", default="")
        parser.add_argument("--expected-snapshot-id", default="")
        args = parser.parse_args(argv)
        _safe_sha(args.support_sha, HEX40, "support_sha_invalid")
        _safe_sha(args.connection_binding, HEX64, "support_connection_invalid")
        _validate_mode_arguments(args)
        host = LocalSupportHost()
        coordinator = SupportCoordinator(host)
        if args.mode in GLOBAL_POSTGRESQL_RESTORE_OPERATIONS:
            result, receipt = coordinator.global_postgresql_restore(
                args.support_sha,
                args.connection_binding,
                args.execution_id,
                args.execution_attempt,
                cleanup=args.mode == "global-postgresql-restore-cleanup",
                expected_snapshot_id=args.expected_snapshot_id,
            )
            print(f"global_postgresql_restore_receipt={receipt}")
            return result
        if args.mode == "support-inventory":
            fingerprint, snapshot = coordinator.inventory(args.support_sha, args.connection_binding)
            state_diagnostics = _format_directory_diagnostics(snapshot["state_directory_diagnostics"])
            backup_diagnostics = _format_directory_diagnostics(snapshot["backup_directory_diagnostics"])
            print("support_inventory=success")
            print(f"support_sha={args.support_sha}")
            print(f"support_state_directory={snapshot['state_directory_state']}")
            print(f"support_state_directory_diagnostics={state_diagnostics}")
            print(f"support_backup_directory={snapshot['backup_directory_state']}")
            print(f"support_backup_directory_diagnostics={backup_diagnostics}")
            print(f"support_fingerprint={fingerprint}")
            return 0
        if args.mode == "prepare-support":
            digest = coordinator.prepare(args.support_sha, args.connection_binding, args.approval_fingerprint)
            print("support_preparation=success")
            print(f"support_receipt_sha256={digest}")
            return 0
        if args.mode == "repair-support-backups-mode":
            coordinator.repair_backup_directory_mode(
                args.support_sha, args.connection_binding, args.approval_fingerprint,
            )
            print("support_backup_mode_repair=success")
            return 0
        if args.mode == "restore-support-inventory":
            fingerprint, view = coordinator.restore_inventory(
                args.support_sha, args.connection_binding, args.receipt_sha256,
            )
            snapshot = view["snapshot"]
            state_diagnostics = _format_directory_diagnostics(snapshot["state_directory_diagnostics"])
            backup_diagnostics = _format_directory_diagnostics(snapshot["backup_directory_diagnostics"])
            print("support_restore_inventory=success")
            print(f"support_receipt_sha256={args.receipt_sha256}")
            print(f"support_state_directory={snapshot['state_directory_state']}")
            print(f"support_state_directory_diagnostics={state_diagnostics}")
            print(f"support_backup_directory={snapshot['backup_directory_state']}")
            print(f"support_backup_directory_diagnostics={backup_diagnostics}")
            print(f"support_fingerprint={fingerprint}")
            return 0
        if args.mode == "backup-capacity-inventory":
            fingerprint, snapshot = coordinator.backup_capacity_inventory(
                args.support_sha, args.connection_binding,
            )
            docker = snapshot["docker"]
            postgres = snapshot["postgres"]
            print(f"backup_capacity_inventory={snapshot['completeness']}")
            print(f"backup_capacity_sha={snapshot['support_sha']}")
            print(f"backup_capacity_collected_at={snapshot['collected_at']}")
            print(f"backup_capacity_fingerprint={fingerprint}")
            print(f"backup_capacity_assessment={snapshot['assessment']}")
            print(f"backup_capacity_architecture={snapshot['architecture']}")
            print(f"backup_capacity_cpu_count={snapshot['cpu_count']}")
            for index, value in zip(("1m", "5m", "15m"), snapshot["cpu_load_milli"], strict=True):
                print(f"backup_capacity_cpu_load_{index}_milli={value}")
            print(f"backup_capacity_memory_total_bytes={snapshot['memory_total_bytes']}")
            print(f"backup_capacity_memory_available_bytes={snapshot['memory_available_bytes']}")
            for state in CAPACITY_CONTAINER_STATES:
                print(f"backup_capacity_containers_{state}={docker['container_states'][state]}")
            print(f"backup_capacity_volumes={docker['volume_count']}")
            print(f"backup_capacity_networks={docker['network_count']}")
            for name in ("published_host_ports", "listening_tcp_ports", "listening_udp_ports"):
                ports = docker[name]
                print(f"backup_capacity_{name}={','.join(str(port) for port in ports) if ports else 'none'}")
            for name in ("root_total_bytes", "root_available_bytes", "root_total_inodes", "root_available_inodes"):
                print(f"backup_capacity_docker_{name}={docker[name]}")
            print(f"backup_capacity_postgres_containers={postgres['container_count']}")
            print(f"backup_capacity_postgres_state={postgres['state']}")
            print(f"backup_capacity_postgres_health={postgres['health']}")
            print(f"backup_capacity_postgres_server_version={postgres['server_version']}")
            print(f"backup_capacity_postgres_version_status={postgres['version_status']}")
            return 0 if snapshot["completeness"] == "complete" else 1
        if args.mode == "backup-retirement-inventory":
            fingerprint, snapshot = coordinator.backup_retirement_inventory(
                args.support_sha, args.connection_binding,
            )
            print("backup_retirement_inventory=success")
            for name in ("runtime", "config", "state"):
                print(f"backup_{name}={'present' if snapshot[name]['present'] else 'absent'}")
            for name, value in snapshot["state_summary"].items():
                print(f"backup_local_{name}={value}")
            for name, state in snapshot["units"].items():
                unit = "service" if name.endswith(".service") else "timer"
                print(f"backup_{unit}={state['active']},{state['enabled']}")
            print(f"backup_picker_config={'present' if snapshot['picker_config']['present'] else 'absent'}")
            print(f"backup_picker_mount={snapshot['picker_mount']}")
            witnesses = snapshot["picker_witnesses"]
            print(f"backup_picker_witness_registered={'yes' if witnesses['registered'] else 'no'}")
            print(f"backup_picker_witness_fingerprint={witnesses['fingerprint']}")
            for name in ("inventory_count", "registered_count", "verified_count"):
                print(f"backup_picker_witness_{name}={witnesses[name]}")
            recovery = snapshot["picker_free_recovery"]
            print("backup_picker_free_recovery=verified")
            print(f"backup_picker_free_recovery_fingerprint={recovery['fingerprint']}")
            print(f"backup_picker_free_recovery_recipe_sha256={recovery['recipe_sha256']}")
            print(f"backup_picker_free_recovery_receipt_sha256={recovery['receipt_sha256']}")
            print(f"backup_picker_free_recovery_active_base_id={recovery['runtime_base']}")
            print(f"backup_picker_free_recovery_active_base_manifest_sha256={recovery['runtime_manifest_sha256']}")
            print(f"backup_picker_free_recovery_active_base_pointer_sha256={recovery['runtime_pointer_sha256']}")
            for service, item in recovery["services"].items():
                print(f"backup_picker_free_recovery_{service}_container={item['container_id']}")
                print(f"backup_picker_free_recovery_{service}_image={item['image_id']}")
                print(f"backup_picker_free_recovery_{service}_phase={item['phase']}")
                print(f"backup_picker_free_recovery_{service}_health={item['health']}")
            for index, mount in enumerate(snapshot["picker_mount_details"], start=1):
                print(f"backup_picker_mount_{index}_container={mount['container']}")
                print(f"backup_picker_mount_{index}_source={mount['source']}")
                print(f"backup_picker_mount_{index}_target={mount['target']}")
                print(f"backup_picker_mount_{index}_service={mount['service']}")
                print(f"backup_picker_mount_{index}_compose_files={mount['compose_files']}")
            for name, state in snapshot["health"].items():
                print(f"health_{name}={state}")
            print(f"backup_install_incomplete={'yes' if snapshot['incomplete_install'] else 'no'}")
            print(f"backup_retirement_fingerprint={fingerprint}")
            return 0
        if args.mode == "retire-backup-runtime":
            digest = coordinator.retire_backup_runtime(
                args.support_sha, args.connection_binding, args.approval_fingerprint,
            )
            print("backup_retirement=success")
            print(f"backup_retirement_receipt_sha256={digest}")
            return 0
        digest = coordinator.restore(args.support_sha, args.connection_binding, args.approval_fingerprint,
                                     args.receipt_sha256)
        print("support_restore=success")
        print(f"support_restore_receipt_sha256={digest}")
        return 0
    except SupportError as exc:
        print(f"support_error={exc.code}")
        return 1
    except BaseException as exc:  # noqa: BLE001 - CLI output must never expose an unhandled exception.
        print(f"support_error={_internal_error_code(exc)}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
