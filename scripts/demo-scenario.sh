#!/usr/bin/env bash
# Run one demo scenario end-to-end against the running broker and print a summary.
# The broker mints an OBO/RAR (or direct) token and presents it to Vault natively.
#   usage: demo-scenario.sh obo    <human> <path> [rar_path ...]
#          demo-scenario.sh direct <path> [rar_path ...]
# examples:
#   demo-scenario.sh obo rm-alice database/creds/credit-reader
#   demo-scenario.sh obo rm-alice secret/data/credit/scoring-api database/creds/credit-reader
#   demo-scenario.sh direct database/creds/credit-reader
set -euo pipefail
BROKER="${BROKER:-http://127.0.0.1:8000}"
CT='content-type: application/json'

mode="$1"; shift
if [[ "$mode" == "obo" ]]; then
  human="$1"; path="$2"; shift 2
else
  path="$1"; shift
fi
rar=("$@"); [[ ${#rar[@]} -eq 0 ]] && rar=("$path")

# build the request JSON (mode, human?, path, rar[]) with python to keep quoting sane
BODY="$(MODE="$mode" HUMAN="${human:-}" PATH_="$path" RAR="${rar[*]}" python3 -c '
import json, os
mode = os.environ["MODE"]
body = {"mode": mode, "path": os.environ["PATH_"], "rar": os.environ["RAR"].split()}
if mode == "obo":
    body["human"] = os.environ["HUMAN"]
print(json.dumps(body))
')"

curl -s -X POST "$BROKER/broker/read-secret" -H "$CT" -d "$BODY" | python3 -c '
import sys, json
r = json.load(sys.stdin)
print("mode      :", r["mode"])
print("path      :", r["path"], " rar:", r.get("rar_paths"))
native = r.get("native") or {}
print("Vault     : HTTP", native.get("status"))
print("decision  :", (r["decision"] or "").upper())
print("reason    :", r["reason"])
ev = r.get("evaluation") or {}
gates = ev.get("gates") or {}
for name in ("subject", "ceiling", "rar"):
    g = gates.get(name)
    if not g:
        continue
    if name == "rar":
        paths = [ad.get("path") for ad in g.get("authorization_details", [])]
        print("  gate {:<8}: RAR={} authorized={}".format(name, paths, g.get("authorized")))
    else:
        print("  gate {:<8}: policy={} caps={} authorized={}".format(
            name, g.get("policy"), g.get("capabilities"), g.get("authorized")))
res = r.get("result") or {}
if res.get("kind") == "db" and res.get("db_creds"):
    dc = res["db_creds"]
    print("result    : dynamic DB creds user={} lease={}s".format(dc.get("username"), dc.get("lease_duration")))
elif res.get("kind") == "kv" and res.get("secret"):
    print("result    : KV secret keys={}".format(list(res["secret"].keys())))
else:
    print("result    : (none)")
print("Vault API calls:")
for t in r.get("vault_trace", []):
    print("   {} {} -> {} ({}ms)".format(t["method"], t["path"], t["status"], t["duration_ms"]))
'
