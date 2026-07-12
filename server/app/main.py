"""FastAPI entrypoint for the Vault OBO demo broker.

Task 1 provides the app skeleton plus a /health endpoint that pings Vault.
Later tasks mount additional routers (idp, token exchange, broker, audit).
"""
from __future__ import annotations

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import audit, broker, config, idp, session, token_exchange

app = FastAPI(title="Vault OBO Demo Broker", version="0.1.0")

# Local demo only: GUI runs on a different localhost port, so allow all origins.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(idp.router)
app.include_router(token_exchange.router)
app.include_router(broker.router)
app.include_router(session.router)
app.include_router(audit.router)


@app.get("/health")
def health() -> dict:
    """Report broker liveness and Vault reachability/state."""
    result: dict = {"broker": "ok", "vault_addr": config.VAULT_ADDR}
    try:
        resp = httpx.get(f"{config.VAULT_ADDR}/v1/sys/health", timeout=3.0)
        data = resp.json()
        result["vault"] = {
            "reachable": True,
            "initialized": data.get("initialized"),
            "sealed": data.get("sealed"),
            "version": data.get("version"),
        }
    except Exception as exc:  # noqa: BLE001 - demo: surface any connection error
        result["vault"] = {"reachable": False, "error": str(exc)}
    return result
