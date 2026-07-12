"""Integration tests for the traced Vault client (native OAuth RS presentation).

These hit a live dev-mode Vault that has been bootstrapped
(scripts/vault-bootstrap.sh) AND require the broker's JWKS to be reachable at
:8000 (Vault fetches it to verify the presented token). They skip otherwise.
"""
import httpx
import pytest

from app import config, idp, token_exchange
from app.authz import build_rar
from app.vault_client import VaultClient


def _stack_ready() -> bool:
    try:
        h = httpx.get(f"{config.VAULT_ADDR}/v1/sys/health", timeout=2.0)
        j = httpx.get("http://127.0.0.1:8000/idp/jwks", timeout=2.0)
        return h.status_code < 500 and j.status_code == 200
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _stack_ready(), reason="demo stack (Vault + broker JWKS) not reachable")


def _obo(human: str, rar_paths: list[str]) -> str:
    human_tok, _ = idp.build_access_token(human)
    agent_tok, _ = idp.build_access_token(config.AGENT_ID)
    obo, *_ = token_exchange.issue_obo(human_tok, agent_tok, build_rar(rar_paths))
    return obo


def test_present_allow_db_creds_returns_200_and_masks_token():
    with VaultClient() as vc:
        tok = _obo("rm-alice", ["database/creds/credit-reader"])
        status, body = vc.present(tok, "database/creds/credit-reader")
        assert status == 200
        # real dynamic credentials from the database secrets engine
        assert body["data"]["username"].startswith("v_")
        assert body["data"]["password"]
        # trace recorded and the presented JWT is masked (not full)
        entry = vc.trace[-1]
        assert entry["path"].endswith("/v1/database/creds/credit-reader")
        assert "chars)" in entry["sent_token"]


def test_present_allow_kv_secret_returns_200():
    with VaultClient() as vc:
        tok = _obo("rm-alice", ["secret/data/credit/scoring-api"])
        status, body = vc.present(tok, "secret/data/credit/scoring-api")
        assert status == 200
        assert "api_key" in body["data"]["data"]


def test_present_deny_outside_ceiling_returns_403():
    with VaultClient() as vc:
        tok = _obo("rm-alice", ["secret/data/credit/internal"])
        status, _body = vc.present(tok, "secret/data/credit/internal")
        assert status == 403


def test_present_deny_outside_rar_returns_403():
    with VaultClient() as vc:
        # RAR only grants DB, but we request the scoring-api path
        tok = _obo("rm-alice", ["database/creds/credit-reader"])
        status, _body = vc.present(tok, "secret/data/credit/scoring-api")
        assert status == 403


def test_capabilities_self_reflects_policy_for_explanation():
    with VaultClient() as vc:
        auth = vc.token_create(policies=["human-baseline"], ttl="2m", display_name="test-explain")
        caps = vc.capabilities_self(auth["client_token"], "database/creds/credit-reader")
        assert "read" in caps
