"""Central configuration for the OBO demo broker.

Modelled after the Vault Native AI Agent Support reference implementation:
OAuth Resource Server + Agent Registry + OBO/RAR, with the authorization model

    permitted = subject baseline  ∩  agent ceiling  ∩  RAR

Identities/policies here MUST stay in sync with scripts/vault-bootstrap.sh.
"""
from __future__ import annotations

import os
from pathlib import Path

# repo root = .../vault-demo (this file is server/app/config.py)
REPO_ROOT = Path(__file__).resolve().parents[2]
KEYS_DIR = REPO_ROOT / "keys"

# --- Vault connection ---
VAULT_ADDR = os.environ.get("VAULT_ADDR", "http://127.0.0.1:8200")
# Admin token used for policy-scoped token creation & identity/registry reads.
VAULT_TOKEN = os.environ.get("VAULT_TOKEN", "root")
KV_MOUNT = os.environ.get("VAULT_KV_MOUNT", "secret")
AUDIT_LOG_PATH = os.environ.get("VAULT_DEMO_AUDIT_LOG", "/tmp/vault-demo-audit.log")

# --- Demo IdP / Authorization Server signing keys (RS256) ---
PRIVATE_KEY_PATH = Path(os.environ.get("IDP_PRIVATE_KEY", str(KEYS_DIR / "idp_private.pem")))
PUBLIC_KEY_PATH = Path(os.environ.get("IDP_PUBLIC_KEY", str(KEYS_DIR / "idp_public.pem")))

# --- Token / claim conventions ---
ISSUER = os.environ.get("AS_ISSUER", "https://auth-server.demo.local")
CLIENT_AUDIENCE = "as-clients"    # audience of the IdP/AS access tokens (subject/actor)
VAULT_AUDIENCE = "vault"          # audience of the OBO/RAR token (consumed by Vault OAuth RS)
ACCESS_TOKEN_TTL_SECONDS = 900    # AS access tokens (human / agent)
OBO_TOKEN_TTL_SECONDS = 300       # exchanged OBO/RAR token
POLICY_TOKEN_TTL = "2m"           # short-lived policy-scoped tokens used for gate checks

# --- OAuth Resource Server / Agent Registry ---
OAUTH_RS_PROFILE = "as-delegation"
RAR_TYPE = "vault:path_access"    # RFC 9396 authorization_details type

# --- Demo identities ---
AGENT_ID = "credit-agent"
HUMAN_IDS = ["rm-alice", "rm-carol"]

IDENTITIES: dict[str, dict] = {
    "rm-alice": {
        "kind": "human",
        "display": "RM Alice",
        "role": "与信担当 (フル)",
        "external_id": "rm-alice",
        "baseline_policy": "human-baseline",
    },
    "rm-carol": {
        "kind": "human",
        "display": "RM Carol",
        "role": "照会のみ (制限)",
        "external_id": "rm-carol",
        "baseline_policy": "human-limited",
    },
    "credit-agent": {
        "kind": "agent",
        "display": "Credit Agent",
        "role": "与信アシスタント",
        "external_id": "credit-agent",
        "ceiling_policy": "agent-ceiling",
    },
}

# --- Demo resources (Vault logical paths) ---
DB_ROLE = "credit-reader"
DB_CREDS_PATH = f"database/creds/{DB_ROLE}"

RESOURCES: dict[str, dict] = {
    DB_CREDS_PATH: {
        "kind": "db",
        "label": "DB動的資格情報 (credit-reader)",
        "desc": "与信DBへの短命の動的クレデンシャル",
    },
    "secret/data/credit/scoring-api": {
        "kind": "kv",
        "label": "KV: スコアリングAPIキー",
        "desc": "与信スコアリングサービスの静的シークレット",
    },
    "secret/data/credit/internal": {
        "kind": "kv",
        "label": "KV: 内部管理メモ",
        "desc": "Sensitive secret outside the agent ceiling",
    },
}


def is_db_path(path: str) -> bool:
    return path.startswith("database/creds/")


def baseline_policy(human: str) -> str:
    return IDENTITIES[human]["baseline_policy"]


def ceiling_policy(agent: str) -> str:
    return IDENTITIES[agent]["ceiling_policy"]
