#!/usr/bin/env bash
# Idempotently configure a running (dev-mode) Vault Enterprise for the
# Native AI Agent Support (OBO/RAR) demo, mirroring the Vault Native AI Agent
# Support reference implementation:
#   - file audit device
#   - activate the oauth-resource-server feature + create an OAuth RS profile
#   - policies: human-baseline / human-limited / agent-ceiling
#   - KV v2 secrets under secret/credit/*
#   - database secrets engine + credit-reader role against a REAL PostgreSQL
#     (the vad-postgres container on 127.0.0.1:5432) — dynamic creds are genuine
#   - Identity entities with external_id binding + OAuth entity-aliases
#   - Agent Registry registration for the agent (ceiling = agent-ceiling)
#
# Assumes Vault is reachable with admin rights (dev mode: VAULT_TOKEN=root).
set -euo pipefail

export VAULT_ADDR="${VAULT_ADDR:-http://127.0.0.1:8200}"
export VAULT_TOKEN="${VAULT_TOKEN:-root}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

AUDIT_LOG_PATH="${VAULT_DEMO_AUDIT_LOG:-/tmp/vault-demo-audit.log}"
ISSUER="${AS_ISSUER:-https://auth-server.demo.local}"
JWKS_URI="${AS_JWKS_URI:-http://127.0.0.1:8000/idp/jwks}"
AUDIENCE="vault"
PROFILE="as-delegation"
PY=python3

echo "[bootstrap] VAULT_ADDR=$VAULT_ADDR"
if ! vault status >/dev/null 2>&1; then
  echo "[bootstrap] ERROR: Vault not reachable / not unsealed at $VAULT_ADDR" >&2
  exit 1
fi

# 0) demo signing keys --------------------------------------------------------
bash "$SCRIPT_DIR/gen-keys.sh"

# 1) audit device -------------------------------------------------------------
if vault audit list -format=json 2>/dev/null | grep -q '"demo-file/"'; then
  echo "[bootstrap] audit device 'demo-file/' already enabled"
else
  vault audit enable -path=demo-file file file_path="$AUDIT_LOG_PATH" >/dev/null
  echo "[bootstrap] enabled audit device 'demo-file' -> $AUDIT_LOG_PATH"
fi

# 2) activate oauth-resource-server ------------------------------------------
vault write -f sys/activation-flags/oauth-resource-server/activate >/dev/null 2>&1 \
  || echo "[bootstrap] (oauth-resource-server already active)"
echo "[bootstrap] oauth-resource-server activated"

# 3) policies -----------------------------------------------------------------
# human-baseline: RM Alice can read DB creds + all credit KV
vault policy write human-baseline - >/dev/null <<'EOF'
path "database/creds/credit-reader"    { capabilities = ["read"] }
path "secret/data/credit/*"            { capabilities = ["read"] }
path "secret/metadata/credit/*"        { capabilities = ["read", "list"] }
EOF

# human-limited: RM Carol can only read the scoring-api KV (no DB creds)
vault policy write human-limited - >/dev/null <<'EOF'
path "secret/data/credit/scoring-api"  { capabilities = ["read"] }
EOF

# agent-ceiling: OBO ceiling for the agent — DB creds + scoring-api only
# (excludes secret/data/credit/internal on purpose)
vault policy write agent-ceiling - >/dev/null <<'EOF'
path "database/creds/credit-reader"    { capabilities = ["read"] }
path "secret/data/credit/scoring-api"  { capabilities = ["read"] }
EOF
echo "[bootstrap] wrote policies: human-baseline, human-limited, agent-ceiling"

# 4) KV v2 secrets ------------------------------------------------------------
vault kv put secret/credit/scoring-api \
  api_key="demo-scoring-key-DO-NOT-USE-IN-PROD" \
  endpoint="https://scoring.internal.bank.example/v1" >/dev/null
vault kv put secret/credit/internal \
  note="internal risk memo (agent must NOT reach this)" \
  owner="risk-team" >/dev/null
echo "[bootstrap] seeded KV secrets (credit/scoring-api, credit/internal)"

# 5) database secrets engine (REAL PostgreSQL — vad-postgres @127.0.0.1:5432) --
PG_HOST="${PG_HOST:-127.0.0.1}"
PG_PORT="${PG_PORT:-5432}"
if vault secrets list -format=json 2>/dev/null | grep -q '"database/"'; then
  echo "[bootstrap] database/ already enabled"
else
  vault secrets enable database >/dev/null
fi
vault write database/config/bankdb \
  plugin_name=postgresql-database-plugin \
  allowed_roles="credit-reader" \
  connection_url="postgresql://{{username}}:{{password}}@${PG_HOST}:${PG_PORT}/bankdb?sslmode=disable" \
  username="postgres" password="rootpass" \
  username_template='{{ printf "v_%s_%s" (.RoleName | replace "-" "_") (random 8) | truncate 63 | lowercase }}' >/dev/null
vault write database/roles/credit-reader \
  db_name=bankdb \
  creation_statements="CREATE ROLE \"{{name}}\" WITH LOGIN PASSWORD '{{password}}' VALID UNTIL '{{expiration}}'; GRANT CONNECT ON DATABASE bankdb TO \"{{name}}\"; GRANT USAGE ON SCHEMA public TO \"{{name}}\"; GRANT SELECT ON credit_applications TO \"{{name}}\";" \
  revocation_statements="REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM \"{{name}}\"; REVOKE ALL PRIVILEGES ON SCHEMA public FROM \"{{name}}\"; REVOKE CONNECT ON DATABASE bankdb FROM \"{{name}}\"; DROP ROLE IF EXISTS \"{{name}}\";" \
  default_ttl="3m" max_ttl="10m" >/dev/null
echo "[bootstrap] database engine + credit-reader role (REAL PostgreSQL @${PG_HOST}:${PG_PORT})"

# 6) OAuth Resource Server profile -------------------------------------------
vault write "sys/config/oauth-resource-server/$PROFILE" \
  issuer_id="$ISSUER" \
  use_jwks=true \
  jwks_uri="$JWKS_URI" \
  audiences="$AUDIENCE" \
  user_claim="sub" \
  supported_algorithms="RS256" \
  jwt_type="access_token" >/dev/null 2>&1 || \
vault write "sys/config/oauth-resource-server/$PROFILE" \
  issuer_id="$ISSUER" use_jwks=true jwks_uri="$JWKS_URI" \
  audiences="$AUDIENCE" user_claim="sub" \
  supported_algorithms="RS256" jwt_type="access_token" >/dev/null
CONFIG_ID="$(vault read -field=config_id "sys/config/oauth-resource-server/$PROFILE")"
ACCESSOR="oauth-resource-server_root_${CONFIG_ID}"
echo "[bootstrap] OAuth RS profile '$PROFILE' (config_id=$CONFIG_ID)"

# 7) Identity entities (external_id binding) ---------------------------------
ensure_entity() { # $1=name $2=policies(csv) $3=external_id  -> echoes entity_id
  vault write identity/entity name="$1" policies="$2" external_id="$3" >/dev/null
  vault read -field=id "identity/entity/name/$1"
}
ALICE_ID="$(ensure_entity rm-alice human-baseline rm-alice)"
CAROL_ID="$(ensure_entity rm-carol human-limited rm-carol)"
AGENT_EID="$(ensure_entity credit-agent "" credit-agent)"
echo "[bootstrap] entities: rm-alice=$ALICE_ID rm-carol=$CAROL_ID credit-agent=$AGENT_EID"

# 8) OAuth entity-aliases (external_id = JWT sub, bound to profile issuer) ----
ensure_alias() { # $1=binding-name $2=canonical_id $3=external_id
  local ids aid nm
  ids="$(vault list -format=json identity/entity-alias/id 2>/dev/null \
    | $PY -c 'import sys,json;[print(i) for i in json.load(sys.stdin)]' 2>/dev/null || true)"
  for aid in $ids; do
    nm="$(vault read -field=name identity/entity-alias/id/$aid 2>/dev/null || true)"
    [ "$nm" = "$1" ] && vault delete identity/entity-alias/id/$aid >/dev/null 2>&1 || true
  done
  vault write identity/entity-alias name="$1" canonical_id="$2" \
    mount_accessor="$ACCESSOR" issuer="$ISSUER" external_id="$3" >/dev/null
}
ensure_alias jwt-binding-rm-alice     "$ALICE_ID" rm-alice
ensure_alias jwt-binding-rm-carol     "$CAROL_ID" rm-carol
ensure_alias jwt-binding-credit-agent "$AGENT_EID" credit-agent
echo "[bootstrap] entity-aliases bound (external_id, issuer=$ISSUER)"

# 9) Agent Registry -----------------------------------------------------------
vault write agent-registry/register \
  display_name="credit-agent" \
  entity_id="$AGENT_EID" \
  description="Credit scoring assistant (demo)" \
  ceiling_policies="agent-ceiling" >/dev/null
echo "[bootstrap] registered credit-agent in Agent Registry (ceiling=agent-ceiling)"

echo "[bootstrap] DONE"
