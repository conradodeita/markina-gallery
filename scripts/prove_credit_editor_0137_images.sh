#!/usr/bin/env bash
# Public source builds by default. Private proof requires a dedicated ARM64 guest.
set -Eeuo pipefail
[[ "$(uname -m)" == aarch64 ]]
private=false
if [[ $# == 3 && "$1" == --private ]]; then
  [[ "${GITHUB_ACTIONS:-}" != true && "$(hostname -s)" == pyp-credit-editor-lab ]]
  [[ "$(cat /etc/pyp-credit-editor-0137-lab)" == isolated-docker-synthetic-only ]]
  manifest="$(realpath -e -- "$2")"
  output="$(realpath -e -- "$3")"
  [[ -f "$manifest" && -d "$output" && ! -e "$output/receipt.json" && ! -e "$output/compatibility.json" ]]
  private=true
  unset DOCKER_CONTEXT DOCKER_HOST
  docker() { command docker --host unix:///var/run/docker.sock "$@"; }
  [[ "$(docker info --format '{{.Name}}|{{.OSType}}|{{.Architecture}}')" == 'pyp-credit-editor-lab|linux|aarch64' ]]
else
  [[ $# == 0 && "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]]
fi
readarray -t revisions < <(python - <<'PY'
from scripts.credit_editor_0137_contract import BASE, PRODUCT, verify_source
verify_source(PRODUCT)
print(BASE)
print(PRODUCT)
PY
)
[[ "${#revisions[@]}" == 2 ]]
if "$private"; then
  scratch="$(mktemp -d /tmp/credit-editor-0137.XXXXXX)"
  network="credit-editor-0137-private-${scratch##*.}"
else
  scratch="$(mktemp -d "${RUNNER_TEMP:?}/credit-editor-0137.XXXXXX")"
  network="credit-editor-0137-${GITHUB_RUN_ID:?}-${GITHUB_RUN_ATTEMPT:?}"
fi
db="$network-db"
api="$network-api"
web="$network-web"
cleanup() {
  docker rm -f -v "$web" "$api" "$db" >/dev/null 2>&1 || true
  docker network rm "$network" >/dev/null 2>&1 || true
  rm -rf -- "$scratch"
}
trap cleanup EXIT
mkdir "$scratch/previous" "$scratch/candidate"
if "$private"; then
  cp -- "$manifest" "$scratch/manifest.json"
  readarray -t images < <(python - "$scratch/manifest.json" <<'PY'
import json, sys
from pathlib import Path
from scripts.credit_editor_0137_contract import validate_manifest

manifest = validate_manifest(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
for role in ("api", "web"):
    for field in ("base", "image"):
        print(manifest["images"][role][field])
PY
  )
  [[ "${#images[@]}" == 4 ]]
  previous_api="${images[0]}" candidate_api="${images[1]}"
  previous_web="${images[2]}" candidate_web="${images[3]}"
  for image in "${images[@]}"; do
    [[ "$(docker image inspect --format '{{.Id}}|{{.Os}}|{{.Architecture}}' "$image")" == "$image|linux|arm64" ]]
  done
  git archive "${revisions[1]}" backend/tests | tar -x -C "$scratch/candidate"
else
  previous_api="$network-previous-api" candidate_api="$network-candidate-api"
  previous_web="$network-previous-web" candidate_web="$network-candidate-web"
  git archive "${revisions[0]}" backend frontend | tar -x -C "$scratch/previous"
  git archive "${revisions[1]}" backend frontend | tar -x -C "$scratch/candidate"
  docker build --target api-runtime -t "$previous_api" "$scratch/previous/backend"
  docker build --target api-runtime -t "$candidate_api" "$scratch/candidate/backend"
  docker build -t "$previous_web" "$scratch/previous/frontend"
  docker build -t "$candidate_web" "$scratch/candidate/frontend"
  docker pull postgres:17-alpine
fi
docker network create --internal "$network" >/dev/null
docker run -d --pull never --name "$db" --network "$network" --network-alias db \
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
  docker run --rm --pull never --network "container:$db" --entrypoint python \
    --mount "type=bind,source=$scratch/candidate/backend/tests,target=/app/tests,readonly" \
    -e APP_ENV=development -e PYTHONDONTWRITEBYTECODE=1 \
    -e PHOTOGRAPHER_TEST_DATABASE_URL=postgresql+psycopg://postgres@127.0.0.1:15470/pyp_photographer_test \
    "$image" -m pytest -q -p no:cacheprovider "$@"
}
run_pytest "$candidate_api" tests/test_photographer_credits.py tests/test_mercadopago_credit_purchases.py \
  -k 'credit_package_appearance or expanded_benefit_icons or owner_credit_package_mutation or prepara_por_sessao_e_congela_pacote'
start_api() {
  docker run -d --pull never --name "$api" --network "$network" --network-alias api \
    -e APP_ENV=development -e DATABASE_URL=postgresql+psycopg://postgres@db:15470/pyp_photographer_test \
    --entrypoint uvicorn "$1" app.main:app --host 0.0.0.0 --port 8000 --lifespan off >/dev/null
}
start_web() {
  docker run -d --pull never --name "$web" --network "$network" "$1" >/dev/null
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
  docker run --rm -i --pull never --network none -e APP_ENV=development -e DATABASE_URL=sqlite:// \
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
start_api "$previous_api"
start_web "$previous_web"
smoke_pair
docker rm -f "$api" >/dev/null
start_api "$candidate_api"
smoke_pair
# Restoration before web exposure leaves the old editor usable.
docker rm -f "$api" >/dev/null
start_api "$previous_api"
smoke_pair
check_input "$previous_api" reject_new
docker rm -f "$api" "$web" >/dev/null
start_api "$candidate_api"
start_web "$candidate_web"
smoke_pair
check_input "$candidate_api" accept_new
psql_fixture -c "INSERT INTO photographer_credit_package VALUES ('[{\"label\":\"Galeria privada\",\"icon\":\"lock\"}]');"
[[ "$(psql_fixture < "$scratch/compatibility.sql")" == incompatible ]]
# Restore web only, leaving the candidate API available to edit the packages.
docker rm -f "$web" >/dev/null
start_web "$previous_web"
smoke_pair
check_input "$candidate_api" accept_new
[[ "$(psql_fixture -c "SELECT version_num FROM alembic_version")" == 20261211_0137 ]]
[[ "$(psql_fixture -c "SELECT benefits->0->>'icon' FROM photographer_credit_package WHERE benefits->0->>'icon' = 'lock'")" == lock ]]
if "$private"; then
  python -m unittest scripts.test_credit_editor_0137_release -q
  umask 077
  python - "$scratch/manifest.json" "$output" <<'PY'
import hashlib
import json
import sys
from pathlib import Path

from scripts.credit_editor_0137_contract import FINAL, PRODUCT, PROOF_CHECKS, digest, validate_evidence, validate_manifest

manifest = validate_manifest(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
destination = Path(sys.argv[2])
receipt = {
    "product": PRODUCT, "manifest": digest(manifest), "schema": FINAL, "architecture": "arm64",
    "checks": dict.fromkeys(PROOF_CHECKS, True),
}
proof = {**receipt, "images": manifest["images"]}
body = (json.dumps(proof, sort_keys=True, indent=2) + "\n").encode()
evidence = {**receipt, "receipt_sha256": hashlib.sha256(body).hexdigest()}
validate_evidence(evidence, manifest)
with (destination / "receipt.json").open("xb") as stream:
    stream.write(body)
with (destination / "compatibility.json").open("x", encoding="utf-8") as stream:
    json.dump(evidence, stream, sort_keys=True, indent=2)
    stream.write("\n")
PY
else
{
  echo '### Editor de créditos no schema 0137'
  echo 'Imagens representativas ARM64 aprovadas com PostgreSQL sintético e smoke HTTP nas combinações anterior, intermediária, nova e de recuperação.'
  echo 'Esta execução não certifica os IDs das imagens de produção.'
} >> "${GITHUB_STEP_SUMMARY:?}"
fi
