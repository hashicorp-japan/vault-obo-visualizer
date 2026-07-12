#!/usr/bin/env python3
"""Native OAuth Resource Server de-risk check (Vault 2.0.3-ent).

Stands up a local JWKS server (reusing keys/), wires Vault natively against the
real Postgres container, mints an OBO/RAR JWT and presents it as X-Vault-Token.

Validates the authorization model  permitted = subject baseline ∩ agent ceiling ∩ RAR:
  (a) sub=rm-alice act=credit-agent RAR=[DB]        GET database/creds/credit-reader  -> 200
  (b) same OBO (RAR=[DB])                           GET secret/data/credit/scoring-api -> 403 (RAR gate)
  (c) RAR=[scoring-api]                             GET secret/data/credit/scoring-api -> 200
  (d) RAR=[internal]                                GET secret/data/credit/internal    -> 403 (ceiling gate)

Run with the server venv:  server/.venv/bin/python scripts/native_check.py
Requires: local Vault dev on 127.0.0.1:8200 (root), Postgres on 127.0.0.1:5432.
"""
from __future__ import annotations

import base64
import json
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import jwt as pyjwt
from cryptography.hazmat.primitives import serialization

REPO = "/Users/tomochika.kato/Documents/dev/vault-demo"
VAULT = "http://127.0.0.1:8200"
TOK = {"X-Vault-Token": "root"}
ISSUER = "https://auth-server.demo.local"
JWKS_PORT = 8899
JWKS_URI = f"http://127.0.0.1:{JWKS_PORT}/jwks"
KID = "demo-idp-key-1"
PG_URL = "postgresql://{{username}}:{{password}}@127.0.0.1:5432/bankdb?sslmode=disable"

PRIV = open(f"{REPO}/keys/idp_private.pem").read()
PUB_PEM = open(f"{REPO}/keys/idp_public.pem", "rb").read()

client = httpx.Client(timeout=30.0)


def b64url_uint(v: int) -> str:
    length = (v.bit_length() + 7) // 8
    return base64.urlsafe_b64encode(v.to_bytes(length, "big")).rstrip(b"=").decode()


pub = serialization.load_pem_public_key(PUB_PEM)
nums = pub.public_numbers()
JWKS = {"keys": [{"kty": "RSA", "use": "sig", "alg": "RS256", "kid": KID,
                  "n": b64url_uint(nums.n), "e": b64url_uint(nums.e)}]}


class JwksHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/jwks":
            body = json.dumps(JWKS).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *a):
        pass


def start_jwks():
    srv = HTTPServer(("127.0.0.1", JWKS_PORT), JwksHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    # sanity
    r = client.get(JWKS_URI)
    print(f"[jwks] serving on {JWKS_URI} -> {r.status_code}")


def vw(path: str, data: dict | None = None):
    r = client.post(f"{VAULT}/v1/{path}", headers=TOK, json=data or {})
    return r


def vr(path: str):
    return client.get(f"{VAULT}/v1/{path}", headers=TOK)


def must(r, ok=(200, 204), label=""):
    status = "OK " if r.status_code in ok else "ERR"
    detail = "" if r.status_code in ok else f"  {r.text[:300]}"
    print(f"  [{status}] {label or r.request.url.path} -> {r.status_code}{detail}")
    return r


HUMAN_BASELINE = 'path "database/creds/credit-reader" { capabilities = ["read"] }\npath "secret/data/credit/*" { capabilities = ["read"] }\n'
HUMAN_LIMITED = 'path "secret/data/credit/scoring-api" { capabilities = ["read"] }\n'
AGENT_CEILING = 'path "database/creds/credit-reader" { capabilities = ["read"] }\npath "secret/data/credit/scoring-api" { capabilities = ["read"] }\n'

CREATE_STMT = (
    "CREATE ROLE \"{{name}}\" WITH LOGIN PASSWORD '{{password}}' VALID UNTIL '{{expiration}}'; "
    "GRANT CONNECT ON DATABASE bankdb TO \"{{name}}\"; "
    "GRANT USAGE ON SCHEMA public TO \"{{name}}\"; "
    "GRANT SELECT ON credit_applications TO \"{{name}}\";"
)
REVOKE_STMT = (
    "REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM \"{{name}}\"; "
    "REVOKE ALL PRIVILEGES ON SCHEMA public FROM \"{{name}}\"; "
    "REVOKE CONNECT ON DATABASE bankdb FROM \"{{name}}\"; "
    "DROP ROLE IF EXISTS \"{{name}}\";"
)


def wire():
    print("== activate oauth-resource-server ==")
    r = vw("sys/activation-flags/oauth-resource-server/activate")
    print(f"  activate -> {r.status_code} {r.text[:200] if r.status_code not in (200,204) else ''}")

    print("== database secrets engine + real Postgres ==")
    vw("sys/mounts/database", {"type": "database"})  # ignore already-mounted
    must(vw("database/config/bankdb", {
        "plugin_name": "postgresql-database-plugin",
        "allowed_roles": "credit-reader",
        "connection_url": PG_URL,
        "username": "postgres",
        "password": "rootpass",
    }), label="database/config/bankdb")
    must(vw("database/roles/credit-reader", {
        "db_name": "bankdb",
        "creation_statements": CREATE_STMT,
        "revocation_statements": REVOKE_STMT,
        "default_ttl": "3m",
        "max_ttl": "10m",
    }), label="database/roles/credit-reader")

    print("== policies ==")
    for name, body in [("human-baseline", HUMAN_BASELINE), ("human-limited", HUMAN_LIMITED), ("agent-ceiling", AGENT_CEILING)]:
        must(client.put(f"{VAULT}/v1/sys/policies/acl/{name}", headers=TOK, json={"policy": body}), label=f"policy {name}")

    print("== KV secrets ==")
    must(vw("secret/data/credit/scoring-api", {"data": {"api_key": "demo-scoring-key-DO-NOT-USE-IN-PROD", "endpoint": "https://scoring.internal.bank.example/v1"}}), label="kv scoring-api")
    must(vw("secret/data/credit/internal", {"data": {"note": "internal-only credit memo"}}), label="kv internal")

    print("== OAuth RS profile ==")
    must(vw("sys/config/oauth-resource-server/as-delegation", {
        "issuer_id": ISSUER,
        "use_jwks": True,
        "jwks_uri": JWKS_URI,
        "audiences": "vault",
        "user_claim": "sub",
        "supported_algorithms": "RS256",
        "jwt_type": "access_token",
    }), label="profile as-delegation")
    cfg = vr("sys/config/oauth-resource-server/as-delegation").json()
    config_id = cfg["data"]["config_id"]
    accessor = f"oauth-resource-server_root_{config_id}"
    print(f"  config_id={config_id}  accessor={accessor}")

    print("== identity entities + external_id aliases ==")
    ids = {}
    for name, policies, ext in [("rm-alice", "human-baseline", "rm-alice"), ("rm-carol", "human-limited", "rm-carol"), ("credit-agent", "", "credit-agent")]:
        vw(f"identity/entity", {"name": name, "policies": policies, "external_id": ext})
        eid = vr(f"identity/entity/name/{name}").json()["data"]["id"]
        ids[name] = eid
        # recreate alias by binding label
        vw("identity/entity-alias", {
            "name": f"jwt-binding-{name}",
            "canonical_id": eid,
            "mount_accessor": accessor,
            "issuer": ISSUER,
            "external_id": ext,
        })
        print(f"  {name}: entity={eid[:12]}.. alias=jwt-binding-{name} external_id={ext}")

    print("== agent-registry register credit-agent ==")
    must(vw("agent-registry/register", {
        "display_name": "credit-agent",
        "entity_id": ids["credit-agent"],
        "description": "Credit scoring assistant (demo)",
        "ceiling_policies": "agent-ceiling",
    }), label="agent-registry register")
    return ids


def mint_obo(rar_paths: list[str], subject: str = "rm-alice", actor: str | None = "credit-agent") -> str:
    now = int(time.time())
    payload = {
        "iss": ISSUER,
        "sub": subject,
        "aud": "vault",
        "iat": now, "nbf": now, "exp": now + 300,
        "jti": uuid.uuid4().hex,
        "authorization_details": [
            {"type": "vault:path_access", "path": p, "capabilities": ["read"]} for p in rar_paths
        ],
    }
    if actor:
        payload["act"] = {"sub": actor}
    return pyjwt.encode(payload, PRIV, algorithm="RS256", headers={"kid": KID})


def present(obo: str, path: str) -> tuple[int, str]:
    r = client.get(f"{VAULT}/v1/{path}", headers={"X-Vault-Token": obo})
    return r.status_code, r.text


def main():
    start_jwks()
    wire()

    print("\n================ NATIVE PRESENTATION (X-Vault-Token = OBO/RAR JWT) ================")
    results = []

    obo_db = mint_obo(["database/creds/credit-reader"])
    code, body = present(obo_db, "database/creds/credit-reader")
    ok = code == 200
    results.append(("(a) DB creds, RAR=[DB]  expect 200", code, ok))
    if ok:
        try:
            d = json.loads(body)["data"]
            print(f"  (a) 200  dynamic creds: username={d.get('username')}  (password redacted)")
        except Exception:
            print(f"  (a) 200  {body[:200]}")
    else:
        print(f"  (a) {code}  {body[:400]}")

    code, body = present(obo_db, "secret/data/credit/scoring-api")
    ok = code == 403
    results.append(("(b) scoring-api, RAR=[DB]  expect 403 (RAR gate)", code, ok))
    print(f"  (b) {code}  {'DENY as expected' if ok else body[:300]}")

    obo_scoring = mint_obo(["secret/data/credit/scoring-api"])
    code, body = present(obo_scoring, "secret/data/credit/scoring-api")
    ok = code == 200
    results.append(("(c) scoring-api, RAR=[scoring-api]  expect 200", code, ok))
    if ok:
        try:
            print(f"  (c) 200  kv data keys: {list(json.loads(body)['data']['data'].keys())}")
        except Exception:
            print(f"  (c) 200  {body[:200]}")
    else:
        print(f"  (c) {code}  {body[:400]}")

    obo_internal = mint_obo(["secret/data/credit/internal"])
    code, body = present(obo_internal, "secret/data/credit/internal")
    ok = code == 403
    results.append(("(d) internal, RAR=[internal]  expect 403 (ceiling gate)", code, ok))
    print(f"  (d) {code}  {'DENY as expected' if ok else body[:300]}")

    obo_carol = mint_obo(["database/creds/credit-reader"], subject="rm-carol")
    code, body = present(obo_carol, "database/creds/credit-reader")
    ok = code == 403
    results.append(("(e) rm-carol DB, RAR=[DB]  expect 403 (subject baseline)", code, ok))
    print(f"  (e) {code}  {'DENY as expected' if ok else body[:300]}")

    direct = mint_obo(["database/creds/credit-reader"], subject="credit-agent", actor=None)
    code, body = present(direct, "database/creds/credit-reader")
    ok = code == 403
    results.append(("(f) direct credit-agent DB (no act)  expect 403 (no baseline)", code, ok))
    print(f"  (f) {code}  {'DENY as expected' if ok else body[:300]}")

    print("\n================ SUMMARY ================")
    all_ok = True
    for label, code, ok in results:
        all_ok = all_ok and ok
        print(f"  [{'PASS' if ok else 'FAIL'}] {label}  (got {code})")
    print("\nNATIVE OAUTH RS RESOLUTION:", "WORKING ✅" if all_ok else "NOT WORKING ❌")
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
