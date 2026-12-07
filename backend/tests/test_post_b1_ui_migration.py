from pathlib import Path

import pytest
from alembic.config import Config

from app import post_b1_ui_migration as migration
from app.global_postgresql_backup_release_migration import ReleaseMigrationError


def test_historical_release_entrypoints_refuse_the_new_graph():
    from app.global_postgresql_backup_release_migration import _verified_config
    with pytest.raises(ReleaseMigrationError, match="post_b1_image_head_mismatch"):
        migration.verified_config()
    with pytest.raises(ReleaseMigrationError, match="image_revision_mismatch"):
        _verified_config()


@pytest.mark.parametrize("initial", [("20261113_0126",), ("20261204_0134",), (), ("other",)])
def test_no_upgrade_or_implicit_replay_from_another_revision(initial):
    calls = []
    with pytest.raises(ReleaseMigrationError, match="initial_revision"):
        migration.apply_palette(lambda: initial, calls.append)
    assert calls == []


def test_only_palette_revision_can_be_upgraded_and_must_be_observed():
    current = ["20261201_0133"]
    calls = []
    def upgrade(revision):
        calls.append(revision)
        current[:] = [revision]
    migration.apply_palette(lambda: current, upgrade)
    assert calls == ["20261204_0134"]
    assert current == ["20261204_0134"]
    with pytest.raises(ReleaseMigrationError, match="final_revision"):
        migration.apply_palette(lambda: ["20261201_0133"], calls.append)


def test_upgrade_error_is_sanitized_and_not_retried():
    calls = []
    def fail(revision):
        calls.append(revision)
        raise RuntimeError("private database secret")
    with pytest.raises(ReleaseMigrationError, match="^post_b1_migration_failed$"):
        migration.apply_palette(lambda: ["20261201_0133"], fail)
    assert calls == ["20261204_0134"]


@pytest.mark.parametrize("drift", ["content", "parent", "new_head", "branch", "dependency"])
def test_image_drift_precedes_database_access(tmp_path, monkeypatch, drift):
    versions = tmp_path / "versions"
    versions.mkdir()
    (versions / "base.py").write_text("revision='20261201_0133'\ndown_revision=None\n")
    original = Path(migration.__file__).parents[1] / "migrations/versions/20261204_0134_tenant_appearance_palette.py"
    source = original.read_text(encoding="utf-8")
    if drift == "content": source += "\n# altered migration\n"
    if drift == "parent": source = source.replace('down_revision = "20261201_0133"', 'down_revision = None')
    if drift == "branch": source = source.replace("branch_labels = None", "branch_labels = ('other',)")
    if drift == "dependency": source = source.replace("depends_on = None", "depends_on = '20261201_0133'")
    (versions / "palette.py").write_text(source, encoding="utf-8")
    if drift == "new_head":
        (versions / "extra.py").write_text("revision='extra'\ndown_revision='20261204_0134'\n")
    config = Config()
    config.set_main_option("script_location", str(tmp_path))
    monkeypatch.setattr(migration, "_config", lambda: config)
    monkeypatch.setattr(migration, "_read_database_revisions", lambda: pytest.fail("database must not be accessed"))
    assert migration.main(["apply-palette"]) == 1
