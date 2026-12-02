"""Fixtures exclusivas; root Linux necessário para exercer metadata real."""
import json
import os
import stat
import sys
from copy import deepcopy

import pytest

from scripts import global_postgresql_writer_models as installer
from scripts import production_app_compose_bridge as bridge
from scripts.test_global_postgresql_backup_adoption import SECRET, fixture

pytestmark = pytest.mark.skipif(
    sys.platform != "linux" or os.geteuid() != 0, reason="requires root Linux metadata",
)


@pytest.fixture
def context(tmp_path, monkeypatch):
    # pytest's /tmp ancestors are world-writable; create the fixture under /root.
    import tempfile
    from pathlib import Path

    base = Path(tempfile.mkdtemp(prefix="pyp-model-fixture-", dir="/root"))
    base.chmod(0o700)
    monkeypatch.setattr(installer, "MODEL_ROOT", base)
    observed, expected = {}, {}
    for role in installer.CONSUMERS:
        item, image, binding = fixture(role)
        observed[role] = {"item": item, "image": image}
        expected[role] = binding
    yield base, observed, expected
    # Only fixture-owned synthetic files under a checked /root prefix.
    import shutil
    assert base.parent == Path("/root") and base.name.startswith("pyp-model-fixture-")
    shutil.rmtree(base)


def install(context, collect=None):
    _, observed, expected = context
    return installer.install_writer_models(
        "a" * 40, expected, collect=collect or (lambda: deepcopy(observed)),
        resolve_compose=json.loads,
    )


def test_atomic_private_models_preserve_literals_and_no_secret_in_receipt(context):
    base, _, _ = context
    result = install(context)
    assert SECRET not in json.dumps(result)
    assert result["services_modified"] is result["deployment_authorized"] is False
    directory = base / result["sha"] / result["runtime_digest"]
    assert {p.name for p in directory.iterdir()} == {
        "receipt.json", *(role + ".compose.json" for role in installer.CONSUMERS),
    }
    for path in directory.iterdir():
        info = path.lstat()
        assert info.st_uid == info.st_gid == 0 and info.st_nlink == 1
        assert stat.S_IMODE(info.st_mode) == 0o600
    assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    for role in installer.CONSUMERS:
        model = json.loads((directory / (role + ".compose.json")).read_text())
        assert SECRET in json.dumps(model)
        assert bridge.digest(bridge._decode_compose_literals(model)) == result["models"][role]
    before = {p: p.read_bytes() for p in directory.iterdir()}
    with pytest.raises(bridge.BridgeError, match="destination_exists"):
        install(context)
    assert {p: p.read_bytes() for p in directory.iterdir()} == before


def test_drift_before_publish_preserves_staging_without_publication(context):
    base, observed, _ = context
    calls = 0

    def collect():
        nonlocal calls
        calls += 1
        value = deepcopy(observed)
        if calls == 2:
            value["face-index-worker"]["item"]["Config"]["Env"].append("DRIFT=synthetic")
        return value

    with pytest.raises(bridge.BridgeError, match="runtime_rejected"):
        install(context, collect)
    children = list((base / ("a" * 40)).iterdir())
    assert len(children) == 1 and children[0].name.startswith(".staging-")


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "mode"])
def test_unsafe_lock_refused_before_collection(context, kind):
    base, _, _ = context
    target = base / "synthetic"
    target.write_bytes(b"fixture")
    target.chmod(0o600)
    lock = base / ".install.lock"
    if kind == "symlink":
        lock.symlink_to(target)
    elif kind == "hardlink":
        os.link(target, lock)
    else:
        lock.write_bytes(b"")
        lock.chmod(0o644)
    with pytest.raises(bridge.BridgeError):
        install(context, lambda: pytest.fail("unsafe lock must fail before collection"))
    assert target.read_bytes() == b"fixture"


def test_scope_and_collector_errors_are_sanitized(context):
    _, _, expected = context
    with pytest.raises(bridge.BridgeError, match="scope_invalid"):
        installer.install_writer_models("../bad", expected, collect=dict, resolve_compose=json.loads)

    def collect():
        raise ValueError(SECRET)

    with pytest.raises(bridge.BridgeError) as error:
        install(context, collect)
    assert SECRET not in str(error.value)


def test_atomic_publish_never_replaces_racing_destination(context):
    base, _, _ = context
    source, destination = base / "stage", base / "destination"
    source.mkdir(mode=0o700)
    destination.mkdir(mode=0o700)
    (destination / "keep").write_bytes(b"preserve")
    with pytest.raises(bridge.BridgeError, match="publish_refused"):
        installer._publish_no_replace(source, destination)
    assert source.exists() and (destination / "keep").read_bytes() == b"preserve"


def test_busy_lock_refuses_before_collecting_private_runtime(context):
    import fcntl

    base, _, _ = context
    fd = os.open(base / ".install.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(bridge.BridgeError, match="install_failed"):
            install(context, lambda: pytest.fail("busy lock must not collect"))
    finally:
        os.close(fd)


def test_unsafe_root_mode_rejected_before_creating_lock(context):
    base, _, _ = context
    base.chmod(0o755)
    with pytest.raises(bridge.BridgeError, match="mode_invalid"):
        install(context)
    assert not (base / ".install.lock").exists()
