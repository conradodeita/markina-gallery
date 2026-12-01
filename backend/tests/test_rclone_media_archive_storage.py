from __future__ import annotations

import hashlib
import json
import math
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from uuid import UUID

import pytest

from app.media_archive_storage import ArchiveDownloadReceipt
from app.rclone_media_archive_storage import (
    RcloneMediaArchiveConfig,
    RcloneMediaArchiveError,
    RcloneMediaArchiveStorage,
)

TENANT_ID = UUID("11111111-1111-4111-8111-111111111111")
OTHER_TENANT_ID = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
PROVIDER_ID = UUID("22222222-2222-4222-8222-222222222222")
OBJECT_KEY = (
    "11111111-1111-4111-8111-111111111111/"
    "33333333-3333-4333-8333-333333333333/"
    "44444444-4444-4444-8444-444444444444/"
    "55555555-5555-4555-8555-555555555555/"
    "66666666-6666-4666-8666-666666666666"
)


class _Output(BytesIO):
    def __init__(self, value: bytes):
        super().__init__(value)
        self.read_sizes: list[int] = []

    def read(self, size: int = -1) -> bytes:
        self.read_sizes.append(size)
        return super().read(size)


class _Input:
    def __init__(self):
        self.parts: list[bytes] = []
        self.closed = False
        self.write_sizes: list[int] = []

    def write(self, value: bytes | memoryview) -> int:
        data = bytes(value)
        self.parts.append(data)
        self.write_sizes.append(len(data))
        return len(data)

    def close(self) -> None:
        self.closed = True

    def value(self) -> bytes:
        return b"".join(self.parts)


class _FakeRcloneState:
    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.calls: list[tuple[list[str], dict[str, object], _FakeProcess]] = []
        self.stream_inputs: list[_Input] = []
        self.stream_outputs: list[_Output] = []
        self.force_running_command: str | None = None
        self.stat_overrides: dict[str, tuple[int, bytes]] = {}
        self.directories: set[str] = set()
        self.mkdir_return_code = 0
        self.missing_stat_code = 4
        self.list_return_code = 0
        self.list_output = b"[\n]\n"

    def popen(self, args: list[str], **kwargs: object) -> _FakeProcess:
        command = args[3]
        remote_path = args[9] if command == "lsjson" and "--include" in args else (
            args[5] if command == "lsjson" else args[4])
        if command == "lsjson" and "--include" in args:
            process = _FakeProcess(self, args, kwargs, return_code=self.list_return_code, output=self.list_output)
        elif command == "lsjson":
            content = self.objects.get(remote_path)
            override = self.stat_overrides.get(remote_path)
            if override is not None:
                process = _FakeProcess(
                    self, args, kwargs, return_code=override[0], output=override[1],
                )
            elif content is None:
                missing = self.missing_stat_code if remote_path.rsplit("/", 1)[0] in self.directories else 3
                result = None if self.force_running_command == command else missing
                process = _FakeProcess(self, args, kwargs, return_code=result, output=b"")
            else:
                metadata = {
                    "Name": remote_path.rsplit("/", 1)[-1],
                    "Size": len(content),
                    "IsDir": False,
                }
                process = _FakeProcess(
                    self, args, kwargs, return_code=0,
                    output=json.dumps(metadata, separators=(",", ":")).encode("utf-8"),
                )
        elif command == "mkdir":
            if self.mkdir_return_code == 0:
                self.directories.add(remote_path)
            process = _FakeProcess(self, args, kwargs, return_code=self.mkdir_return_code, output=b"")
        elif command == "cat":
            content = self.objects.get(remote_path)
            output = b"" if content is None else content
            process = _FakeProcess(self, args, kwargs, return_code=4 if content is None else 0, output=output)
        elif command == "rcat":
            process = _FakeProcess(self, args, kwargs, return_code=None, output=b"")
            self.stream_inputs.append(process.stdin)
        elif command == "deletefile":
            process = _FakeProcess(self, args, kwargs, return_code=None, output=b"")
        else:
            raise AssertionError(f"Unexpected command: {command}")
        if process.stdout is not None:
            self.stream_outputs.append(process.stdout)
        self.calls.append((args, kwargs, process))
        return process


class _FakeProcess:
    def __init__(
        self,
        state: _FakeRcloneState,
        args: list[str],
        kwargs: dict[str, object],
        *,
        return_code: int | None,
        output: bytes,
    ):
        self.state = state
        self.args = args
        self.kwargs = kwargs
        self.returncode = return_code
        self.stdout = _Output(output) if kwargs.get("stdout") is not None and kwargs.get("stdout") != -3 else None
        self.stdin = _Input() if kwargs.get("stdin") != -3 else None
        self.killed = False
        self.reaped = False

    def poll(self) -> int | None:
        return self.returncode

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9

    def wait(self, timeout: float | None = None) -> int:
        del timeout
        if self.returncode is None:
            command = self.args[3]
            remote_path = self.args[4]
            if command == "rcat":
                assert self.stdin is not None and self.stdin.closed
                self.state.objects[remote_path] = self.stdin.value()
            elif command == "deletefile":
                if remote_path not in self.state.objects:
                    self.returncode = 4
                    return self.returncode
                del self.state.objects[remote_path]
            self.returncode = 0
        self.reaped = True
        return self.returncode


class _ImmediateTimer:
    def __init__(self, _interval: float, function, *, args: tuple[object, ...]):
        self.function = function
        self.args = args
        self.daemon = False

    def start(self) -> None:
        self.function(*self.args)

    def cancel(self) -> None:
        pass


class _RecordingSource(BytesIO):
    def __init__(self, value: bytes):
        super().__init__(value)
        self.read_sizes: list[int] = []

    def read(self, size: int = -1) -> bytes:
        self.read_sizes.append(size)
        return super().read(size)


class _RecordingDestination:
    def __init__(self):
        self.parts: list[bytes] = []
        self.write_sizes: list[int] = []

    def write(self, value: bytes) -> int:
        self.parts.append(value)
        self.write_sizes.append(len(value))
        return len(value)

    def value(self) -> bytes:
        return b"".join(self.parts)


def _adapter(tmp_path: Path) -> tuple[RcloneMediaArchiveStorage, _FakeRcloneState]:
    executable = tmp_path / "rclone-test.exe"
    executable.write_bytes(b"synthetic executable placeholder")
    config_file = tmp_path / "rclone-test.conf"
    config_file.write_text("[crypt-test]\ntype = crypt\n", encoding="utf-8")
    config = RcloneMediaArchiveConfig(
        executable=executable,
        config_file=config_file,
        remote_name="crypt-test",
        media_root="synthetic-media-root",
        tenant_id=TENANT_ID,
        provider_id=PROVIDER_ID,
        chunk_bytes=1024,
        max_object_bytes=1024 * 1024,
        timeout_seconds=5,
        max_read_attempts=2,
    )
    return RcloneMediaArchiveStorage(config=config), _FakeRcloneState()


def test_adapter_uses_explicit_shell_free_tenant_namespace_and_stays_inactive_until_called(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, state = _adapter(tmp_path)
    monkeypatch.setattr("app.rclone_media_archive_storage.subprocess.Popen", state.popen)
    monkeypatch.setenv("RCLONE_CONFIG", "synthetic-unapproved-config")
    monkeypatch.setenv("RCLONE_REMOTE", "synthetic-unapproved-remote")
    assert state.calls == []

    payload = b"synthetic tenant A object"
    remote = adapter.upload_object(
        object_key=OBJECT_KEY,
        mime_type="image/jpeg",
        size_bytes=len(payload),
        sha256=hashlib.sha256(payload).hexdigest(),
        stream=BytesIO(payload),
    )

    assert remote.size_bytes == len(payload)
    assert remote.mime_type == "image/jpeg"
    media_paths = [
        args[4] for args, _kwargs, _process in state.calls if args[3] == "rcat"
    ]
    assert len(media_paths) == 2
    assert all(
        path.startswith(f"crypt-test:synthetic-media-root/{TENANT_ID}/")
        for path in media_paths
    )
    assert media_paths[1] == f"{media_paths[0]}.metadata.json"
    metadata = json.loads(state.objects[media_paths[1]])
    assert metadata["tenant_id"] == str(TENANT_ID)
    assert metadata["provider_id"] == str(PROVIDER_ID)
    assert metadata["remote_object_id"] == remote.remote_id
    assert all(kwargs["shell"] is False and kwargs["env"] == {} for _, kwargs, _ in state.calls)
    assert all(kwargs["cwd"] == str(tmp_path) for _, kwargs, _ in state.calls)
    assert {args[3] for args, _kwargs, _process in state.calls} <= {"mkdir", "lsjson", "rcat", "cat"}
    assert state.calls[0][0][3:5] == ["mkdir", media_paths[0].rsplit("/", 1)[0]]

    calls_before_rejection = len(state.calls)
    other_tenant_key = OBJECT_KEY.replace(str(TENANT_ID), str(OTHER_TENANT_ID), 1)
    with pytest.raises(RcloneMediaArchiveError) as error:
        adapter.upload_object(
            object_key=other_tenant_key,
            mime_type="image/jpeg",
            size_bytes=len(payload),
            sha256=hashlib.sha256(payload).hexdigest(),
            stream=BytesIO(payload),
        )
    assert error.value.code == "authorization"
    assert len(state.calls) == calls_before_rejection


def test_upload_stops_when_private_directory_cannot_be_established(tmp_path, monkeypatch):
    adapter, state = _adapter(tmp_path)
    state.mkdir_return_code = 3
    monkeypatch.setattr("app.rclone_media_archive_storage.subprocess.Popen", state.popen)
    payload = b"synthetic"
    with pytest.raises(RcloneMediaArchiveError):
        adapter.upload_object(object_key=OBJECT_KEY, mime_type="image/jpeg",
                              size_bytes=len(payload), sha256=hashlib.sha256(payload).hexdigest(),
                              stream=BytesIO(payload))
    assert [args[3] for args, _, _ in state.calls] == ["mkdir"]
    assert state.objects == {}


@pytest.mark.parametrize("listing", [b"[\n]\n", b"[{\"Name\":\"contradiction\"}]", b"invalid"])
def test_directory_missing_stat_requires_successful_empty_exact_lookup(tmp_path, monkeypatch, listing):
    adapter, state = _adapter(tmp_path)
    state.missing_stat_code = 3
    state.list_output = listing
    monkeypatch.setattr("app.rclone_media_archive_storage.subprocess.Popen", state.popen)
    payload = b"synthetic"
    def upload():
        return adapter.upload_object(object_key=OBJECT_KEY, mime_type="image/jpeg",
                                     size_bytes=len(payload), sha256=hashlib.sha256(payload).hexdigest(),
                                     stream=BytesIO(payload))
    if listing.strip().replace(b"\n", b"") == b"[]":
        assert upload().size_bytes == len(payload)
    else:
        with pytest.raises(RcloneMediaArchiveError):
            upload()
        assert state.objects == {}
    query = next(args for args, _, _ in state.calls if "--include" in args)
    assert query[4:9] == ["--files-only", "--max-depth", "1", "--include", query[8]]
    assert query[8] == f"/{OBJECT_KEY.rsplit('/', 1)[1]}.bin"


def test_adapter_streams_verifies_sidecar_and_retries_same_key_without_overwrite(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, state = _adapter(tmp_path)
    monkeypatch.setattr("app.rclone_media_archive_storage.subprocess.Popen", state.popen)
    payload = bytes(range(251)) * 83
    expected_sha256 = hashlib.sha256(payload).hexdigest()
    source = _RecordingSource(payload)
    uploaded = adapter.upload_object(
        object_key=OBJECT_KEY,
        mime_type="image/jpeg",
        size_bytes=len(payload),
        sha256=expected_sha256,
        stream=source,
    )

    media_write_count = sum(args[3] == "rcat" for args, _kwargs, _ in state.calls)
    retried = adapter.upload_object(
        object_key=OBJECT_KEY,
        mime_type="image/jpeg",
        size_bytes=len(payload),
        sha256=expected_sha256,
        stream=_RecordingSource(payload),
    )
    assert retried == uploaded
    assert sum(args[3] == "rcat" for args, _kwargs, _ in state.calls) == media_write_count

    remote = adapter.read_object(remote_id=uploaded.remote_id)
    assert remote == uploaded
    destination = _RecordingDestination()
    receipt = adapter.download_object(remote_id=uploaded.remote_id, destination=destination)
    assert receipt == ArchiveDownloadReceipt(len(payload), expected_sha256)
    assert destination.value() == payload
    assert max(source.read_sizes) <= 1024
    assert max(state.stream_inputs[0].write_sizes) <= 1024
    media_reads = [
        process.stdout.read_sizes
        for args, _kwargs, process in state.calls
        if args[3] == "cat" and args[4].endswith(".bin")
    ]
    assert media_reads and all(size <= 1024 for sizes in media_reads for size in sizes)
    assert max(destination.write_sizes) <= 1024


def test_watchdog_timeout_is_reported_with_stable_sanitized_code(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, state = _adapter(tmp_path)
    monkeypatch.setattr("app.rclone_media_archive_storage.subprocess.Popen", state.popen)
    monkeypatch.setattr("app.rclone_media_archive_storage.threading.Timer", _ImmediateTimer)
    state.force_running_command = "lsjson"
    payload = b"synthetic timeout marker"

    with pytest.raises(RcloneMediaArchiveError) as error:
        adapter.upload_object(
            object_key=OBJECT_KEY,
            mime_type="image/jpeg",
            size_bytes=len(payload),
            sha256=hashlib.sha256(payload).hexdigest(),
            stream=BytesIO(payload),
        )

    assert error.value.code == "timeout"
    assert "synthetic timeout marker" not in str(error.value)
    assert [args[3] for args, _, _ in state.calls] == ["mkdir", "lsjson"]
    assert state.calls[1][2].killed is True
    assert state.calls[1][2].reaped is True
    assert not any(args[3] == "rcat" for args, _kwargs, _ in state.calls)


@pytest.mark.parametrize(
    "response_kind",
    ["invalid_json", "duplicate_key", "non_object", "directory", "indeterminate"],
)
def test_stat_rejects_invalid_or_ambiguous_exact_lookup_before_side_effects(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    response_kind: str,
) -> None:
    adapter, state = _adapter(tmp_path)
    monkeypatch.setattr("app.rclone_media_archive_storage.subprocess.Popen", state.popen)
    payload = b"synthetic existing object"
    remote = adapter.upload_object(
        object_key=OBJECT_KEY,
        mime_type="image/jpeg",
        size_bytes=len(payload),
        sha256=hashlib.sha256(payload).hexdigest(),
        stream=BytesIO(payload),
    )
    media_path = next(path for path in state.objects if path.endswith(".bin"))
    expected_name = media_path.rsplit("/", 1)[-1]
    responses: dict[str, bytes] = {
        "invalid_json": b"{invalid",
        "duplicate_key": b'{"Name":"a","Name":"b","Size":1,"IsDir":false}',
        "non_object": b"[]",
        "directory": json.dumps(
            {"Name": expected_name, "Size": len(payload), "IsDir": True},
            separators=(",", ":"),
        ).encode("utf-8"),
        "indeterminate": b"",
    }
    state.calls.clear()
    status_code = 3 if response_kind == "indeterminate" else 0
    state.stat_overrides[media_path] = (status_code, responses[response_kind])
    if response_kind == "indeterminate":
        state.list_return_code = 3

    with pytest.raises(RcloneMediaArchiveError) as error:
        adapter.read_object(remote_id=remote.remote_id)

    assert error.value.code in {"conflict", "io"}
    assert "synthetic" not in str(error.value)
    assert len(state.calls) == (2 if response_kind == "indeterminate" else 1)
    assert state.calls[0][0][3] == "lsjson"


def test_partial_pair_fails_closed_and_delete_removes_only_exact_object(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, state = _adapter(tmp_path)
    monkeypatch.setattr("app.rclone_media_archive_storage.subprocess.Popen", state.popen)
    first_payload = b"synthetic object A"
    first = adapter.upload_object(
        object_key=OBJECT_KEY,
        mime_type="image/jpeg",
        size_bytes=len(first_payload),
        sha256=hashlib.sha256(first_payload).hexdigest(),
        stream=BytesIO(first_payload),
    )
    second_key = OBJECT_KEY.rsplit("/", 1)[0] + "/77777777-7777-4777-8777-777777777777"
    second_payload = b"synthetic object B"
    adapter.upload_object(
        object_key=second_key,
        mime_type="image/png",
        size_bytes=len(second_payload),
        sha256=hashlib.sha256(second_payload).hexdigest(),
        stream=BytesIO(second_payload),
    )
    first_media = next(path for path in state.objects if path.endswith(f"{OBJECT_KEY.rsplit('/', 1)[1]}.bin"))
    first_sidecar = f"{first_media}.metadata.json"
    original_sidecar = state.objects[first_sidecar]
    second_paths = {path for path in state.objects if second_key.rsplit("/", 1)[1] in path}
    assert len(second_paths) == 2

    del state.objects[first_sidecar]
    state.calls.clear()
    with pytest.raises(RcloneMediaArchiveError) as read_error:
        adapter.read_object(remote_id=first.remote_id)
    assert read_error.value.code == "conflict"
    with pytest.raises(RcloneMediaArchiveError) as upload_error:
        adapter.upload_object(
            object_key=OBJECT_KEY,
            mime_type="image/jpeg",
            size_bytes=len(first_payload),
            sha256=hashlib.sha256(first_payload).hexdigest(),
            stream=BytesIO(first_payload),
        )
    assert upload_error.value.code == "conflict"
    with pytest.raises(RcloneMediaArchiveError) as delete_error:
        adapter.delete_object(remote_id=first.remote_id)
    assert delete_error.value.code == "conflict"
    assert not any(args[3] == "deletefile" for args, _kwargs, _ in state.calls)
    assert not any(args[3] == "rcat" for args, _kwargs, _ in state.calls)

    mismatched_sidecar = json.loads(original_sidecar)
    mismatched_sidecar["provider_id"] = str(OTHER_TENANT_ID)
    state.objects[first_sidecar] = json.dumps(mismatched_sidecar).encode("utf-8")
    state.calls.clear()
    with pytest.raises(RcloneMediaArchiveError) as mismatch_error:
        adapter.read_object(remote_id=first.remote_id)
    assert mismatch_error.value.code == "conflict"
    assert not any(args[3] in {"rcat", "deletefile"} for args, _kwargs, _ in state.calls)

    state.objects[first_sidecar] = original_sidecar
    state.calls.clear()
    before = set(state.objects)
    adapter.delete_object(remote_id=first.remote_id)
    expected_deleted = {first_media, first_sidecar}
    assert len(expected_deleted) == 2
    assert set(state.objects) == before - expected_deleted
    assert {args[3] for args, _kwargs, _ in state.calls} <= {"lsjson", "cat", "deletefile"}
    deleted_paths = [args[4] for args, _kwargs, _ in state.calls if args[3] == "deletefile"]
    assert deleted_paths == [first_media, first_sidecar]
    assert second_paths <= set(state.objects)

    calls_before_repeat = len(state.calls)
    adapter.delete_object(remote_id=first.remote_id)
    assert not any(args[3] == "deletefile" for args, _kwargs, _ in state.calls[calls_before_repeat:])


def test_config_rejects_missing_paths_and_non_finite_or_unbounded_limits(
    tmp_path: Path,
) -> None:
    adapter, _state = _adapter(tmp_path)
    config = adapter._config
    invalid_changes = [
        {"executable": Path("relative-rclone.exe")},
        {"executable": tmp_path / "missing-rclone.exe"},
        {"config_file": Path("relative-rclone.conf")},
        {"config_file": tmp_path / "missing-rclone.conf"},
        {"remote_name": "../escape"},
        {"media_root": "synthetic/../escape"},
        {"tenant_id": str(TENANT_ID)},
        {"provider_id": str(PROVIDER_ID)},
        {"chunk_bytes": 0},
        {"chunk_bytes": 1024 * 1024 + 1},
        {"max_object_bytes": 0},
        {"max_object_bytes": True},
        {"max_read_attempts": 0},
        {"max_read_attempts": True},
        {"max_read_attempts": 1.5},
        {"timeout_seconds": 0},
        {"timeout_seconds": math.nan},
        {"timeout_seconds": math.inf},
        {"timeout_seconds": True},
    ]

    with pytest.raises(RcloneMediaArchiveError) as absent_error:
        RcloneMediaArchiveStorage(config=None)  # type: ignore[arg-type]
    assert absent_error.value.code == "config"
    for changes in invalid_changes:
        with pytest.raises(RcloneMediaArchiveError) as error:
            replace(config, **changes)
        assert error.value.code == "config"


def test_hostile_object_and_remote_ids_are_rejected_before_transport(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, state = _adapter(tmp_path)
    monkeypatch.setattr("app.rclone_media_archive_storage.subprocess.Popen", state.popen)
    payload = b"synthetic hostile path test"
    hostile_keys = [
        OBJECT_KEY.replace("44444444-4444-4444-8444-444444444444", "../escape"),
        OBJECT_KEY.replace("/", "\\", 1),
        OBJECT_KEY.replace(str(TENANT_ID), str(OTHER_TENANT_ID), 1),
    ]
    for hostile_key in hostile_keys:
        with pytest.raises(RcloneMediaArchiveError):
            adapter.upload_object(
                object_key=hostile_key,
                mime_type="image/jpeg",
                size_bytes=len(payload),
                sha256=hashlib.sha256(payload).hexdigest(),
                stream=BytesIO(payload),
            )
    for hostile_remote_id in ("../escape", "r1_../../escape", "r2_invalid"):
        with pytest.raises(RcloneMediaArchiveError):
            adapter.read_object(remote_id=hostile_remote_id)
    assert state.calls == []


def test_upload_rejects_declared_and_observed_size_over_limit_before_transport(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, state = _adapter(tmp_path)
    monkeypatch.setattr("app.rclone_media_archive_storage.subprocess.Popen", state.popen)
    declared_size = adapter._config.max_object_bytes + 1
    with pytest.raises(RcloneMediaArchiveError) as declared_error:
        adapter.upload_object(
            object_key=OBJECT_KEY,
            mime_type="image/jpeg",
            size_bytes=declared_size,
            sha256="0" * 64,
            stream=BytesIO(),
        )
    assert declared_error.value.code == "conflict"

    oversized_stream = b"x" * (adapter._config.max_object_bytes + 1)
    with pytest.raises(RcloneMediaArchiveError) as source_error:
        adapter.upload_object(
            object_key=OBJECT_KEY,
            mime_type="image/jpeg",
            size_bytes=1,
            sha256=hashlib.sha256(b"x").hexdigest(),
            stream=BytesIO(oversized_stream),
        )
    assert source_error.value.code == "conflict"
    assert state.calls == []


@pytest.mark.parametrize(
    "mutation",
    ["missing_mime", "invalid_mime", "provider", "object", "remote_id", "size", "oversize", "sha256"],
)
def test_sidecar_rejects_missing_divergent_or_oversized_metadata(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mutation: str,
) -> None:
    adapter, state = _adapter(tmp_path)
    monkeypatch.setattr("app.rclone_media_archive_storage.subprocess.Popen", state.popen)
    payload = b"synthetic sidecar metadata"
    remote = adapter.upload_object(
        object_key=OBJECT_KEY,
        mime_type="image/jpeg",
        size_bytes=len(payload),
        sha256=hashlib.sha256(payload).hexdigest(),
        stream=BytesIO(payload),
    )
    media_path = next(path for path in state.objects if path.endswith(f"{OBJECT_KEY.rsplit('/', 1)[1]}.bin"))
    sidecar_path = f"{media_path}.metadata.json"
    original_sidecar = state.objects[sidecar_path]
    changed = json.loads(original_sidecar)
    if mutation == "missing_mime":
        del changed["mime_type"]
        state.objects[sidecar_path] = json.dumps(changed).encode("utf-8")
    elif mutation == "invalid_mime":
        changed["mime_type"] = None
        state.objects[sidecar_path] = json.dumps(changed).encode("utf-8")
    elif mutation == "provider":
        changed["provider_id"] = str(OTHER_TENANT_ID)
        state.objects[sidecar_path] = json.dumps(changed).encode("utf-8")
    elif mutation == "object":
        changed["object_id"] = str(OTHER_TENANT_ID)
        state.objects[sidecar_path] = json.dumps(changed).encode("utf-8")
    elif mutation == "remote_id":
        changed["remote_object_id"] = "r1_other-object"
        state.objects[sidecar_path] = json.dumps(changed).encode("utf-8")
    elif mutation == "size":
        changed["size_bytes"] += 1
        state.objects[sidecar_path] = json.dumps(changed).encode("utf-8")
    elif mutation == "oversize":
        state.objects[sidecar_path] = b"x" * 1025
    elif mutation == "sha256":
        changed["sha256"] = "0" * 64
        state.objects[sidecar_path] = json.dumps(changed).encode("utf-8")
    state.calls.clear()

    with pytest.raises(RcloneMediaArchiveError) as error:
        if mutation == "sha256":
            adapter.download_object(remote_id=remote.remote_id, destination=BytesIO())
        else:
            adapter.read_object(remote_id=remote.remote_id)

    assert error.value.code == "conflict"
    assert "synthetic" not in str(error.value)
    assert not any(args[3] in {"rcat", "deletefile"} for args, _kwargs, _ in state.calls)


def test_subprocess_failure_output_is_sanitized_and_fail_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, state = _adapter(tmp_path)
    monkeypatch.setattr("app.rclone_media_archive_storage.subprocess.Popen", state.popen)
    payload = b"synthetic process failure"
    remote = adapter.upload_object(
        object_key=OBJECT_KEY,
        mime_type="image/jpeg",
        size_bytes=len(payload),
        sha256=hashlib.sha256(payload).hexdigest(),
        stream=BytesIO(payload),
    )
    media_path = next(path for path in state.objects if path.endswith(f"{OBJECT_KEY.rsplit('/', 1)[1]}.bin"))
    state.calls.clear()
    state.stat_overrides[media_path] = (7, b"synthetic-secret-process-output")

    with pytest.raises(RcloneMediaArchiveError) as error:
        adapter.read_object(remote_id=remote.remote_id)

    assert error.value.code == "io"
    assert "synthetic-secret-process-output" not in str(error.value)
    assert state.calls[0][0][3] == "lsjson"


@pytest.mark.parametrize(
    ("fault", "expected_status", "expected_reservation", "debits"),
    [
        ("transient", "completed", "consumed", [-2]),
        ("exhausted", "failed", "released", []),
        ("promotion_unknown", "reconciliation_required", "reconciliation_required", []),
    ],
)
def test_paid_restore_retries_read_within_claim_and_settles_once(
    tmp_path, monkeypatch, fault, expected_status, expected_reservation, debits,
):
    import sqlalchemy as sa
    from sqlalchemy.orm import Session

    from app import media_archive_executor as executor
    from app.auth import (
        MediaArchiveOperation,
        MediaArchiveRecoveryCreditReservation,
        PhotographerCreditEntry,
    )
    from app.media_archive_staging import VolumeCapacity
    from app.media_archive_worker import claim_next_operation
    from tests.test_media_archive_executor import _provider_router, _restore_fixture

    template, state = _adapter(tmp_path)
    monkeypatch.setattr("app.rclone_media_archive_storage.subprocess.Popen", state.popen)

    def factory(tenant_id, provider_id):
        return RcloneMediaArchiveStorage(config=replace(template._config, tenant_id=tenant_id, provider_id=provider_id))

    (
        engine, _tenant_id, _gallery, _folder, cycle_id, _archive_id, restore_id, _selections,
        _photos, payloads, _source_root, staging_root, storage, claim,
    ) = _restore_fixture(tmp_path, monkeypatch, photo_count=1, provider_routed=True, storage_factory=factory)
    media_path = next(key for key, value in state.objects.items() if value in payloads.values())
    router = _provider_router(engine, cycle_id, storage)
    observed = []
    if fault == "promotion_unknown":
        original_promote = executor._promote_verified_object

        def interrupt_after_promotion(**kwargs):
            original_promote(**kwargs)
            raise OSError("synthetic lost promotion confirmation")

        monkeypatch.setattr(executor, "_promote_verified_object", interrupt_after_promotion)

    with Session(engine) as db:
        def read_with_fault(args, **kwargs):
            process = state.popen(args, **kwargs)
            if args[3:5] == ["cat", media_path]:
                operation = db.get(MediaArchiveOperation, restore_id)
                observed.append((operation.id, operation.lease_token, operation.attempts))
                if fault == "exhausted" or len(observed) == 1:
                    process.returncode = 5
                    process.stdout = _Output(b"")
            return process

        monkeypatch.setattr("app.rclone_media_archive_storage.subprocess.Popen", read_with_fault)
        result = executor.execute_restore_operation(
            db, claim, storage_resolver=router.resolve, staging_root=staging_root,
            capacity_provider=lambda _: VolumeCapacity("a" * 64, 100 * 1024**3, 90 * 1024**3),
        )
        assert observed == [(restore_id, claim.lease_token, 1)] * 2
        assert result.status == expected_status
        assert db.scalar(sa.select(MediaArchiveRecoveryCreditReservation.status).where(
            MediaArchiveRecoveryCreditReservation.operation_id == restore_id,
        )) == expected_reservation
        assert list(db.scalars(sa.select(PhotographerCreditEntry.delta).where(
            PhotographerCreditEntry.archive_operation_id == restore_id,
        ))) == debits
        assert claim_next_operation(db) is None
    engine.dispose()
