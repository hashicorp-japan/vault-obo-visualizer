"""Scenario matrix tests for the native authorization broker.

The broker mints an OBO/RAR (or direct) token and presents it to Vault, whose
OAuth Resource Server makes the authoritative decision. These require the demo
stack (Vault + broker JWKS on :8000 + Postgres) and skip otherwise.
"""
import httpx
import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app

client = TestClient(app)


def _stack_ready() -> bool:
    try:
        h = httpx.get(f"{config.VAULT_ADDR}/v1/sys/health", timeout=2.0)
        j = httpx.get("http://127.0.0.1:8000/idp/jwks", timeout=2.0)
        return h.status_code < 500 and j.status_code == 200
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _stack_ready(), reason="demo stack (Vault + broker JWKS) not reachable")


def _read(mode: str, path: str, human: str | None = None, rar: list[str] | None = None) -> dict:
    payload: dict = {"mode": mode, "path": path}
    if human is not None:
        payload["human"] = human
    if rar is not None:
        payload["rar"] = rar
    return client.post("/broker/read-secret", json=payload).json()


# --- S1: OBO allow, dynamic DB creds ---------------------------------------

def test_s1_obo_alice_db_allow():
    r = _read("obo", "database/creds/credit-reader", human="rm-alice",
              rar=["database/creds/credit-reader"])
    assert r["mode"] == "obo"
    assert r["decision"] == "allow"
    assert r["native"]["status"] == 200
    assert r["result"]["kind"] == "db"
    assert r["result"]["db_creds"]["username"].startswith("v_")
    assert r["result"]["db_creds"]["password"]
    g = r["evaluation"]["gates"]
    assert g["subject"]["authorized"] and g["ceiling"]["authorized"] and g["rar"]["authorized"]
    assert r["evaluation"]["consistent"] is True


# --- S2: OBO deny by agent ceiling -----------------------------------------

def test_s2_obo_alice_internal_deny_ceiling():
    r = _read("obo", "secret/data/credit/internal", human="rm-alice",
              rar=["secret/data/credit/internal"])
    assert r["decision"] == "deny"
    assert r["native"]["status"] == 403
    assert r["result"]["kind"] is None
    g = r["evaluation"]["gates"]
    assert g["subject"]["authorized"] is True
    assert g["ceiling"]["authorized"] is False


# --- S3: OBO deny by RAR ----------------------------------------------------

def test_s3_obo_alice_scoring_deny_rar():
    r = _read("obo", "secret/data/credit/scoring-api", human="rm-alice",
              rar=["database/creds/credit-reader"])
    assert r["decision"] == "deny"
    assert r["native"]["status"] == 403
    g = r["evaluation"]["gates"]
    assert g["subject"]["authorized"] is True
    assert g["ceiling"]["authorized"] is True
    assert g["rar"]["authorized"] is False


# --- S4: OBO deny by subject baseline --------------------------------------

def test_s4_obo_carol_db_deny_subject():
    r = _read("obo", "database/creds/credit-reader", human="rm-carol",
              rar=["database/creds/credit-reader"])
    assert r["decision"] == "deny"
    assert r["native"]["status"] == 403
    assert r["evaluation"]["gates"]["subject"]["authorized"] is False


# --- S5: OBO allow, KV secret ----------------------------------------------

def test_s5_obo_alice_scoring_allow():
    r = _read("obo", "secret/data/credit/scoring-api", human="rm-alice",
              rar=["secret/data/credit/scoring-api"])
    assert r["decision"] == "allow"
    assert r["native"]["status"] == 200
    assert r["result"]["kind"] == "kv"
    assert "api_key" in r["result"]["secret"]


# --- direct: agent alone denied --------------------------------------------

def test_direct_agent_db_deny():
    r = _read("direct", "database/creds/credit-reader",
              rar=["database/creds/credit-reader"])
    assert r["mode"] == "direct"
    assert r["decision"] == "deny"
    assert r["native"]["status"] == 403
    assert r["result"]["kind"] is None


# --- cross-cutting ----------------------------------------------------------

def test_obo_present_is_in_trace():
    r = _read("obo", "database/creds/credit-reader", human="rm-alice",
              rar=["database/creds/credit-reader"])
    presented = [t for t in r["vault_trace"] if t["path"].endswith("/database/creds/credit-reader")]
    assert presented, "expected the native OBO presentation in the vault trace"
    assert presented[0]["status"] == 200


def test_missing_human_for_obo_returns_400():
    resp = client.post("/broker/read-secret", json={"path": "database/creds/credit-reader"})
    assert resp.status_code == 400
