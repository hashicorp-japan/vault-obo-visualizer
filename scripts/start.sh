#!/usr/bin/env bash
# One-command startup for the Vault Native AI Agent (OBO/RAR) demo.
#   - starts a PostgreSQL container (Docker) for the database secrets engine
#   - starts a dev-mode Vault Enterprise if none is running
#     (license from $VAULT_LICENSE / $VAULT_LICENSE_PATH, or a local ./vault.hclic)
#   - starts the FastAPI broker (:8000) — it serves the JWKS Vault verifies against
#   - bootstraps Vault (OAuth RS profile / policies / secrets / DB engine / audit)
#   - starts the React GUI (:5173)
# Ctrl+C stops the broker/GUI/Vault this script started (the Postgres container is left running).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
export VAULT_ADDR="${VAULT_ADDR:-http://127.0.0.1:8200}"
export VAULT_TOKEN="${VAULT_TOKEN:-root}"

PG_CONTAINER="${PG_CONTAINER:-vad-postgres}"
INIT_SQL="$ROOT/docker/postgres/init.sql"

# Interpreter for the venv (override on Amazon Linux 2023: PYTHON=python3.11).
PYTHON="${PYTHON:-python3}"

# --- networking -------------------------------------------------------------
# Local (macOS / dev, default): leave PUBLIC_HOST unset -> broker & GUI bind to
#   127.0.0.1; open http://127.0.0.1:5173 in a local browser.
# Public (Amazon Linux 2023): export PUBLIC_HOST=<public-ip> -> broker & GUI
#   bind 0.0.0.0 and the browser reaches the broker at http://<public-ip>:8000.
# Vault (:8200) and Postgres (:5432) always stay on loopback: only the browser
# talks to the broker, and only the broker talks to Vault.
PUBLIC_HOST="${PUBLIC_HOST:-}"
if [[ -n "${PUBLIC_HOST}" ]]; then
  BIND_HOST="0.0.0.0"
  GUI_URL="http://${PUBLIC_HOST}:5173"
  export VITE_BROKER_URL="${VITE_BROKER_URL:-http://${PUBLIC_HOST}:8000}"
else
  BIND_HOST="127.0.0.1"
  GUI_URL="http://127.0.0.1:5173"
  export VITE_BROKER_URL="${VITE_BROKER_URL:-http://127.0.0.1:8000}"
fi

PIDS=()
STARTED_VAULT=""

cleanup() {
  echo
  echo "[start] shutting down (Postgres container '${PG_CONTAINER}' left running)..."
  for pid in "${PIDS[@]:-}"; do [[ -n "${pid}" ]] && kill "${pid}" 2>/dev/null || true; done
  [[ -n "${STARTED_VAULT}" ]] && kill "${STARTED_VAULT}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# 1) PostgreSQL (Docker) ------------------------------------------------------
if ! docker info >/dev/null 2>&1; then
  # Distinguish "daemon down" from "daemon up but this shell can't reach the socket".
  # The permission-denied case is common on Amazon Linux 2023 right after
  # `usermod -aG docker $USER`: the new group only applies to a fresh login shell
  # (or after `newgrp docker`), so the current shell still can't use the socket.
  docker_err="$(docker info 2>&1 1>/dev/null || true)"
  if printf '%s' "${docker_err}" | grep -qi 'permission denied'; then
    echo "[start] ERROR: cannot reach the Docker daemon socket: permission denied." >&2
    echo "[start]        Docker IS running, but this shell is not in the 'docker' group yet." >&2
    echo "[start]        Fix: run 'newgrp docker' (or log out and back in), then re-run make demo." >&2
    echo "[start]        (Added via 'sudo usermod -aG docker \$USER'; it only takes effect in a new login shell.)" >&2
  else
    echo "[start] ERROR: Docker is not running. Start it first (e.g. 'sudo systemctl start docker', 'colima start', or Docker Desktop), then re-run." >&2
  fi
  exit 1
fi
if docker ps --format '{{.Names}}' | grep -qx "${PG_CONTAINER}"; then
  echo "[start] Postgres container '${PG_CONTAINER}' already running"
elif docker ps -a --format '{{.Names}}' | grep -qx "${PG_CONTAINER}"; then
  docker start "${PG_CONTAINER}" >/dev/null
  echo "[start] started existing Postgres container '${PG_CONTAINER}'"
else
  docker run -d --name "${PG_CONTAINER}" \
    -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=rootpass -e POSTGRES_DB=bankdb \
    -p 5432:5432 -v "${INIT_SQL}:/docker-entrypoint-initdb.d/init.sql:ro" \
    postgres:16-alpine >/dev/null
  echo "[start] launched Postgres container '${PG_CONTAINER}' (seeded from init.sql)"
fi
printf "[start] waiting for Postgres"
for _ in $(seq 1 30); do
  docker exec "${PG_CONTAINER}" pg_isready -U postgres -d bankdb >/dev/null 2>&1 && break
  printf "."; sleep 1
done
echo " ok"

# 2) Vault -------------------------------------------------------------------
if ! command -v vault >/dev/null 2>&1; then
  echo "[start] ERROR: 'vault' not found in PATH. Install Vault Enterprise (2.0.3-ent+) first (see README 前提)." >&2
  exit 1
fi
if vault status >/dev/null 2>&1; then
  echo "[start] Vault already running at ${VAULT_ADDR}"
else
  echo "[start] starting dev-mode Vault ($(vault version 2>/dev/null | head -n1))..."
  # Vault Enterprise license is expected from the environment (prerequisite):
  #   VAULT_LICENSE (license string) or VAULT_LICENSE_PATH (path to .hclic).
  # As a convenience, fall back to a repo-local ./vault.hclic if present
  # (that file is gitignored and never published).
  # Expand a leading '~' that may have been set as a literal (quoted) string,
  # e.g. export VAULT_LICENSE_PATH="~/vault.hclic" (Vault won't expand it).
  if [[ -n "${VAULT_LICENSE_PATH:-}" ]]; then
    export VAULT_LICENSE_PATH="${VAULT_LICENSE_PATH/#\~/$HOME}"
  fi
  if [[ -z "${VAULT_LICENSE:-}" && -z "${VAULT_LICENSE_PATH:-}" ]]; then
    if [[ -f "${ROOT}/vault.hclic" ]]; then
      export VAULT_LICENSE_PATH="${ROOT}/vault.hclic"
      echo "[start] using repo-local license: ${VAULT_LICENSE_PATH}"
    else
      echo "[start] ERROR: no VAULT_LICENSE / VAULT_LICENSE_PATH set and no ./vault.hclic." >&2
      echo "[start]        Vault Enterprise needs a license (see README 前提). e.g.:" >&2
      echo "[start]          export VAULT_LICENSE_PATH=\"\$HOME/vault.hclic\"" >&2
      exit 1
    fi
  elif [[ -z "${VAULT_LICENSE:-}" && ! -f "${VAULT_LICENSE_PATH}" ]]; then
    echo "[start] ERROR: VAULT_LICENSE_PATH='${VAULT_LICENSE_PATH}' does not exist." >&2
    echo "[start]        Use an absolute path and avoid a quoted '~' (e.g. \$HOME/vault.hclic)." >&2
    exit 1
  fi
  vault server -dev -dev-root-token-id=root \
    -dev-listen-address=127.0.0.1:8200 >"${ROOT}/.vault-dev.log" 2>&1 &
  STARTED_VAULT=$!
  for _ in $(seq 1 40); do vault status >/dev/null 2>&1 && break; sleep 0.5; done
  if ! vault status >/dev/null 2>&1; then
    echo "[start] ERROR: Vault did not become ready. Last lines of .vault-dev.log:" >&2
    echo "-----------------------------------------------------------------------" >&2
    tail -n 30 "${ROOT}/.vault-dev.log" >&2 || true
    echo "-----------------------------------------------------------------------" >&2
    if grep -qi 'license' "${ROOT}/.vault-dev.log" 2>/dev/null; then
      echo "[start] HINT: this looks like a license problem. On this host set the license:" >&2
      echo "[start]   export VAULT_LICENSE_PATH=/path/to/vault.hclic     # またはライセンス文字列を" >&2
      echo "[start]   export VAULT_LICENSE=\"\$(cat /path/to/vault.hclic)\"" >&2
      echo "[start] その後 make demo を再実行してください（vault.hclic は公開リポジトリに含まれません）。" >&2
    fi
    exit 1
  fi
fi

# 3) python venv + deps ------------------------------------------------------
if [[ ! -x "${ROOT}/server/.venv/bin/python" ]]; then
  echo "[start] creating Python venv (${PYTHON}) + installing deps..."
  "${PYTHON}" -m venv "${ROOT}/server/.venv"
  "${ROOT}/server/.venv/bin/python" -m pip install --quiet --upgrade pip
  "${ROOT}/server/.venv/bin/python" -m pip install --quiet -r "${ROOT}/server/requirements.txt"
fi

# 4) broker (start BEFORE bootstrap: Vault fetches the broker's JWKS) --------
echo "[start] starting broker on ${BIND_HOST}:8000"
(
  cd "${ROOT}/server"
  VAULT_ADDR="${VAULT_ADDR}" VAULT_TOKEN="${VAULT_TOKEN}" \
    .venv/bin/python -m uvicorn app.main:app --host "${BIND_HOST}" --port 8000 \
    >"${ROOT}/.broker.log" 2>&1
) &
PIDS+=("$!")
printf "[start] waiting for broker JWKS"
for _ in $(seq 1 40); do
  curl -sf http://127.0.0.1:8000/idp/jwks >/dev/null 2>&1 && break
  printf "."; sleep 0.5
done
echo " ok"

# 5) bootstrap Vault (OAuth RS profile jwks_uri now reachable) ---------------
bash "${SCRIPT_DIR}/vault-bootstrap.sh"

# 6) web deps ----------------------------------------------------------------
if [[ ! -d "${ROOT}/web/node_modules" ]]; then
  echo "[start] installing web deps (npm install)..."
  ( cd "${ROOT}/web" && npm install )
fi

# 7) GUI ---------------------------------------------------------------------
echo "[start] starting GUI on ${BIND_HOST}:5173"
( cd "${ROOT}/web" && WEB_HOST="${BIND_HOST}" npm run dev >"${ROOT}/.web.log" 2>&1 ) &
PIDS+=("$!")

sleep 2
cat <<EOF

======================================================
  Vault ネイティブ AI Agent 委任デモ is up.
  GUI      : ${GUI_URL}
  broker   : ${VITE_BROKER_URL}   (OpenAPI docs: /docs)
  Vault    : ${VAULT_ADDR}   (loopback only; dev root token: root)
  Postgres : 127.0.0.1:5432   (loopback only; container: ${PG_CONTAINER})
  logs     : .vault-dev.log / .broker.log / .web.log
  Press Ctrl+C to stop (Postgres container stays up).
======================================================
EOF

wait
