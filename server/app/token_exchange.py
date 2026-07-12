"""RFC 8693 Token Exchange -> OBO/RAR token (the delegation Authorization Server).

The AI Agent presents:
  - subject_token: the human's access token (the principal being acted for)
  - actor_token:   the agent's own access token (the actor doing the acting)
  - authorization_details (RFC 9396 RAR): the Vault path(s)/capabilities this
    specific request is allowed to touch.

The AS verifies both and mints a signed OBO token whose `sub` is the human,
whose `act` claim identifies the agent, and which carries `authorization_details`
(RAR). `aud` is `vault` — the token is consumed by Vault's OAuth Resource Server.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import config, jwt_utils

router = APIRouter(tags=["token-exchange"])

GRANT_TYPE = "urn:ietf:params:oauth:grant-type:token-exchange"
TOKEN_TYPE_JWT = "urn:ietf:params:oauth:token-type:jwt"
TOKEN_TYPE_ACCESS = "urn:ietf:params:oauth:token-type:access_token"


class TokenExchangeRequest(BaseModel):
    subject_token: str
    actor_token: str
    grant_type: str = GRANT_TYPE
    subject_token_type: str | None = TOKEN_TYPE_ACCESS
    actor_token_type: str | None = TOKEN_TYPE_ACCESS
    requested_token_type: str | None = TOKEN_TYPE_JWT
    audience: str | None = config.VAULT_AUDIENCE
    authorization_details: list[dict[str, Any]] | None = None


def _verify_access_token(token: str, label: str) -> dict:
    try:
        return jwt_utils.verify(token, audience=config.CLIENT_AUDIENCE)
    except jwt_utils.InvalidTokenError as exc:
        raise ValueError(f"invalid {label}: {exc}") from exc


def issue_obo(
    subject_token: str,
    actor_token: str,
    authorization_details: list[dict] | None = None,
) -> tuple[str, dict, dict, dict]:
    """Verify subject+actor tokens and mint the OBO/RAR token.

    Returns (obo_jwt, decoded_claims, subject_claims, actor_claims).
    Raises ValueError on any validation failure.
    """
    subject = _verify_access_token(subject_token, "subject_token")
    actor = _verify_access_token(actor_token, "actor_token")

    if subject.get("kind") != "human":
        raise ValueError("subject_token must belong to a human (the principal being represented)")
    if actor.get("kind") != "agent":
        raise ValueError("actor_token must belong to the agent (the actor performing the action)")

    obo_claims: dict[str, Any] = {
        "sub": subject["sub"],
        "aud": config.VAULT_AUDIENCE,
        "kind": "human",
        "name": subject.get("name"),
        # RFC 8693 actor claim: identifies the delegated actor (the agent).
        "act": {"sub": actor["sub"], "kind": "agent", "name": actor.get("name")},
    }
    if authorization_details:
        # RFC 9396 Rich Authorization Requests
        obo_claims["authorization_details"] = authorization_details

    obo_token = jwt_utils.sign(obo_claims, ttl_seconds=config.OBO_TOKEN_TTL_SECONDS)
    return obo_token, jwt_utils.decode_unverified(obo_token), subject, actor


def issue_direct(
    actor_token: str,
    authorization_details: list[dict] | None = None,
) -> tuple[str, dict, dict]:
    """Mint a *direct-flow* Vault-audience token for the agent (no delegation).

    Used to demonstrate the agent acting alone: `sub` is the agent, there is NO
    `act` claim, `aud` is `vault`. Vault's OAuth RS resolves the agent as the
    subject and evaluates it against the agent's own (empty) baseline, so the
    request is denied - the point being that without a human delegator the agent
    has no standing authority.

    Returns (direct_jwt, decoded_claims, actor_claims). Raises ValueError on
    validation failure.
    """
    actor = _verify_access_token(actor_token, "actor_token")
    if actor.get("kind") != "agent":
        raise ValueError("direct-flow token must belong to the agent")

    claims: dict[str, Any] = {
        "sub": actor["sub"],
        "aud": config.VAULT_AUDIENCE,
        "kind": "agent",
        "name": actor.get("name"),
    }
    if authorization_details:
        claims["authorization_details"] = authorization_details

    token = jwt_utils.sign(claims, ttl_seconds=config.OBO_TOKEN_TTL_SECONDS)
    return token, jwt_utils.decode_unverified(token), actor


@router.post("/oauth/token-exchange")
def token_exchange(req: TokenExchangeRequest) -> dict:
    if req.grant_type != GRANT_TYPE:
        raise HTTPException(status_code=400, detail=f"unsupported grant_type '{req.grant_type}'")
    try:
        obo_token, decoded, subject, actor = issue_obo(
            req.subject_token, req.actor_token, req.authorization_details
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "access_token": obo_token,
        "issued_token_type": TOKEN_TYPE_JWT,
        "token_type": "Bearer",
        "expires_in": config.OBO_TOKEN_TTL_SECONDS,
        "delegation": {"subject": subject["sub"], "actor": actor["sub"]},
        "decoded": decoded,
    }


# --- helpers reused by the broker / session --------------------------------

def verify_obo(token: str) -> dict:
    """Verify an OBO token (signature + issuer + aud=vault). Raises on failure."""
    return jwt_utils.verify(token, audience=config.VAULT_AUDIENCE)


def principals_from_obo(claims: dict) -> tuple[str, str]:
    """Return (human_sub, agent_sub) from verified OBO claims."""
    human = claims.get("sub")
    act = claims.get("act") or {}
    agent = act.get("sub")
    if not human or not agent:
        raise ValueError("OBO token missing sub or act.sub")
    return human, agent
