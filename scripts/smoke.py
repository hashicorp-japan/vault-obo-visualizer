#!/usr/bin/env python3
"""End-to-end smoke test for the NATIVE Vault OAuth RS demo.

Drives the running broker through the scenario matrix defined in
config/scenarios.json and checks each native decision matches expectation.
Every decision here is Vault's own verdict (the broker presents an OBO/RAR or
direct token as X-Vault-Token; Vault's OAuth Resource Server decides).

Usage: BROKER=http://127.0.0.1:8000 server/.venv/bin/python scripts/smoke.py
Exits non-zero if any scenario's decision does not match its expectation.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

BROKER = os.environ.get("BROKER", "http://127.0.0.1:8000")
ROOT = pathlib.Path(__file__).resolve().parents[1]


def _req(method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{BROKER}{path}", data=data, method=method,
        headers={"content-type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode())


def run_scenario(s: dict) -> dict:
    payload = {"mode": s["mode"], "path": s["path"]}
    if s["mode"] == "obo":
        payload["human"] = s["human"]
    if s.get("rar") is not None:
        payload["rar"] = s["rar"]
    return _req("POST", "/broker/read-secret", payload)


def _result_note(result: dict) -> str:
    if result.get("kind") == "db" and result.get("db_creds"):
        return f"db user={result['db_creds'].get('username')}"
    if result.get("kind") == "kv" and result.get("secret"):
        return f"kv keys={list(result['secret'].keys())}"
    return "-"


def main() -> int:
    scenarios = json.loads((ROOT / "config" / "scenarios.json").read_text())["scenarios"]
    try:
        health = _req("GET", "/health")
    except urllib.error.URLError as exc:
        print(f"ERROR: broker not reachable at {BROKER}: {exc}")
        return 2
    print(f"broker OK, Vault reachable={health.get('vault', {}).get('reachable')} "
          f"version={health.get('vault', {}).get('version')}\n")

    failures = 0
    for s in scenarios:
        result = run_scenario(s)
        decision = result.get("decision")
        native = (result.get("native") or {}).get("status")
        ok = decision == s["expect"]
        failures += 0 if ok else 1
        mark = "PASS" if ok else "FAIL"
        who = f"{s['mode']}/{s.get('human') or 'credit-agent'}"
        print(f"[{mark}] {s['id']:8} {who:16} {s['path']:34} "
              f"-> {decision:5} (HTTP {native}, expect {s['expect']})  {_result_note(result.get('result', {}))}")
        if not ok:
            print(f"        reason: {result.get('reason')}")

    print()
    if failures:
        print(f"{failures} scenario(s) did not match expectation")
        return 1
    print("all scenarios matched Vault's native verdict OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
