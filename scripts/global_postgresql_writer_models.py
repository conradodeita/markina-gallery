"""Instalação local privada B1; sem CLI, Docker mutável ou aprovação implícita."""
from __future__ import annotations

import ctypes
import json
import os
import re
import sys
import uuid
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path

from scripts import global_postgresql_backup_runtime as runtime
from scripts import production_app_compose_bridge as bridge

MODEL_ROOT = Path("/var/lib/markina-gallery/deploy-state/b1-writer-models")
CONSUMERS = runtime.WRITERS - {"api", "worker"}


def _private_directory(path: Path) -> None:
    bridge._validate_tree_no_symlink(path)
    # Every existing ancestor must be root-owned and not writable by others.
    for ancestor in (*reversed(path.parents), path):
        info = ancestor.lstat()
        if info.st_uid != 0 or info.st_gid != 0 or info.st_mode & 0o022:
            raise bridge.BridgeError("b1_model_parent_unsafe")
    bridge._root_metadata(path, directory=True, mode=0o700)


def _sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _publish_no_replace(source: Path, destination: Path) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    rename = getattr(libc, "renameat2", None)
    if rename is None:
        raise bridge.BridgeError("b1_model_atomic_publish_unavailable")
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(-100, os.fsencode(source), -100, os.fsencode(destination), 1) != 0:
        raise bridge.BridgeError("b1_model_publish_refused")


def install_writer_models(
    sha: str, expected: dict, *,
    collect: Callable[[], dict], resolve_compose: Callable[[str], dict],
) -> dict:
    """Caller must supply pinned code/approval and the shared release lock.

    collect returns role -> {item, image}; private payloads never enter receipts.
    This local lock serializes publication only, not deployment/quiescence.
    """
    if sys.platform != "linux" or os.geteuid() != 0:
        raise bridge.BridgeError("b1_model_root_linux_required")
    if (not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha)
            or not isinstance(expected, dict) or set(expected) != CONSUMERS):
        raise bridge.BridgeError("b1_model_scope_invalid")
    import fcntl

    expected = deepcopy(expected)
    descriptor = None
    try:
        _private_directory(MODEL_ROOT)
        descriptor = os.open(MODEL_ROOT / ".install.lock",
                             os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        bridge._root_metadata(MODEL_ROOT / ".install.lock", mode=0o600)
        info = os.fstat(descriptor)
        named = (MODEL_ROOT / ".install.lock").lstat()
        if (info.st_dev, info.st_ino) != (named.st_dev, named.st_ino):
            raise bridge.BridgeError("b1_model_lock_changed")
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)

        def observe() -> tuple[dict, dict]:
            try:
                observed = deepcopy(collect())
                if not isinstance(observed, dict) or set(observed) != CONSUMERS:
                    raise bridge.BridgeError("b1_model_scope_invalid")
                result = {}
                for role in sorted(CONSUMERS):
                    pair = observed[role]
                    if not isinstance(pair, dict) or set(pair) != {"item", "image"}:
                        raise bridge.BridgeError("b1_model_scope_invalid")
                    result[role] = runtime.prepare_writer_model_adoption(
                        role, pair["item"], pair["image"], **expected[role],
                    )
                return observed, result
            except Exception:  # noqa: BLE001 - callbacks can contain private payloads in errors
                # A collector/resolver exception can contain private data.
                raise bridge.BridgeError("b1_model_runtime_rejected") from None

        observed, prepared = observe()
        resolved = {}
        for role in sorted(CONSUMERS):
            pair = observed[role]
            resolved[role] = runtime.resolve_writer_model_adoption(
                prepared[role], pair["item"], pair["image"], resolve_compose=resolve_compose,
            )
        binding = {role: prepared[role].summary for role in sorted(CONSUMERS)}
        runtime_digest = bridge.digest(binding)
        sha_directory = MODEL_ROOT / sha
        if not os.path.lexists(sha_directory):
            sha_directory.mkdir(mode=0o700)
        _private_directory(sha_directory)
        destination = sha_directory / runtime_digest
        if os.path.lexists(destination):
            raise bridge.BridgeError("b1_model_destination_exists")
        stage = sha_directory / (".staging-" + uuid.uuid4().hex)
        stage.mkdir(mode=0o700)
        _private_directory(stage)
        models = {}
        for role, model in resolved.items():
            payload = json.dumps(bridge._escape_compose(model.private_document),
                                 sort_keys=True, separators=(",", ":")).encode()
            path = stage / (role + ".compose.json")
            bridge._write_private_file(path, payload)
            bridge._root_metadata(path, mode=0o600)
            if path.read_bytes() != payload:
                raise bridge.BridgeError("b1_model_write_mismatch")
            models[role] = bridge.digest(model.private_document)
        receipt = {"version": 1, "sha": sha, "runtime_digest": runtime_digest,
                   "runtime": binding, "models": models, "status": "installed",
                   "deployment_authorized": False, "services_modified": False}
        bridge._write_private_file(stage / "receipt.json",
                                   json.dumps(receipt, sort_keys=True).encode())
        bridge._root_metadata(stage / "receipt.json", mode=0o600)
        observe()  # Fresh complete collection, including health, before publication.
        _private_directory(MODEL_ROOT)
        _private_directory(sha_directory)
        _sync_directory(stage)
        _publish_no_replace(stage, destination)
        _sync_directory(sha_directory)
        return receipt
    except bridge.BridgeError:
        raise
    except Exception:  # noqa: BLE001 - filesystem/FFI errors must not expose private context
        raise bridge.BridgeError("b1_model_install_failed_staging_preserved") from None
    finally:
        if descriptor is not None:
            os.close(descriptor)
