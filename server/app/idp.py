"""Mock OAuth Identity Provider.

Issues genuine RS256-signed JWT access tokens for the demo identities
(alice, bob, agent). These tokens are later fed into the RFC 8693 token
exchange as `subject_token` (user) and `actor_token` (agent).
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import config, jwt_utils, keys

router = APIRouter(prefix="/idp", tags=["idp"])


class TokenRequest(BaseModel):
    subject: str  # "alice" | "bob" | "agent"


def build_access_token(subject: str) -> tuple[str, dict]:
    """Mint an AS access token for `subject`. Returns (jwt, decoded_claims).

    Reused by the session step engine so the raw JWT + decoded claims can be
    surfaced per step.
    """
    ident = config.IDENTITIES.get(subject)
    if ident is None:
        raise ValueError(f"unknown subject '{subject}'")
    claims = {
        "sub": subject,
        "aud": config.CLIENT_AUDIENCE,
        "name": ident["display"],
        "kind": ident["kind"],
        "role": ident.get("role"),
        "scope": "openid profile",
    }
    token = jwt_utils.sign(claims, ttl_seconds=config.ACCESS_TOKEN_TTL_SECONDS)
    return token, jwt_utils.decode_unverified(token)


@router.post("/token")
def issue_token(req: TokenRequest) -> dict:
    try:
        token, decoded = build_access_token(req.subject)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    ident = config.IDENTITIES[req.subject]
    return {
        "access_token": token,
        "token_type": "Bearer",
        "expires_in": config.ACCESS_TOKEN_TTL_SECONDS,
        "issued_for": {
            "subject": req.subject,
            "kind": ident["kind"],
            "name": ident["display"],
        },
        "decoded": decoded,
    }


@router.get("/jwks")
def jwks() -> dict:
    return keys.jwks()


@router.get("/identities")
def identities() -> dict:
    """Expose the demo identities so the GUI can build its selectors."""
    return {
        key: {"kind": val["kind"], "display": val["display"], "role": val.get("role")}
        for key, val in config.IDENTITIES.items()
    }
