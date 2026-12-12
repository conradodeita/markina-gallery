"""Real PostgreSQL locks/atomicity; legacy SQL and current ORM contracts."""

import os
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from uuid import uuid4

import sqlalchemy as sa

from scripts import tenant_facial_photo_0136_migration as migration
from scripts.tenant_facial_photo_0136_contract import FINAL, LOCK_MS, START, Refusal

BACKEND = Path(__file__).resolve().parents[1] / "backend"



def historical_0136_backend(destination):
    shutil.copytree(
        BACKEND / "migrations", destination / "migrations",
        ignore=shutil.ignore_patterns("20261211_0137_*", "__pycache__"),
    )
    shutil.copy2(BACKEND / "alembic.ini", destination / "alembic.ini")
    return destination


class MigrationGraphTests(unittest.TestCase):
    def test_current_graph_is_refused_by_historical_executor(self):
        with self.assertRaisesRegex(Refusal, "migration_graph_changed"):
            migration.verified_config(BACKEND)


@unittest.skipUnless(os.getenv("PHOTOGRAPHER_TEST_DATABASE_URL"), "synthetic PostgreSQL required")
class MigrationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.historical_backend = historical_0136_backend(Path(temporary.name) / "backend")
        url = sa.engine.make_url(os.environ["PHOTOGRAPHER_TEST_DATABASE_URL"])
        self.assertEqual((url.host, url.port, url.database), ("127.0.0.1", 15470, "pyp_photographer_test"))
        self.engine = sa.create_engine(url)
        self.schema = "facial_0136_" + uuid4().hex
        with self.engine.begin() as db:
            db.exec_driver_sql(f'CREATE SCHEMA "{self.schema}"')
            self.select_schema(db)
            db.exec_driver_sql("CREATE TABLE alembic_version (version_num varchar(32) PRIMARY KEY)")
            db.execute(sa.text("INSERT INTO alembic_version VALUES (:revision)"), {"revision": START})
            db.exec_driver_sql("CREATE TABLE tenant (id uuid PRIMARY KEY, status text NOT NULL)")
            self.tenant = uuid4()
            db.execute(sa.text("INSERT INTO tenant VALUES (:id, 'active')"), {"id": self.tenant})
            db.exec_driver_sql("CREATE TABLE synthetic_durable_job (id integer PRIMARY KEY, state text NOT NULL)")
            db.exec_driver_sql("INSERT INTO synthetic_durable_job VALUES (1, 'processing')")

    def tearDown(self):
        with self.engine.begin() as db:
            db.exec_driver_sql(f'DROP SCHEMA "{self.schema}" CASCADE')
        self.engine.dispose()

    def select_schema(self, db):
        db.exec_driver_sql(f'SET LOCAL search_path TO "{self.schema}", public')

    def expand(self):
        with self.engine.begin() as db:
            self.select_schema(db)
            migration.apply(migration.verified_config(self.historical_backend), db)

    def test_expansion_preserves_legacy_consumer_and_defaults(self):
        admitted, proceed = threading.Event(), threading.Event()
        outcomes = []

        def legacy_consumer():
            try:
                with self.engine.begin() as db:
                    self.select_schema(db)
                    self.assertEqual(db.exec_driver_sql("SELECT state FROM synthetic_durable_job WHERE id=1").scalar(),
                                     "processing")
                admitted.set()
                self.assertTrue(proceed.wait(10))
                with self.engine.begin() as db:
                    self.select_schema(db)
                    # The old consumer keeps reading its original projection after DDL.
                    self.assertEqual(db.execute(sa.text("SELECT id,status FROM tenant WHERE id=:id"),
                                                {"id": self.tenant}).one(), (self.tenant, "active"))
                    db.exec_driver_sql("UPDATE synthetic_durable_job SET state='complete' WHERE id=1")
                outcomes.append("complete")
            except (AssertionError, sa.exc.SQLAlchemyError, RuntimeError) as error:
                outcomes.append(error)
                admitted.set()

        worker = threading.Thread(target=legacy_consumer)
        worker.start()
        try:
            self.assertTrue(admitted.wait(10))
            self.expand()
        finally:
            proceed.set()
            worker.join(10)
        self.assertFalse(worker.is_alive())
        self.assertEqual(outcomes, ["complete"])
        with self.engine.begin() as db:
            self.select_schema(db)
            self.assertEqual(migration.current(db), (FINAL,))
            self.assertEqual(db.exec_driver_sql("SELECT facial_library_enabled,facial_camera_enabled FROM tenant").one(),
                             (True, True))
            db.execute(sa.text("INSERT INTO tenant(id,status) VALUES (:id,'active')"), {"id": uuid4()})
            self.assertEqual(db.exec_driver_sql("SELECT count(*) FROM tenant WHERE facial_library_enabled "
                                               "AND facial_camera_enabled").scalar(), 2)
            self.assertEqual(db.exec_driver_sql("SELECT state FROM synthetic_durable_job").scalar(), "complete")
            with self.assertRaisesRegex(Refusal, "initial_schema_invalid"):
                migration.apply(migration.verified_config(self.historical_backend), db)

    def test_contended_tenant_aborts_without_killing_writer_or_partial_ddl(self):
        with self.engine.begin() as writer:
            self.select_schema(writer)
            writer.exec_driver_sql("UPDATE tenant SET status='active'")
            pid = writer.exec_driver_sql("SELECT pg_backend_pid()").scalar()
            started = time.monotonic()
            with self.assertRaises(sa.exc.OperationalError) as raised:
                self.expand()
            elapsed = time.monotonic() - started
            self.assertEqual(raised.exception.orig.sqlstate, "55P03")
            self.assertGreaterEqual(elapsed, LOCK_MS / 1000)
            self.assertLess(elapsed, 5)
            self.assertEqual(writer.exec_driver_sql("SELECT pg_backend_pid()").scalar(), pid)
            self.assertEqual(writer.exec_driver_sql("SELECT status FROM tenant").scalar(), "active")
        with self.engine.begin() as db:
            self.select_schema(db)
            self.assertEqual(migration.current(db), (START,))
            self.assertEqual(migration.columns(db), {})

    def test_postcondition_failure_rolls_back_revision_and_both_columns(self):
        from unittest.mock import patch

        with patch.object(migration, "assert_expanded", side_effect=Refusal("injected_postcondition_failure")), \
                self.assertRaisesRegex(Refusal, "postcondition"):
            self.expand()
        with self.engine.begin() as db:
            self.select_schema(db)
            self.assertEqual(migration.current(db), (START,))
            self.assertEqual(migration.columns(db), {})


if __name__ == "__main__":
    unittest.main()
