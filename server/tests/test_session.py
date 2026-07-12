"""Tests for the native session-based step engine.

Require the demo stack (Vault + broker JWKS on :8000 + Postgres); skip otherwise.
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


def _start(mode, path, human=None, rar=None):
    payload = {"mode": mode, "path": path}
    if human is not None:
        payload["human"] = human
    if rar is not None:
        payload["rar"] = rar
    return client.post("/broker/session/start", json=payload).json()


def _step_all(sid):
    steps = []
    while True:
        body = client.post(f"/broker/session/{sid}/step").json()
        steps.append(body["step"])
        if body["step"]["done"]:
            return steps, body["summary"]


def test_start_obo_returns_7_step_plan_and_baseline():
    s = _start("obo", "database/creds/credit-reader", "rm-alice")
    assert len(s["plan"]) == 7
    assert s["plan"][0]["id"] == "human_auth"
    assert [p["id"] for p in s["plan"]] == [
        "human_auth", "agent_request", "consent", "mint_obo", "present", "vault_decide", "issue"]
    assert isinstance(s["audit_baseline"], int)
    assert s["summary"]["decision"] is None


def test_obo_allow_step_by_step_exposes_jwts_native_and_result():
    s = _start("obo", "database/creds/credit-reader", "rm-alice",
               ["database/creds/credit-reader"])
    steps, summary = _step_all(s["session_id"])
    by_id = {st["id"]: st for st in steps}

    # IdP + OBO mint steps carry the raw JWT and decoded claims
    assert by_id["human_auth"]["jwt"] and by_id["human_auth"]["decoded"]["sub"] == "rm-alice"
    assert by_id["mint_obo"]["decoded"]["act"]["sub"] == "credit-agent"
    assert by_id["mint_obo"]["decoded"]["aud"] == config.VAULT_AUDIENCE
    # present step carries the OBO JWT + the real native Vault call
    assert by_id["present"]["jwt"]
    assert by_id["present"]["vault_call"]["path"].endswith("/database/creds/credit-reader")
    assert by_id["present"]["data"]["native_status"] == 200
    # vault_decide has the explanatory gate breakdown
    assert by_id["vault_decide"]["data"]["gates"]["ceiling"]["authorized"] is True
    # final outcome: real dynamic DB creds, issue edge points to the DB node
    assert summary["decision"] == "allow"
    assert summary["native"]["status"] == 200
    assert summary["result"]["db_creds"]["username"].startswith("v_")
    assert by_id["issue"]["status"] == "ok"
    assert by_id["issue"]["edge"]["to"] == "db"


def test_obo_deny_marks_present_fail_and_issue_returns_to_agent():
    s = _start("obo", "secret/data/credit/internal", "rm-alice",
               ["secret/data/credit/internal"])
    steps, summary = _step_all(s["session_id"])
    by_id = {st["id"]: st for st in steps}
    assert summary["decision"] == "deny"
    assert summary["native"]["status"] == 403
    assert by_id["present"]["status"] == "fail"
    assert by_id["issue"]["status"] == "fail"
    assert by_id["issue"]["edge"]["to"] == "agent"
    assert summary["result"]["kind"] is None


def test_direct_plan_is_5_steps_and_denies():
    s = _start("direct", "database/creds/credit-reader",
               rar=["database/creds/credit-reader"])
    assert len(s["plan"]) == 5
    assert [p["id"] for p in s["plan"]] == [
        "agent_auth", "mint_direct", "present", "vault_decide", "issue"]
    body = client.post(f"/broker/session/{s['session_id']}/run-remaining").json()
    assert body["summary"]["decision"] == "deny"
    assert body["summary"]["native"]["status"] == 403


def test_run_remaining_kv_allow():
    s = _start("obo", "secret/data/credit/scoring-api", "rm-alice",
               ["secret/data/credit/scoring-api"])
    body = client.post(f"/broker/session/{s['session_id']}/run-remaining").json()
    assert body["summary"]["decision"] == "allow"
    assert "api_key" in body["summary"]["result"]["secret"]


def test_run_remaining_then_step_is_400():
    s = _start("obo", "database/creds/credit-reader", "rm-alice")
    client.post(f"/broker/session/{s['session_id']}/run-remaining")
    resp = client.post(f"/broker/session/{s['session_id']}/step")
    assert resp.status_code == 400


def test_unknown_session_404():
    assert client.post("/broker/session/nope/step").status_code == 404


def test_obo_requires_human():
    assert client.post("/broker/session/start",
                       json={"mode": "obo", "path": "database/creds/credit-reader"}).status_code == 400
