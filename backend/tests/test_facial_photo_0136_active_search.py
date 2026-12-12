"""An already claimed facial job survives the isolated additive schema transition."""

import sys
from pathlib import Path
from threading import Lock

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import tenant_facial_photo_0136_migration as migration
from scripts.test_tenant_facial_photo_0136_migration import historical_0136_backend

from tests import test_facial_region_concurrent_clients as region


def test_claimed_region_jobs_complete_after_expansion_with_same_consumers(tmp_path, monkeypatch):
    process = region.process_claimed_search_job
    transition = Lock()
    migrated = []
    historical_backend = historical_0136_backend(tmp_path / "backend-0136")

    def across_transition(db, claim, **kwargs):
        # The existing integration has already durably claimed each request.
        # Pause outside a database transaction, as a consumer can between pages.
        with transition:
            if not migrated:
                engine = db.get_bind()
                schema = engine.get_execution_options()["schema_translate_map"][None]
                with engine.begin() as connection:
                    connection.execute(text(f'SET LOCAL search_path TO "{schema}", public'))
                    # Materialize the previous tenant shape in this synthetic fixture.
                    connection.exec_driver_sql("ALTER TABLE tenant DROP COLUMN facial_library_enabled, "
                                               "DROP COLUMN facial_camera_enabled")
                    connection.exec_driver_sql("CREATE TABLE alembic_version(version_num varchar(32) PRIMARY KEY)")
                    connection.exec_driver_sql("INSERT INTO alembic_version VALUES ('20261207_0135')")
                with engine.begin() as connection:
                    connection.execute(text(f'SET LOCAL search_path TO "{schema}", public'))
                    migration.apply(migration.verified_config(historical_backend), connection)
                migrated.append(True)
        return process(db, claim, **kwargs)

    monkeypatch.setattr(region, "process_claimed_search_job", across_transition)
    region.test_concurrent_region_clients_keep_results_and_expiry_isolated(tmp_path, monkeypatch, 8)
    assert migrated == [True]
