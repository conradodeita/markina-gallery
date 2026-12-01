import sys
from pathlib import Path
from uuid import uuid4

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import selective_postgresql_host as host


@pytest.mark.parametrize(
    "value",
    [
        b"sqlite:///fixture",
        b"postgresql+psycopg://fixture@otherhost:5432/fixture",
        b"postgresql+psycopg://fixture@host/fixture",
        b"postgresql+psycopg://fixture@127.0.0.1:5432/fixture?host=other",
        b"postgresql+psycopg://fixture@127.0.0.1:5432/fixture?sslmode=require&sslmode=disable",
        b"postgresql+psycopg://fixture@127.0.0.1:5432/fixture\nother",
    ],
)
def test_host_refuses_invalid_fixed_ledger_dsn(monkeypatch, value):
    monkeypatch.setattr(host, "_read_private_file", lambda *_a, **_kw: value)
    with pytest.raises(
        host.RestoreError, match="^selective_ledger_configuration_invalid$"
    ):
        host._selective_ledger_url()


def test_host_loads_only_fixed_ledger_dsn(monkeypatch):
    calls = []
    dsn = b"postgresql+psycopg://fixture@127.0.0.1:5432/fixture?connect_timeout=5"

    def read(path, *, max_bytes):
        calls.append((path, max_bytes))
        return dsn + b"\n"

    monkeypatch.setattr(host, "_read_private_file", read)
    assert host._selective_ledger_url() == dsn.decode()
    assert calls == [(host.HOST_CONFIG_DIR / "selective-ledger-dsn", 4096)]


def test_host_does_not_leak_database_exception(monkeypatch):
    monkeypatch.setattr(host, "_host_runtime_environment", lambda *_: {})
    monkeypatch.setattr(host, "_load_config", lambda *_: object())
    monkeypatch.setattr(
        host,
        "_selective_ledger_url",
        lambda: "postgresql+psycopg://fixture@127.0.0.1:5432/fixture",
    )

    def fail(*_args, **_kwargs):
        raise ValueError("fixture secret in library error")

    monkeypatch.setattr(host, "create_engine", fail)
    with pytest.raises(host.RestoreError, match="^selective_host_execution_failed$"):
        host.execute_selective_host(
            operation_id=uuid4(),
            run_id="12",
            attempt="1",
            sha="a" * 40,
            restic=Path("restic"),
            rclone=Path("rclone"),
        )
