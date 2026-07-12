"""End-to-end matrix test driven by config/scenarios.json.

Runs each scenario through the atomic broker (mint OBO/RAR -> present to Vault
natively) and asserts Vault's decision, the returned material, and that Vault
audited the run. Requires the demo stack; skips if unreachable.
"""
import json
import pathlib

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app

client = TestClient(app)

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCENARIOS = json.loads((ROOT / "config" / "scenarios.json").read_text())["scenarios"]


def _stack_ready() -> bool:
    try:
        h = httpx.get(f"{config.VAULT_ADDR}/v1/sys/health", timeout=2.0)
        j = httpx.get("http://127.0.0.1:8000/idp/jwks", timeout=2.0)
        return h.status_code < 500 and j.status_code == 200
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _stack_ready(), reason="demo stack (Vault + broker JWKS) not reachable")


def _run(s: dict) -> dict:
    payload = {"mode": s["mode"], "path": s["path"]}
    if s["mode"] == "obo":
        payload["human"] = s["human"]
    if s.get("rar") is not None:
        payload["rar"] = s["rar"]
    return client.post("/broker/read-secret", json=payload).json()


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[f"{s['id']}-{s['expect']}" for s in SCENARIOS])
def test_scenario_matrix(scenario):
    result = _run(scenario)
    assert result["decision"] == scenario["expect"], result.get("reason")
    if scenario["expect"] == "allow":
        assert result["native"]["status"] == 200
        assert result["result"]["kind"] in ("db", "kv")
    else:
        assert result["native"]["status"] == 403
        assert result["result"]["kind"] is None


def test_matrix_covers_all_decision_types():
    decisions = {s["expect"] for s in SCENARIOS}
    assert {"allow", "deny"} <= decisions


def test_audit_records_native_obo_presentation():
    baseline = client.get("/vault/audit/tail", params={"limit": 0}).json()["next_offset"]
    _run({"mode": "obo", "human": "rm-alice", "path": "database/creds/credit-reader",
          "rar": ["database/creds/credit-reader"]})
    after = client.get("/vault/audit/tail", params={"offset": baseline}).json()
    # the native OBO presentation should appear carrying RAR provenance
    native = [
        e for e in after["entries"]
        if e.get("oauth_rs") and e.get("path") == "database/creds/credit-reader"
    ]
    assert native, "expected an audited native OBO presentation with oauth_rs metadata"
