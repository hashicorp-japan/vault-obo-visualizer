"""Thin, *traced* Vault HTTP API client.

Every call is recorded into `self.trace` (method, path, sanitized request /
response, status, duration). The broker attaches this trace to its response so
the GUI can show exactly which Vault APIs were hit and what they returned.

Sensitive token strings are truncated (not fully hidden) so the demo can show
that real tokens flow, without dumping full credentials. KV secret *values* are
intentionally shown - that is the payoff ("the data really comes from Vault").
"""
from __future__ import annotations

import time
from typing import Any

import httpx

from . import config

SENSITIVE_KEYS = {"jwt", "client_token", "token"}


def _truncate_token(value: Any) -> Any:
    if not isinstance(value, str) or len(value) <= 16:
        return value
    return f"{value[:10]}\u2026{value[-4:]} ({len(value)} chars)"


def _sanitize(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {
            k: (_truncate_token(v) if k in SENSITIVE_KEYS and isinstance(v, str) else _sanitize(v))
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_sanitize(x) for x in obj]
    return obj


class VaultError(Exception):
    def __init__(self, message: str, status: int, body: Any):
        super().__init__(message)
        self.message = message
        self.status = status
        self.body = body


class VaultClient:
    """Synchronous Vault client that records a call trace."""

    def __init__(self, admin_token: str | None = None):
        self.addr = config.VAULT_ADDR
        self.admin_token = admin_token or config.VAULT_TOKEN
        self.trace: list[dict] = []
        self._client = httpx.Client(base_url=self.addr, timeout=5.0)

    # -- context manager -----------------------------------------------------
    def __enter__(self) -> "VaultClient":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    # -- core ---------------------------------------------------------------
    def _request(
        self,
        step: str,
        method: str,
        path: str,
        token: str | None = None,
        json: dict | None = None,
    ) -> tuple[httpx.Response, Any]:
        headers = {}
        if token:
            headers["X-Vault-Token"] = token
        start = time.perf_counter()
        resp = self._client.request(method, path, headers=headers, json=json)
        duration_ms = round((time.perf_counter() - start) * 1000, 1)
        try:
            body: Any = resp.json()
        except Exception:  # noqa: BLE001 - 204/empty bodies
            body = {"raw": resp.text}
        self.trace.append(
            {
                "step": step,
                "method": method,
                "path": path,
                "sent_token": _truncate_token(token) if token else None,
                "request": _sanitize(json) if json is not None else None,
                "status": resp.status_code,
                "response": _sanitize(body),
                "duration_ms": duration_ms,
                "ok": resp.is_success,
            }
        )
        return resp, body

    # -- operations ---------------------------------------------------------
    def present(self, obo_jwt: str, path: str, step: str | None = None) -> tuple[int, Any]:
        """Present an OBO/RAR (or direct) JWT as X-Vault-Token to a logical path.

        This is THE native call: Vault's OAuth Resource Server resolves the
        identity (via external_id binding), looks up the agent registry, and
        evaluates ``subject baseline ∩ agent ceiling ∩ RAR`` per request. On
        allow it returns real data (dynamic DB creds / KV secret); on deny it
        returns 403. Unlike :meth:`read`, this does NOT raise on 403 - the
        denial is a valid demo outcome that the caller inspects.
        """
        resp, body = self._request(
            step or f"Agent → Vault OAuth RS: present JWT ({path})",
            "GET",
            f"/v1/{path}",
            token=obo_jwt,
        )
        return resp.status_code, body

    def read(self, token: str, path: str, step: str | None = None) -> dict:
        """GET a logical Vault path (identity, agent-registry, kv, ...)."""
        resp, body = self._request(step or f"read ({path})", "GET", f"/v1/{path}", token=token)
        if not resp.is_success:
            raise VaultError(f"read failed for {path}", resp.status_code, body)
        return body

    def capabilities_self(self, token: str, path: str, step: str | None = None) -> list[str]:
        resp, body = self._request(
            step or f"capabilities-self ({path})",
            "POST",
            "/v1/sys/capabilities-self",
            token=token,
            json={"paths": [path]},
        )
        if not resp.is_success:
            raise VaultError("capabilities-self failed", resp.status_code, body)
        data = body.get("data", {})
        caps = data.get(path)
        if caps is None:
            caps = data.get("capabilities", [])
        return caps

    def kv_read(self, token: str, logical_path: str, step: str | None = None) -> dict:
        """Read a KV v2 secret at a full logical path, e.g. 'secret/data/credit/scoring-api'."""
        body = self.read(token, logical_path, step=step or f"kv read ({logical_path})")
        return body["data"]["data"]

    def token_create(
        self,
        policies: list[str],
        meta: dict | None = None,
        ttl: str | None = None,
        display_name: str | None = None,
        step: str | None = None,
    ) -> dict:
        payload = {
            "policies": policies,
            "meta": meta or {},
            "ttl": ttl or config.POLICY_TOKEN_TTL,
            "no_parent": True,
            "renewable": False,
        }
        if display_name:
            payload["display_name"] = display_name
        resp, body = self._request(
            step or "token-create (policy-scoped)",
            "POST",
            "/v1/auth/token/create",
            token=self.admin_token,
            json=payload,
        )
        if not resp.is_success:
            raise VaultError("token create failed", resp.status_code, body)
        return body["auth"]  # {client_token, accessor, policies, ...}

    def token_revoke(self, token: str, step: str | None = None) -> bool:
        resp, _ = self._request(
            step or "token-revoke",
            "POST",
            "/v1/auth/token/revoke",
            token=self.admin_token,
            json={"token": token},
        )
        return resp.is_success
