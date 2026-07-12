from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_reports_broker_ok():
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["broker"] == "ok"
    assert "vault_addr" in body
    # vault block always present; reachable true/false depending on env
    assert "vault" in body
    assert "reachable" in body["vault"]
