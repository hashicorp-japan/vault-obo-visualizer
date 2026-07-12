from fastapi.testclient import TestClient

from app import config, idp, token_exchange
from app.authz import build_rar
from app.main import app

client = TestClient(app)


def _issue(subject: str) -> str:
    return client.post("/idp/token", json={"subject": subject}).json()["access_token"]


def _exchange(subject_token: str, actor_token: str):
    return client.post(
        "/oauth/token-exchange",
        json={"subject_token": subject_token, "actor_token": actor_token},
    )


def test_exchange_produces_obo_with_act_claim_and_vault_audience():
    resp = _exchange(_issue("rm-alice"), _issue("credit-agent"))
    assert resp.status_code == 200
    body = resp.json()
    assert body["delegation"] == {"subject": "rm-alice", "actor": "credit-agent"}

    # OBO token genuinely verifies and carries RFC 8693 act claim, aud=vault
    claims = token_exchange.verify_obo(body["access_token"])
    assert claims["sub"] == "rm-alice"
    assert claims["act"]["sub"] == "credit-agent"
    assert claims["aud"] == config.VAULT_AUDIENCE

    human, agent = token_exchange.principals_from_obo(claims)
    assert (human, agent) == ("rm-alice", "credit-agent")


def test_exchange_carries_authorization_details():
    ad = build_rar(["database/creds/credit-reader"])
    resp = client.post("/oauth/token-exchange", json={
        "subject_token": _issue("rm-alice"),
        "actor_token": _issue("credit-agent"),
        "authorization_details": ad,
    })
    claims = token_exchange.verify_obo(resp.json()["access_token"])
    assert claims["authorization_details"][0]["path"] == "database/creds/credit-reader"
    assert claims["authorization_details"][0]["type"] == config.RAR_TYPE


def test_subject_must_be_human():
    resp = _exchange(_issue("credit-agent"), _issue("credit-agent"))
    assert resp.status_code == 400
    assert "subject_token must belong to a human" in resp.json()["detail"]


def test_actor_must_be_agent():
    # rm-carol (a human) as actor is invalid
    resp = _exchange(_issue("rm-alice"), _issue("rm-carol"))
    assert resp.status_code == 400
    assert "actor_token must belong to the agent" in resp.json()["detail"]


def test_invalid_subject_token_rejected():
    resp = _exchange("not-a-jwt", _issue("credit-agent"))
    assert resp.status_code == 400
    assert "invalid subject_token" in resp.json()["detail"]


def test_tampered_actor_token_rejected():
    actor = _issue("credit-agent")
    tampered = actor[:-3] + ("aaa" if not actor.endswith("aaa") else "bbb")
    resp = _exchange(_issue("rm-alice"), tampered)
    assert resp.status_code == 400


def test_wrong_grant_type_rejected():
    resp = client.post("/oauth/token-exchange", json={
        "subject_token": _issue("rm-alice"),
        "actor_token": _issue("credit-agent"),
        "grant_type": "password",
    })
    assert resp.status_code == 400


def test_carol_exchange_ok_for_subject_deny_scenario():
    # rm-carol + credit-agent is a valid exchange (used to demonstrate subject-baseline deny at Vault)
    resp = _exchange(_issue("rm-carol"), _issue("credit-agent"))
    assert resp.status_code == 200
    claims = token_exchange.verify_obo(resp.json()["access_token"])
    assert claims["sub"] == "rm-carol"
    assert claims["act"]["sub"] == "credit-agent"


def test_issue_direct_has_no_act_claim():
    agent_tok, _ = idp.build_access_token("credit-agent")
    ad = build_rar(["database/creds/credit-reader"])
    tok, decoded, actor = token_exchange.issue_direct(agent_tok, ad)
    assert decoded["sub"] == "credit-agent"
    assert decoded["aud"] == config.VAULT_AUDIENCE
    assert "act" not in decoded
    assert decoded["authorization_details"][0]["path"] == "database/creds/credit-reader"
    assert actor["sub"] == "credit-agent"


def test_issue_direct_rejects_human_token():
    human_tok, _ = idp.build_access_token("rm-alice")
    try:
        token_exchange.issue_direct(human_tok)
        assert False, "expected ValueError for human token in direct flow"
    except ValueError as exc:
        assert "agent" in str(exc)
