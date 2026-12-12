#!/usr/bin/env bash
# Tests rebuilt images on a disposable Actions runner, never on a deployment host.
set -Eeuo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted && "$(uname -m)" == aarch64 ]]
baseline=a5afe4a7c166844be395d167cbe0c8aa18c974d7
product=1d7fa4710de1e44070e809e8e5df1065f01545c8
scratch="$(mktemp -d "${RUNNER_TEMP:?}/catalog-0137.XXXXXX")"
network="catalog-0137-${GITHUB_RUN_ID:?}-${GITHUB_RUN_ATTEMPT:?}"
db="$network-db"
api="$network-api"
web="$network-web"
cleanup() {
  docker rm -f "$web" "$api" "$db" >/dev/null 2>&1 || true
  docker network rm "$network" >/dev/null 2>&1 || true
  rm -rf -- "$scratch"
}
trap cleanup EXIT
mkdir "$scratch/old" "$scratch/new"
git archive "$baseline" backend | tar -x -C "$scratch/old"
git archive "$product" backend frontend | tar -x -C "$scratch/new"
docker build --target api-runtime -t catalog-0137-old-api "$scratch/old/backend"
docker build --target api-runtime -t catalog-0137-new-api "$scratch/new/backend"
docker build -f "$scratch/old/backend/Dockerfile.face" -t catalog-0137-old-face "$scratch/old/backend"
docker build -t catalog-0137-new-web "$scratch/new/frontend"
docker pull postgres:17-alpine
docker network create --internal "$network" >/dev/null
docker run -d --name "$db" --network "$network" --network-alias db \
  -e POSTGRES_HOST_AUTH_METHOD=trust postgres:17-alpine >/dev/null
for _ in {1..45}; do
  if docker exec "$db" pg_isready -h 127.0.0.1 -U postgres >/dev/null; then break; fi
  sleep 1
done
docker exec -i "$db" psql -U postgres -v ON_ERROR_STOP=1 <<'SQL'
CREATE TABLE alembic_version (version_num varchar(32) PRIMARY KEY);
INSERT INTO alembic_version VALUES ('20261209_0136');
CREATE TABLE photographer_credit_package (
    id uuid PRIMARY KEY, name varchar(120) NOT NULL, description varchar(500),
    credit_quantity integer NOT NULL, price_cents integer, currency_code varchar(3),
    active boolean NOT NULL, created_by_admin_id uuid, updated_by_admin_id uuid,
    created_at timestamptz DEFAULT now(), updated_at timestamptz DEFAULT now()
);
INSERT INTO photographer_credit_package (id, name, credit_quantity, price_cents, currency_code, active)
VALUES ('00000000-0000-0000-0000-000000000137', 'Legado', 42, 2990, 'BRL', true);
SQL
database=postgresql+psycopg://postgres@db/postgres
probe() {
  docker run --rm -i --network "$network" --entrypoint python \
    -e APP_ENV=development -e DATABASE_URL="$database" "$@"
}
apply_migration() {
  probe -v "$PWD/scripts/credit_catalog_0137_migration.py:/app/release_migration.py:ro" catalog-0137-new-api - <<'PY'
import os
from release_migration import run

assert run(os.environ["DATABASE_URL"], "/app") == {"schema": "20261211_0137"}
PY
}
apply_migration
probe catalog-0137-new-api - <<'PY'
from sqlalchemy import select
from app.auth import PhotographerCreditPackage, Session, engine

with Session(engine) as db:
    package = db.scalar(select(PhotographerCreditPackage))
    assert package.name == "Legado" and package.benefits is None
    package.benefits = [{"label": "Galeria", "icon": "gallery"}]
    db.commit()
PY
probe catalog-0137-old-api - <<'PY'
from sqlalchemy import select
from app import main, worker
from app.auth import PhotographerCreditPackage, Session, engine

assert main.app and worker
with Session(engine) as db:
    package = db.scalar(select(PhotographerCreditPackage))
    assert package.name == "Legado" and package.price_cents == 2990
    package.price_cents = 3990
    db.commit()
PY
probe catalog-0137-old-face - <<'PY'
from sqlalchemy import text
from app.auth import engine
from app.facial import index_worker_entrypoint

assert index_worker_entrypoint
with engine.connect() as connection:
    assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "20261211_0137"
PY
probe catalog-0137-new-api - <<'PY'
from sqlalchemy import select
from app.auth import PhotographerCreditPackage, Session, engine
from app.photographer_credits import package_payload

with Session(engine) as db:
    package = package_payload(db.scalar(select(PhotographerCreditPackage)))
    assert package["price_cents"] == 3990
    assert package["benefits"] == [{"label": "Galeria", "icon": "gallery"}]
PY
docker run -d --name "$api" --network "$network" --network-alias api \
  -e APP_ENV=development -e DATABASE_URL="$database" --entrypoint uvicorn catalog-0137-new-api \
  app.main:app --host 0.0.0.0 --port 8000 --lifespan off >/dev/null
docker run -d --name "$web" --network "$network" catalog-0137-new-web >/dev/null
docker exec "$web" node -e '
(async () => {
  for (let attempt = 0; attempt < 35; attempt++) {
    try {
      const health = await fetch("http://api:8000/health", {signal: AbortSignal.timeout(3000)});
      const page = await fetch("http://127.0.0.1:3000/admin/credits", {signal: AbortSignal.timeout(3000)});
      if (health.ok && page.ok && (await page.text()).includes("/_next/")) return;
    } catch {}
    await new Promise(resolve => setTimeout(resolve, 1000));
  }
  process.exitCode = 1;
})();'
{
  echo '### Catálogo 0137 em ARM64'
  echo "Origem reconstruída: $baseline. Produto reconstruído: $product."
  echo 'Expansão PostgreSQL, ORM antigo e novo, importação dos workers e smoke HTTP de API e web aprovados.'
  echo 'As imagens foram reconstruídas no runner. Os IDs das imagens em produção e os candidatos de publicação exigem verificação própria.'
} >> "${GITHUB_STEP_SUMMARY:?}"
