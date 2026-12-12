#!/usr/bin/env bash
# Public source builds only. Exact production images must stay in a private lab.
set -Eeuo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted && "$(uname -m)" == aarch64 ]]
readarray -t revisions < <(python - <<'PY'
from scripts.credit_editor_0137_contract import BASE, PRODUCT, verify_source
verify_source(PRODUCT)
print(BASE)
print(PRODUCT)
PY
)
[[ "${#revisions[@]}" == 2 ]]
scratch="$(mktemp -d "${RUNNER_TEMP:?}/credit-editor-0137.XXXXXX")"
network="credit-editor-0137-${GITHUB_RUN_ID:?}-${GITHUB_RUN_ATTEMPT:?}"
db="$network-db"
api="$network-api"
web="$network-web"
cleanup() {
  docker rm -f "$web" "$api" "$db" >/dev/null 2>&1 || true
  docker network rm "$network" >/dev/null 2>&1 || true
  rm -rf -- "$scratch"
}
trap cleanup EXIT
mkdir "$scratch/previous" "$scratch/candidate"
git archive "${revisions[0]}" backend frontend | tar -x -C "$scratch/previous"
git archive "${revisions[1]}" backend frontend | tar -x -C "$scratch/candidate"
docker build --target api-runtime -t "$network-previous-api" "$scratch/previous/backend"
docker build --target api-runtime -t "$network-candidate-api" "$scratch/candidate/backend"
docker build -t "$network-previous-web" "$scratch/previous/frontend"
docker build -t "$network-candidate-web" "$scratch/candidate/frontend"
docker pull postgres:17-alpine
docker network create --internal "$network" >/dev/null
docker run -d --name "$db" --network "$network" --network-alias db \
  -e POSTGRES_HOST_AUTH_METHOD=trust -e POSTGRES_DB=pyp_photographer_test postgres:17-alpine -p 15470 >/dev/null
for _ in {1..45}; do
  if docker exec "$db" pg_isready -h 127.0.0.1 -p 15470 -U postgres >/dev/null; then break; fi
  sleep 1
done
psql_fixture() {
  docker exec -i "$db" psql -XqAt -p 15470 -U postgres -d pyp_photographer_test -v ON_ERROR_STOP=1 "$@"
}
psql_fixture <<'SQL'
CREATE TABLE alembic_version (version_num varchar(32) PRIMARY KEY);
INSERT INTO alembic_version VALUES ('20261211_0137');
CREATE TABLE photographer_credit_package (benefits json);
INSERT INTO photographer_credit_package VALUES (NULL), ('null'), ('[]'), ('[{"label":"Galeria","icon":"gallery"}]');
SQL
python - <<'PY' > "$scratch/compatibility.sql"
from scripts.credit_editor_0137_runtime import LEGACY_ICONS
print(LEGACY_ICONS.decode(), end="")
PY
[[ "$(psql_fixture < "$scratch/compatibility.sql")" == compatible ]]
run_pytest() {
  local image="$1"; shift
  docker run --rm --network "container:$db" --entrypoint python \
    -e APP_ENV=development \
    -e PHOTOGRAPHER_TEST_DATABASE_URL=postgresql+psycopg://postgres@127.0.0.1:15470/pyp_photographer_test \
    "$image" -m pytest -q "$@"
}
run_pytest "$network-candidate-api" tests/test_photographer_credits.py tests/test_mercadopago_credit_purchases.py \
  -k 'credit_package_appearance or expanded_benefit_icons or owner_credit_package_mutation or prepara_por_sessao_e_congela_pacote'
start_api() {
  docker run -d --name "$api" --network "$network" --network-alias api \
    -e APP_ENV=development -e DATABASE_URL=postgresql+psycopg://postgres@db:15470/pyp_photographer_test \
    --entrypoint uvicorn "$1" app.main:app --host 0.0.0.0 --port 8000 --lifespan off >/dev/null
}
start_web() {
  docker run -d --name "$web" --network "$network" "$1" >/dev/null
}
smoke_pair() {
  docker exec "$web" node -e '
  (async () => {
    for (let attempt = 0; attempt < 35; attempt++) {
      try {
        const api = await fetch("http://api:8000/health", {signal: AbortSignal.timeout(3000)});
        const web = await fetch("http://127.0.0.1:3000/admin/credits", {signal: AbortSignal.timeout(3000)});
        if (api.ok && web.ok && (await web.text()).includes("/_next/")) return;
      } catch {}
      await new Promise(resolve => setTimeout(resolve, 1000));
    }
    process.exitCode = 1;
  })();'
}
check_input() {
  docker run --rm -i --network none -e APP_ENV=development -e DATABASE_URL=sqlite:// \
    --entrypoint python "$1" - "$2" <<'PY'
import sys
from uuid import uuid4
from pydantic import ValidationError
from app.main import PhotographerCreditPackageInput

body = {
    "request_id": uuid4(), "name": "Synthetic", "credit_quantity": 25,
    "current_password": "synthetic", "totp_code": "123456",
    "benefits": [{"label": "Galeria privada", "icon": "lock"}],
}
try:
    PhotographerCreditPackageInput.model_validate(body)
except ValidationError:
    response = "reject_new"
else:
    response = "accept_new"
assert response == sys.argv[1]
PY
}
start_api "$network-previous-api"
start_web "$network-previous-web"
smoke_pair
docker rm -f "$api" >/dev/null
start_api "$network-candidate-api"
smoke_pair
# Restoration before web exposure leaves the old editor usable.
docker rm -f "$api" >/dev/null
start_api "$network-previous-api"
smoke_pair
check_input "$network-previous-api" reject_new
docker rm -f "$api" "$web" >/dev/null
start_api "$network-candidate-api"
start_web "$network-candidate-web"
smoke_pair
check_input "$network-candidate-api" accept_new
psql_fixture -c "INSERT INTO photographer_credit_package VALUES ('[{\"label\":\"Galeria privada\",\"icon\":\"lock\"}]');"
[[ "$(psql_fixture < "$scratch/compatibility.sql")" == incompatible ]]
# Restore web only, leaving the candidate API available to edit the packages.
docker rm -f "$web" >/dev/null
start_web "$network-previous-web"
smoke_pair
check_input "$network-candidate-api" accept_new
[[ "$(psql_fixture -c "SELECT version_num FROM alembic_version")" == 20261211_0137 ]]
[[ "$(psql_fixture -c "SELECT benefits->0->>'icon' FROM photographer_credit_package WHERE benefits->0->>'icon' = 'lock'")" == lock ]]
{
  echo '### Editor de créditos no schema 0137'
  echo 'Imagens representativas ARM64 aprovadas com PostgreSQL sintético e smoke HTTP nas combinações anterior, intermediária, nova e de recuperação.'
  echo 'Esta execução não certifica os IDs das imagens de produção.'
} >> "${GITHUB_STEP_SUMMARY:?}"
