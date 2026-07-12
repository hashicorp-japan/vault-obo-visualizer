"""Tests for the audit tail endpoint."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app import audit, config
from app.main import app

client = TestClient(app)


def _stack_ready() -> bool:
    try:
        h = httpx.get(f"{config.VAULT_ADDR}/v1/sys/health", timeout=2.0)
        j = httpx.get("http://127.0.0.1:8000/idp/jwks", timeout=2.0)
        return h.status_code < 500 and j.status_code == 200
    except Exception:
        return False


def test_missing_audit_file_reports_not_exists(monkeypatch):
    monkeypatch.setattr(config, "AUDIT_LOG_PATH", "/tmp/does-not-exist-xyz.log")
    body = client.get("/vault/audit/tail").json()
    assert body["exists"] is False
    assert body["entries"] == []


def test_summarize_extracts_native_oauth_rs_fields():
    raw = {
        "time": "2026-01-01T00:00:00Z",
        "type": "response",
        "auth": {
            "display_name": "JWT Token with JTI: abc123",
            "token_policies": ["default"],
            "metadata": {
                "jwt_issuer": "https://auth-server.demo.local",
                "jwt_audience_claim": ["vault"],
                "jwt_authorization_details": [
                    {"type": "vault:path_access", "path": "database/creds/credit-reader",
                     "capabilities": ["read"]}
                ],
                "jwt_unique_id": "abc123",
            },
            "policy_results": {"allowed": True},
        },
        "request": {
            "operation": "read",
            "path": "database/creds/credit-reader",
            "mount_type": "database",
        },
    }
    s = audit._summarize(raw)
    assert s["operation"] == "read"
    assert s["path"] == "database/creds/credit-reader"
    assert s["allowed"] is True
    assert s["oauth_rs"]["issuer"] == "https://auth-server.demo.local"
    assert s["oauth_rs"]["audience"] == ["vault"]
    assert s["oauth_rs"]["authorization_details"][0]["path"] == "database/creds/credit-reader"


def test_summarize_non_oauth_entry_has_no_oauth_rs():
    raw = {
        "type": "response",
        "auth": {"display_name": "token", "metadata": {"role": "x"}},
        "request": {"operation": "update", "path": "sys/capabilities-self"},
    }
    s = audit._summarize(raw)
    assert s["oauth_rs"] is None


@pytest.mark.skipif(not _stack_ready(), reason="demo stack (Vault + broker JWKS) not reachable")
def test_tail_captures_native_present_via_offset_polling():
    # baseline offset (limit=0 returns no entries but current total)
    baseline = client.get("/vault/audit/tail", params={"limit": 0}).json()["next_offset"]

    # perform a native OBO read that Vault will audit
    client.post("/broker/read-secret", json={
        "mode": "obo", "human": "rm-alice",
        "path": "database/creds/credit-reader", "rar": ["database/creds/credit-reader"],
    })

    after = client.get("/vault/audit/tail", params={"offset": baseline}).json()
    assert after["exists"] is True
    assert after["total"] > baseline
    paths = [e["path"] for e in after["entries"] if e.get("path")]
    assert any("database/creds/credit-reader" in p for p in paths)
