"""Reprodução sintética isolada dos locks vistos nos logs de produção."""
import os
import queue
import subprocess
import threading
import time
from uuid import uuid4

import pytest

IMAGE = "sha256:ff87138949ad9a46f32ff23bd6852b52ce024a13dffe9b4087be98292cdd3b4f"
pytestmark = pytest.mark.skipif(
    os.environ.get("PYP_RUN_UPLOAD_LOCK_REGRESSION") != "1",
    reason="Ensaio Docker PostgreSQL isolado exige execução explícita.",
)


class SqlSession:
    def __init__(self, container):
        self.process = subprocess.Popen(
            ["docker", "exec", "-i", container, "psql", "-X", "-qAt", "-U", "postgres"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8",
        )
        self.lines = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        self.run("SET deadlock_timeout='100ms'; SET statement_timeout='4s'")

    def _read(self):
        for line in self.process.stdout:
            self.lines.put(line.rstrip())

    def send(self, sql):
        marker = "done_" + uuid4().hex
        self.process.stdin.write(sql + ";\nSELECT '" + marker + "';\n")
        self.process.stdin.flush()
        return marker

    def wait(self, marker, timeout=8):
        deadline, output = time.monotonic() + timeout, []
        while time.monotonic() < deadline:
            line = self.lines.get(timeout=max(0.01, deadline - time.monotonic()))
            if line == marker:
                return "\n".join(output)
            output.append(line)
        raise TimeoutError("SQL não retornou o marcador esperado")

    def run(self, sql):
        return self.wait(self.send(sql))

    def close(self):
        self.process.stdin.close()
        self.process.wait(timeout=5)


@pytest.fixture(scope="module")
def postgres():
    name = "pyp-hotfix-lock-regression-" + uuid4().hex[:10]
    subprocess.run([
        "docker", "run", "--rm", "-d", "--name", name, "--network", "none",
        "--tmpfs", "/var/lib/postgresql/data:rw", "-e", "POSTGRES_HOST_AUTH_METHOD=trust", IMAGE,
    ], check=True, capture_output=True)
    try:
        for _ in range(40):
            ready = subprocess.run(["docker", "exec", name, "pg_isready", "-U", "postgres"], capture_output=True, check=False)
            if ready.returncode == 0:
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("PostgreSQL sintético não iniciou")
        yield name
    finally:
        info = subprocess.check_output(["docker", "inspect", "--format", "{{.Config.Image}}", name], text=True).strip()
        assert info == IMAGE
        subprocess.run(["docker", "stop", "--time", "1", name], check=True, capture_output=True)


@pytest.fixture
def sessions(postgres):
    api, worker = SqlSession(postgres), SqlSession(postgres)
    setup = api.run("""
        DROP TABLE IF EXISTS media_child, media_job, folder, parent, tenant CASCADE;
        CREATE TABLE tenant(id integer PRIMARY KEY, status text, lifecycle text);
        CREATE TABLE parent(id integer PRIMARY KEY, tenant_id integer REFERENCES tenant(id));
        CREATE TABLE folder(id integer PRIMARY KEY, tenant_id integer REFERENCES tenant(id));
        CREATE TABLE media_child(id integer PRIMARY KEY, tenant_id integer REFERENCES tenant(id));
        CREATE TABLE media_job(id integer PRIMARY KEY, tenant_id integer REFERENCES tenant(id), status text);
        INSERT INTO tenant VALUES(1, 'active', 'open');
        INSERT INTO parent VALUES(1,1); INSERT INTO folder VALUES(1,1)
        ;INSERT INTO media_job VALUES(1,1,'processing')
    """)
    assert "ERROR" not in setup
    try:
        yield api, worker
    finally:
        api.run("ROLLBACK")
        worker.run("ROLLBACK")
        api.close()
        worker.close()


@pytest.mark.parametrize("resource", ["parent", "folder"])
def test_old_tenant_update_gate_deadlocks_with_worker_foreign_key(sessions, resource):
    api, worker = sessions
    worker.run(f"BEGIN; SELECT id FROM {resource} WHERE id=1 FOR UPDATE")
    api.run("BEGIN; SELECT id FROM tenant WHERE id=1 FOR UPDATE")
    api_wait = api.send(f"SELECT id FROM {resource} WHERE id=1 FOR UPDATE; COMMIT")
    worker_wait = worker.send("INSERT INTO media_child VALUES(1,1); COMMIT")
    outputs = worker.wait(worker_wait) + api.wait(api_wait)
    assert "deadlock detected" in outputs


@pytest.mark.parametrize("resource", ["parent", "folder"])
def test_no_key_update_gate_allows_worker_foreign_key(sessions, resource):
    api, worker = sessions
    worker.run(f"BEGIN; SELECT id FROM {resource} WHERE id=1 FOR UPDATE")
    api.run("BEGIN; SELECT id FROM tenant WHERE id=1 FOR NO KEY UPDATE")
    api_wait = api.send(f"SELECT id FROM {resource} WHERE id=1 FOR UPDATE; COMMIT")
    worker_wait = worker.send("INSERT INTO media_child VALUES(1,1); COMMIT")
    outputs = worker.wait(worker_wait) + api.wait(api_wait)
    assert "ERROR" not in outputs


def test_no_key_update_alone_still_deadlocks_with_late_payment_lock(sessions):
    api, worker = sessions
    worker.run("BEGIN; SELECT id FROM parent WHERE id=1 FOR UPDATE")
    api.run("BEGIN; SELECT id FROM tenant WHERE id=1 FOR NO KEY UPDATE")
    api_wait = api.send("SELECT id FROM parent WHERE id=1 FOR UPDATE; COMMIT")
    worker_wait = worker.send("INSERT INTO media_child VALUES(1,1); SELECT id FROM tenant WHERE id=1 FOR UPDATE; COMMIT")
    outputs = worker.wait(worker_wait) + api.wait(api_wait)
    assert "deadlock detected" in outputs


@pytest.mark.parametrize("api_lock", ["UPDATE", "NO KEY UPDATE"])
def test_tenant_first_worker_serializes_without_deadlock(sessions, api_lock):
    api, worker = sessions
    worker.run("BEGIN; SELECT id FROM tenant WHERE id=1 FOR UPDATE; SELECT id FROM parent WHERE id=1 FOR UPDATE")
    api_wait = api.send(f"BEGIN; SELECT id FROM tenant WHERE id=1 FOR {api_lock}; SELECT id FROM parent WHERE id=1 FOR UPDATE; COMMIT")
    worker_wait = worker.send("INSERT INTO media_child VALUES(1,1); SELECT id FROM tenant WHERE id=1 FOR UPDATE; COMMIT")
    outputs = worker.wait(worker_wait) + api.wait(api_wait)
    assert "ERROR" not in outputs


def test_no_key_update_gate_still_serializes_closure(sessions):
    api, closure = sessions
    api.run("BEGIN; SELECT id FROM tenant WHERE id=1 FOR NO KEY UPDATE")
    pending = closure.send("BEGIN; SELECT id FROM tenant WHERE id=1 FOR UPDATE; UPDATE tenant SET lifecycle='closing' WHERE id=1; COMMIT")
    time.sleep(0.15)
    assert closure.lines.empty(), "Encerramento não pode atravessar o lock da admissão"
    api.run("COMMIT")
    assert "ERROR" not in closure.wait(pending)
    assert api.run("SELECT lifecycle FROM tenant WHERE id=1").strip() == "closing"


def test_existing_source_replay_reads_same_claimed_media_job_without_lock_inversion(sessions):
    api, worker = sessions
    worker.run("BEGIN; SELECT id FROM media_job WHERE id=1 FOR UPDATE")
    api.run("BEGIN; SELECT id FROM tenant WHERE id=1 FOR NO KEY UPDATE")
    worker_wait = worker.send("SELECT id FROM tenant WHERE id=1 FOR UPDATE; SELECT id FROM parent WHERE id=1 FOR UPDATE; COMMIT")
    # O replay de fonte já durável lê o job, retorna queued e não o reenfileira.
    assert api.run("SELECT status FROM media_job WHERE id=1").strip() == "processing"
    api.run("COMMIT")
    assert "ERROR" not in worker.wait(worker_wait)


@pytest.mark.parametrize("lock_mode", ["UPDATE", "NO KEY UPDATE"])
def test_upload_folder_and_background_parent_reference_cycle(sessions, lock_mode):
    api, worker = sessions
    api.run("ALTER TABLE media_child ADD COLUMN parent_id integer REFERENCES parent(id)")
    worker.run(f"BEGIN; SELECT id FROM parent WHERE id=1 FOR {lock_mode}")
    api.run("BEGIN; SELECT id FROM folder WHERE id=1 FOR UPDATE")
    worker_wait = worker.send("SELECT id FROM folder WHERE id=1 FOR UPDATE; COMMIT")
    api_wait = api.send("INSERT INTO media_child VALUES(1,1,1); COMMIT")
    output = worker.wait(worker_wait) + api.wait(api_wait)
    if lock_mode == "UPDATE":
        assert "deadlock detected" in output
    else:
        assert "ERROR" not in output


@pytest.mark.parametrize("lock_mode", ["UPDATE", "NO KEY UPDATE"])
def test_media_tenant_and_indexer_parent_reference_cycle(sessions, lock_mode):
    media, indexer = sessions
    media.run("ALTER TABLE media_child ADD COLUMN parent_id integer REFERENCES parent(id)")
    indexer.run("BEGIN; SELECT id FROM parent WHERE id=1 FOR UPDATE")
    media.run(f"BEGIN; SELECT id FROM tenant WHERE id=1 FOR {lock_mode}")
    media_wait = media.send("SELECT id FROM parent WHERE id=1 FOR UPDATE; COMMIT")
    indexer_wait = indexer.send("INSERT INTO media_child VALUES(1,1,1); COMMIT")
    output = indexer.wait(indexer_wait) + media.wait(media_wait)
    if lock_mode == "UPDATE":
        assert "deadlock detected" in output
    else:
        assert "ERROR" not in output


def test_register_parent_before_folder_allows_background_completion(sessions):
    api, background = sessions
    api.run("ALTER TABLE media_child ADD COLUMN parent_id integer REFERENCES parent(id)")
    background.run("BEGIN; SELECT id FROM parent WHERE id=1 FOR UPDATE")
    api_wait = api.send("BEGIN; SELECT id FROM parent WHERE id=1 FOR NO KEY UPDATE; "
                        "SELECT id FROM folder WHERE id=1 FOR UPDATE; "
                        "INSERT INTO media_child VALUES(1,1,1); COMMIT")
    background_wait = background.send("SELECT id FROM folder WHERE id=1 FOR UPDATE; COMMIT")
    assert "ERROR" not in background.wait(background_wait) + api.wait(api_wait)
    assert api.run("SELECT count(*) FROM media_child").strip() == "1"
