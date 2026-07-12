"""Authorization broker (atomic endpoint) — native Vault OAuth RS.

Vault Enterprise 2.0.3 Native AI Agent Support. The agent presents an OBO/RAR
token (or a direct token) as `X-Vault-Token`; Vault's OAuth Resource Server
resolves the identity, looks up the Agent Registry ceiling, and enforces

    permitted = subject baseline  ∩  agent ceiling  ∩  RAR

per request. This endpoint mints the token via the demo AS, presents it to Vault
natively, and returns Vault's real verdict + data (dynamic PostgreSQL creds for
`database/creds/*`, KV secret otherwise) together with an explanatory gate
breakdown. For the step-by-step, per-JWT visualisation the GUI uses
/broker/session/*; this atomic endpoint is convenient for scripts and tests.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import authz, config, idp, token_exchange
from .vault_client import VaultClient, VaultError

router = APIRouter(tags=["broker"])


class ReadRequest(BaseModel):
    path: str                       # Vault logical path, e.g. "database/creds/credit-reader"
    mode: str = "obo"               # "obo" | "direct"
    human: str | None = None        # required for obo (rm-alice / rm-carol)
    rar: list[str] | None = None    # RAR paths; default [path]
    operation: str = "read"


def _resource(path: str) -> dict:
    return config.RESOURCES.get(path, {"kind": "kv" if path.startswith("secret/") else "unknown"})


def _shape_result(path: str, body: dict) -> dict:
    """Shape Vault's 200 response into the demo result envelope."""
    if config.is_db_path(path):
        data = body.get("data", {})
        return {"kind": "db", "secret": None, "db_creds": {
            "username": data.get("username"),
            "password": data.get("password"),
            "lease_id": body.get("lease_id"),
            "lease_duration": body.get("lease_duration"),
            "renewable": body.get("renewable"),
            "role": path.split("/")[-1],
            "engine": "database (postgresql-database-plugin)",
        }}
    return {"kind": "kv", "db_creds": None, "secret": (body.get("data") or {}).get("data")}


@router.post("/broker/read-secret")
def read_secret(req: ReadRequest) -> dict:
    if req.mode not in ("obo", "direct"):
        raise HTTPException(status_code=400, detail="mode must be 'obo' or 'direct'")
    if req.mode == "obo" and not req.human:
        raise HTTPException(status_code=400, detail="human is required for obo mode")
    if req.human is not None and req.human not in config.IDENTITIES:
        raise HTTPException(status_code=400, detail=f"unknown human '{req.human}'")

    vc = VaultClient()
    agent = config.AGENT_ID
    rar_paths = req.rar if req.rar is not None else [req.path]
    authorization_details = authz.build_rar(rar_paths, req.operation)
    obo_claims: Any = None

    base = {
        "mode": req.mode, "operation": req.operation, "path": req.path,
        "resource": _resource(req.path), "human": req.human, "agent": agent,
        "rar_paths": rar_paths,
    }
    try:
        # 1) AS mints the token the agent will present to Vault.
        agent_tok, _ = idp.build_access_token(agent)
        if req.mode == "obo":
            human_tok, _ = idp.build_access_token(req.human)
            token, obo_claims, _s, _a = token_exchange.issue_obo(
                human_tok, agent_tok, authorization_details)
        else:
            token, obo_claims, _a = token_exchange.issue_direct(agent_tok, authorization_details)

        # 2) NATIVE: present the token to Vault; Vault decides.
        status, body = vc.present(token, req.path,
                                  step=f"Agent → Vault OAuth RS: {req.path} に提示 (X-Vault-Token)")
        native = {"status": status, "ok": status == 200, "path": req.path}

        # 3) Explanatory gate breakdown (not the decision).
        if req.mode == "obo":
            evaluation = authz.explain_obo(vc, req.human, agent, req.path, req.operation, authorization_details)
        else:
            evaluation = authz.explain_direct(vc, agent, req.path, req.operation)

        decision = "allow" if native["ok"] else "deny"
        reason = authz.reason_for(native["ok"], evaluation, req.path, req.operation,
                                  req.human, agent, req.mode, status)
        evaluation = {**evaluation, "native_status": status, "native_decision": decision,
                      "consistent": evaluation["permitted"] == native["ok"]}

        result = {"kind": None, "db_creds": None, "secret": None}
        if native["ok"]:
            result = _shape_result(req.path, body)

        return {**base, "obo": obo_claims, "native": native, "evaluation": evaluation,
                "decision": decision, "reason": reason, "result": result,
                "vault_trace": vc.trace}
    except (VaultError, ValueError) as exc:
        return {**base, "obo": obo_claims, "native": None, "evaluation": None,
                "decision": "error", "reason": str(exc),
                "result": {"kind": None, "db_creds": None, "secret": None},
                "vault_trace": vc.trace}
    finally:
        vc.close()
