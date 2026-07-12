"""Expose Vault's file audit log to the GUI.

Vault writes one JSON object per line to the audit device (enabled during
bootstrap). Sensitive values (tokens) are already HMAC-ed by Vault, so this is
safe to surface. We return a compact summary per entry plus offset metadata so
the GUI can poll for just the entries produced by the current run.

Polling contract:
  - GET /vault/audit/tail?limit=0        -> entries=[], next_offset=<current total>
  - GET /vault/audit/tail?offset=<n>     -> entries produced after line n
  - GET /vault/audit/tail?limit=50       -> the most recent 50 entries
"""
from __future__ import annotations

import json
import os

from fastapi import APIRouter

from . import config

router = APIRouter(tags=["audit"])

MAX_RETURN = 300


def current_offset() -> int:
    """Return the current number of audit log lines (used as a polling baseline)."""
    path = config.AUDIT_LOG_PATH
    if not os.path.exists(path):
        return 0
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return len(fh.read().splitlines())


def _summarize(raw: dict) -> dict:
    req = raw.get("request") or {}
    auth = raw.get("auth") or {}
    resp = raw.get("response") or {}
    resp_auth = (resp.get("auth") or {}) if isinstance(resp, dict) else {}
    meta = auth.get("metadata") or {}

    created_token = None
    if resp_auth:
        created_token = {
            "display_name": resp_auth.get("display_name"),
            "policies": resp_auth.get("token_policies"),
            "metadata": resp_auth.get("metadata"),
        }

    # Native OAuth RS presentations carry the OBO/RAR provenance in the token
    # metadata: the issuer, audience and the RFC 9396 authorization_details (RAR).
    oauth_rs = None
    if any(k.startswith("jwt_") for k in meta):
        oauth_rs = {
            "issuer": meta.get("jwt_issuer"),
            "audience": meta.get("jwt_audience_claim"),
            "authorization_details": meta.get("jwt_authorization_details"),
            "jti": meta.get("jwt_unique_id"),
        }

    return {
        "time": raw.get("time"),
        "type": raw.get("type"),
        "operation": req.get("operation"),
        "path": req.get("path"),
        "mount_type": req.get("mount_type"),
        "display_name": auth.get("display_name"),
        "policies": auth.get("token_policies") or auth.get("policies"),
        "metadata": meta,
        "oauth_rs": oauth_rs,
        "allowed": (auth.get("policy_results") or {}).get("allowed"),
        "error": raw.get("error") or None,
        "accessor": req.get("client_token_accessor"),
        "created_token": created_token,
    }


@router.get("/vault/audit/tail")
def audit_tail(limit: int = 50, offset: int | None = None, include_raw: bool = False) -> dict:
    path = config.AUDIT_LOG_PATH
    if not os.path.exists(path):
        return {
            "exists": False,
            "log_path": path,
            "total": 0,
            "next_offset": 0,
            "entries": [],
            "note": "audit device not enabled yet (run scripts/vault-bootstrap.sh)",
        }

    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()
    total = len(lines)

    if offset is None:
        start = max(0, total - limit)
    else:
        start = max(0, min(offset, total))

    window = lines[start : start + MAX_RETURN]
    truncated = (total - start) > MAX_RETURN

    entries = []
    for line in window:
        line = line.strip()
        if not line:
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError:
            continue
        summary = _summarize(raw)
        if include_raw:
            summary["raw"] = raw
        entries.append(summary)

    return {
        "exists": True,
        "log_path": path,
        "total": total,
        "next_offset": total,
        "returned_from": start,
        "truncated": truncated,
        "hmac_note": "token values are HMAC-ed by Vault; secret values are not logged",
        "entries": entries,
    }
