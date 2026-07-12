from fastapi.testclient import TestClient

from app import config, jwt_utils
from app.main import app

client = TestClient(app)


def test_issue_token_for_human_is_signed_and_verifiable():
    resp = client.post("/idp/token", json={"subject": "rm-alice"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "Bearer"
    token = body["access_token"]

    # signature + issuer + audience genuinely verify
    claims = jwt_utils.verify(token, audience=config.CLIENT_AUDIENCE)
    assert claims["sub"] == "rm-alice"
    assert claims["iss"] == config.ISSUER
    assert claims["kind"] == "human"
    assert claims["exp"] > claims["iat"]


def test_issue_token_for_agent():
    resp = client.post("/idp/token", json={"subject": "credit-agent"})
    assert resp.status_code == 200
    claims = jwt_utils.verify(resp.json()["access_token"], audience=config.CLIENT_AUDIENCE)
    assert claims["sub"] == "credit-agent"
    assert claims["kind"] == "agent"


def test_unknown_subject_rejected():
    resp = client.post("/idp/token", json={"subject": "mallory"})
    assert resp.status_code == 400


def test_tampered_token_fails_verification():
    token = client.post("/idp/token", json={"subject": "rm-alice"}).json()["access_token"]
    tampered = token[:-3] + ("aaa" if not token.endswith("aaa") else "bbb")
    try:
        jwt_utils.verify(tampered, audience=config.CLIENT_AUDIENCE)
        assert False, "tampered token should not verify"
    except jwt_utils.InvalidTokenError:
        pass


def test_jwks_exposes_rsa_public_key():
    body = client.get("/idp/jwks").json()
    assert len(body["keys"]) == 1
    key = body["keys"][0]
    assert key["kty"] == "RSA"
    assert key["alg"] == "RS256"
    assert key["kid"]
    assert key["n"] and key["e"]


def test_identities_endpoint_lists_demo_identities():
    body = client.get("/idp/identities").json()
    assert set(body.keys()) == {"rm-alice", "rm-carol", "credit-agent"}
    assert body["credit-agent"]["kind"] == "agent"
    assert body["rm-alice"]["kind"] == "human"
