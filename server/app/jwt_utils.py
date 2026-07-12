"""Sign / verify / decode helpers shared across the IdP, token exchange and broker."""
from __future__ import annotations

import time
import uuid

import jwt as pyjwt

from . import config, keys

ALG = "RS256"


def sign(claims: dict, ttl_seconds: int, extra_headers: dict | None = None) -> str:
    """Sign a JWT with the demo private key. Adds iss/iat/nbf/exp/jti."""
    now = int(time.time())
    payload = {
        "iss": config.ISSUER,
        "iat": now,
        "nbf": now,
        "exp": now + ttl_seconds,
        "jti": uuid.uuid4().hex,
    }
    payload.update(claims)
    headers = {"kid": keys.KID}
    if extra_headers:
        headers.update(extra_headers)
    return pyjwt.encode(payload, keys.private_key_pem(), algorithm=ALG, headers=headers)


def verify(token: str, audience: str | None = None) -> dict:
    """Verify signature + issuer (and audience if given). Raises on failure."""
    kwargs: dict = {"algorithms": [ALG], "issuer": config.ISSUER}
    options: dict = {}
    if audience is not None:
        kwargs["audience"] = audience
    else:
        options["verify_aud"] = False
    return pyjwt.decode(token, keys.public_key_pem(), options=options, **kwargs)


def decode_unverified(token: str) -> dict:
    """Decode claims without verifying (for display in the GUI)."""
    return pyjwt.decode(token, options={"verify_signature": False})


# Re-export common exception for callers that want to catch verification errors.
InvalidTokenError = pyjwt.InvalidTokenError
