"""Demo RSA key management for the mock IdP (RS256).

The same keypair is used to sign every JWT in the demo (IdP access tokens,
the exchanged OBO token, and the short-lived Vault-facing assertions). The
public key is registered with Vault's JWT auth method during bootstrap, so
Vault genuinely verifies the tokens the broker presents.
"""
from __future__ import annotations

import base64
from functools import lru_cache

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from . import config

# Key id advertised in JWT headers and the JWKS document.
KID = "demo-idp-key-1"


def ensure_keys() -> None:
    """Generate the demo keypair if it is missing.

    No-op when keys already exist (e.g. created by scripts/gen-keys.sh during
    bootstrap), which keeps the server's key consistent with what Vault trusts.
    """
    if config.PRIVATE_KEY_PATH.exists() and config.PUBLIC_KEY_PATH.exists():
        return
    config.KEYS_DIR.mkdir(parents=True, exist_ok=True)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    config.PRIVATE_KEY_PATH.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    config.PUBLIC_KEY_PATH.write_bytes(
        key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )


@lru_cache
def private_key_pem() -> str:
    ensure_keys()
    return config.PRIVATE_KEY_PATH.read_text()


@lru_cache
def public_key_pem() -> str:
    ensure_keys()
    return config.PUBLIC_KEY_PATH.read_text()


def _b64url_uint(value: int) -> str:
    length = (value.bit_length() + 7) // 8
    return base64.urlsafe_b64encode(value.to_bytes(length, "big")).rstrip(b"=").decode()


def jwks() -> dict:
    """Return the public key as a JWKS document (JSON Web Key Set)."""
    pub = serialization.load_pem_public_key(public_key_pem().encode())
    numbers = pub.public_numbers()  # type: ignore[attr-defined]
    return {
        "keys": [
            {
                "kty": "RSA",
                "use": "sig",
                "alg": "RS256",
                "kid": KID,
                "n": _b64url_uint(numbers.n),
                "e": _b64url_uint(numbers.e),
            }
        ]
    }
