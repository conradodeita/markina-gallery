from __future__ import annotations

from pathlib import Path

import pytest
from alembic.config import Config

from app import global_postgresql_backup_release_migration as migration
from app.global_postgresql_backup_release_migration import (
    EXPECTED_START,
    MIGRATION_REVISIONS,
    ReleaseMigrationError,
    apply_backup_migration_chain,
)


def test_applies_only_the_explicit_chain_and_checks_each_revision() -> None:
    current = [EXPECTED_START]
    calls: list[str] = []

    def upgrade(revision: str) -> None:
        calls.append(revision)
        current[:] = [revision]

    completed = apply_backup_migration_chain(lambda: current, upgrade)

    approved_revisions = (
        "20261127_0127", "20261128_0128", "20261128_0129",
        "20261130_0130", "20261130_0131", "20261130_0132", "20261201_0133",
    )
    assert completed == approved_revisions
    assert calls == list(approved_revisions)
    assert current == ["20261201_0133"]


def test_wrong_initial_revision_refuses_before_any_upgrade() -> None:
    calls: list[str] = []

    with pytest.raises(ReleaseMigrationError, match="initial_revision_mismatch"):
        apply_backup_migration_chain(lambda: ("20261127_0127",), calls.append)

    assert calls == []


@pytest.mark.parametrize("failed_revision", (
    "20261127_0127", "20261128_0128", "20261128_0129",
    "20261130_0130", "20261130_0131", "20261130_0132", "20261201_0133",
))
def test_interrupted_migration_stops_without_following_revision_or_downgrade(
    failed_revision: str,
) -> None:
    current = [EXPECTED_START]
    calls: list[str] = []

    def interrupt(revision: str) -> None:
        calls.append(revision)
        if revision == failed_revision:
            raise RuntimeError("synthetic interruption")
        current[:] = [revision]

    with pytest.raises(ReleaseMigrationError, match="migration_step_failed"):
        apply_backup_migration_chain(lambda: current, interrupt)

    failure_index = MIGRATION_REVISIONS.index(failed_revision)
    assert calls == list(MIGRATION_REVISIONS[:failure_index + 1])
    assert current == [MIGRATION_REVISIONS[failure_index - 1] if failure_index else EXPECTED_START]


def test_wrong_intermediate_revision_stops_before_next_upgrade() -> None:
    current = [EXPECTED_START]
    calls: list[str] = []

    def upgrade_to_wrong_revision(revision: str) -> None:
        calls.append(revision)
        current[:] = ["20261128_0128"]

    with pytest.raises(ReleaseMigrationError, match="step_revision_mismatch"):
        apply_backup_migration_chain(lambda: current, upgrade_to_wrong_revision)

    assert calls == [MIGRATION_REVISIONS[0]]


def test_final_revision_must_remain_exact_after_chain() -> None:
    current = [EXPECTED_START]
    calls: list[str] = []
    reads = 0

    def read_revisions() -> list[str]:
        nonlocal reads
        reads += 1
        return ["other_head"] if reads == len(MIGRATION_REVISIONS) + 2 else current

    def upgrade(revision: str) -> None:
        calls.append(revision)
        current[:] = [revision]

    with pytest.raises(ReleaseMigrationError, match="final_revision_mismatch"):
        apply_backup_migration_chain(read_revisions, upgrade)

    assert calls == list(MIGRATION_REVISIONS)


@pytest.mark.parametrize("drift", ["none", "new_head", "side_branch", "extra_intermediate"])
def test_entrypoints_require_the_approved_migration_graph_before_database_access(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, drift: str,
) -> None:
    versions = tmp_path / "versions"
    versions.mkdir()
    chain = [
        "20261113_0126", "20261127_0127", "20261128_0128", "20261128_0129",
        "20261130_0130", "20261130_0131", "20261130_0132", "20261201_0133",
    ]
    if drift == "extra_intermediate":
        chain.insert(2, "extra_revision")

    def write_revision(revision: str, parent: str | None) -> None:
        (versions / f"{revision}.py").write_text(
            f"revision = {revision!r}\ndown_revision = {parent!r}\n", encoding="utf-8",
        )

    for index, revision in enumerate(chain):
        write_revision(revision, chain[index - 1] if index else None)
    if drift in {"new_head", "side_branch"}:
        write_revision("other_head", chain[-1] if drift == "new_head" else chain[0])

    config = Config()
    config.set_main_option("script_location", str(tmp_path))
    monkeypatch.setattr(migration, "_config", lambda: config)
    if drift == "none":
        assert migration._verified_config() is config
        return

    def unexpected_read() -> tuple[str, ...]:
        pytest.fail("accessed database with an unapproved migration graph")

    monkeypatch.setattr(migration, "_read_database_revisions", unexpected_read)
    assert migration.main(["check"]) == 1
    assert migration.main(["apply-backup-chain"]) == 1


def test_palette_image_requires_own_release_chain_before_database_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected_read() -> tuple[str, ...]:
        pytest.fail("image graph validation must not connect to a database")

    monkeypatch.setattr(migration, "_read_database_revisions", unexpected_read)
    scripts = migration.ScriptDirectory.from_config(migration._config())
    assert scripts.get_heads() == ["20261230_0139"]
    assert scripts.get_revision("20261230_0139").down_revision == "20261213_0138"
    assert scripts.get_revision("20261213_0138").down_revision == "20261211_0137"
    assert scripts.get_revision("20261211_0137").down_revision == "20261209_0136"
    assert scripts.get_revision("20261209_0136").down_revision == "20261207_0135"
    assert scripts.get_revision("20261207_0135").down_revision == "20261204_0134"
    assert scripts.get_revision("20261204_0134").down_revision == "20261201_0133"
    with pytest.raises(ReleaseMigrationError, match="image_revision_mismatch"):
        migration._verified_config()


def test_migration_target_only_checks_by_default_and_preserves_api_default() -> None:
    dockerfile = (Path(__file__).resolve().parents[1] / "Dockerfile").read_text(encoding="utf-8")
    migrate_section = dockerfile.split("FROM backend-runtime-base AS migrate\n", 1)[1].split(
        "FROM backend-runtime-base AS api-runtime", 1,
    )[0]
    assert 'CMD ["python", "-m", "app.global_postgresql_backup_release_migration", "check"]' in migrate_section
    assert 'LABEL com.markina-gallery.build-target="migrate"' in migrate_section
    assert "COPY --from=backup-tools-build" not in migrate_section
    api_section = dockerfile.rsplit("FROM backend-runtime-base AS api-runtime", 1)[1]
    assert 'CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]' in api_section
