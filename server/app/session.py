"""Session-based step engine for the native OBO/RAR flow.

Drives the flow one step at a time (or all at once) so the GUI can show, per
step, the JWT exchanged (raw + decoded), the Vault API call, and which actor is
talking to which (for the flow diagram).

This is the NATIVE implementation (Vault Enterprise 2.0.3 Native AI Agent
Support): the agent presents the OBO/RAR token as `X-Vault-Token` and Vault's
OAuth Resource Server makes the authoritative decision, enforcing

    permitted = subject baseline  ∩  agent ceiling  ∩  RAR

On allow, Vault returns REAL data: dynamic PostgreSQL credentials from the
database secrets engine, or a KV secret. The three-gate breakdown shown to the
GUI is an *explanation* of Vault's verdict (see authz.py), not the decision.
"""
from __future__ import annotations

import time
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import audit, authz, config, idp, jwt_utils, token_exchange
from .vault_client import VaultClient, VaultError

router = APIRouter(tags=["session"])

SESSIONS: dict[str, "Session"] = {}
MAX_SESSIONS = 50
SESSION_TTL_SECONDS = 1800


class StartRequest(BaseModel):
    mode: str = "obo"                 # "obo" | "direct"
    path: str
    human: str | None = None          # required for obo
    rar: list[str] | None = None      # RAR paths; default [path]
    operation: str = "read"


def _resource(path: str) -> dict:
    return config.RESOURCES.get(path, {"kind": "kv" if path.startswith("secret/") else "unknown",
                                        "label": path})


def _plan(mode: str, human: str | None, agent: str) -> list[dict]:
    if mode == "obo":
        return [
            {"id": "human_auth", "name": f"IdP: ユーザートークン発行 ({human})",
             "edge": {"from": "human", "to": "authz", "token": "user"}},
            {"id": "agent_request", "name": "Agent: 委任要求 + RAR (Token Exchange 開始)",
             "edge": {"from": "agent", "to": "authz", "token": "agent"}},
            {"id": "consent", "name": f"人間の同意 ({human} が CIBA 承認)",
             "edge": {"from": "human", "to": "authz", "token": None}},
            {"id": "mint_obo", "name": "AS: OBO/RAR トークン発行 (RFC 8693 + 9396)",
             "edge": {"from": "authz", "to": "agent", "token": "obo"}},
            {"id": "present", "name": "Agent → Vault: OBO/RAR を X-Vault-Token で提示",
             "edge": {"from": "agent", "to": "vault", "token": "obo"}},
            {"id": "vault_decide", "name": "Vault OAuth RS: subject ∩ ceiling ∩ RAR を評価",
             "edge": {"from": "vault", "to": "vault", "token": None}},
            {"id": "issue", "name": "発行 / 拒否 (200: 実データ / 403)",
             "edge": {"from": "vault", "to": "resource", "token": None}},
        ]
    return [
        {"id": "agent_auth", "name": f"IdP: Agentトークン発行 ({agent})",
         "edge": {"from": "agent", "to": "authz", "token": "agent"}},
        {"id": "mint_direct", "name": "AS: 直接トークン発行 (sub=agent, act 無し, aud=vault)",
         "edge": {"from": "authz", "to": "agent", "token": "direct"}},
        {"id": "present", "name": "Agent → Vault: トークンを X-Vault-Token で提示 (act 無し)",
         "edge": {"from": "agent", "to": "vault", "token": "direct"}},
        {"id": "vault_decide", "name": "Vault OAuth RS: agent baseline を評価",
         "edge": {"from": "vault", "to": "vault", "token": None}},
        {"id": "issue", "name": "発行 / 拒否",
         "edge": {"from": "vault", "to": "resource", "token": None}},
    ]


class Session:
    def __init__(self, req: StartRequest):
        self.id = uuid.uuid4().hex[:12]
        self.mode = req.mode
        self.human = req.human
        self.agent = config.AGENT_ID
        self.path = req.path
        self.operation = req.operation
        self.rar_paths = req.rar if req.rar is not None else [req.path]
        self.authorization_details = authz.build_rar(self.rar_paths, req.operation)
        self.plan = _plan(req.mode, req.human, self.agent)
        self.cursor = 0
        self.state: dict = {}
        self.gates: dict = {"subject": None, "ceiling": None, "rar": None}
        self.obo_claims: dict | None = None
        self.native: dict | None = None
        self.evaluation: dict | None = None
        self.decision: str | None = None
        self.reason: str | None = None
        self.result: dict = {"kind": None, "db_creds": None, "secret": None}
        self.vault_trace: list[dict] = []
        self.results: list[dict] = []
        self.audit_baseline = audit.current_offset()
        self.created = time.time()

    def _vault(self, fn):
        """Run fn(vc), append its trace, return (fn_result, last_call)."""
        vc = VaultClient()
        try:
            out = fn(vc)
            call = vc.trace[-1] if vc.trace else None
            self.vault_trace.extend(vc.trace)
            return out, call
        finally:
            vc.close()

    # -- step execution ------------------------------------------------------
    def step(self) -> dict:
        if self.cursor >= len(self.plan):
            raise HTTPException(status_code=400, detail="session already complete")
        spec = self.plan[self.cursor]
        res: dict = {
            "index": self.cursor, "id": spec["id"], "name": spec["name"],
            "status": "ok", "detail": "", "jwt": None, "jwt_label": None,
            "decoded": None, "vault_call": None, "data": {},
            "edge": dict(spec["edge"]),
        }
        try:
            self._dispatch(spec["id"], res)
        except (VaultError, ValueError) as exc:
            res["status"] = "fail"
            res["detail"] = str(exc)
            if self.decision is None:
                self.decision, self.reason = "error", str(exc)
        self.cursor += 1
        res["done"] = self.cursor >= len(self.plan)
        self.results.append(res)
        return res

    def _dispatch(self, sid: str, res: dict) -> None:
        if sid == "human_auth":
            tok, dec = idp.build_access_token(self.human)
            self.state["human_jwt"] = tok
            res.update(jwt=tok, decoded=dec, jwt_label=f"ユーザー アクセストークン ({self.human})",
                       detail=f"sub={dec['sub']}, kind=human, aud={dec['aud']}")

        elif sid in ("agent_request", "agent_auth"):
            tok, dec = idp.build_access_token(self.agent)
            self.state["agent_jwt"] = tok
            detail = f"sub={dec['sub']}, kind=agent"
            if sid == "agent_request":
                detail += f" / RAR 要求: {self.rar_paths}"
            res.update(jwt=tok, decoded=dec, jwt_label=f"Agent アクセストークン ({self.agent})",
                       detail=detail, data={"requested_rar": self.authorization_details})

        elif sid == "consent":
            res.update(detail=f"{self.human} が {self.agent} の代理実行に同意（CIBA 風）。RAR: {self.rar_paths}")

        elif sid == "mint_obo":
            obo, claims, _s, _a = token_exchange.issue_obo(
                self.state["human_jwt"], self.state["agent_jwt"], self.authorization_details)
            self.state["vault_jwt"] = obo
            self.state["vault_jwt_decoded"] = claims
            self.obo_claims = claims
            res.update(jwt=obo, decoded=claims,
                       jwt_label="OBO/RAR トークン (sub=human, act.sub=agent, authorization_details)",
                       detail=f"sub={claims['sub']} / act.sub={claims['act']['sub']} / "
                              f"RAR {len(self.authorization_details)}件 / aud=vault")

        elif sid == "mint_direct":
            direct, claims, _a = token_exchange.issue_direct(
                self.state["agent_jwt"], self.authorization_details)
            self.state["vault_jwt"] = direct
            self.state["vault_jwt_decoded"] = claims
            self.obo_claims = claims
            res.update(jwt=direct, decoded=claims,
                       jwt_label="直接フロー トークン (sub=agent, act 無し, aud=vault)",
                       detail=f"sub={claims['sub']} / act なし / aud=vault")

        elif sid == "present":
            self._present(res)

        elif sid == "vault_decide":
            self._decide(res)

        elif sid == "issue":
            self._issue(res)

        else:  # pragma: no cover
            raise ValueError(f"unknown step '{sid}'")

    def _present(self, res: dict) -> None:
        token = self.state["vault_jwt"]
        decoded = self.state.get("vault_jwt_decoded")
        (status, body), call = self._vault(
            lambda vc: vc.present(token, self.path,
                                  step=f"Agent → Vault OAuth RS: {self.path} に提示 (X-Vault-Token)"))
        self.state["native_status"] = status
        self.state["native_body"] = body
        self.native = {"status": status, "ok": status == 200, "path": self.path}
        label = ("OBO/RAR トークンを Vault へ提示" if self.mode == "obo"
                 else "直接トークンを Vault へ提示")
        res.update(jwt=token, decoded=decoded, jwt_label=label, vault_call=call,
                   status=("ok" if status == 200 else "fail"),
                   data={"native_status": status},
                   detail=f"Vault OAuth Resource Server 応答: HTTP {status}")

    def _decide(self, res: dict) -> None:
        if self.mode == "obo":
            evaluation, call = self._vault(lambda vc: authz.explain_obo(
                vc, self.human, self.agent, self.path, self.operation, self.authorization_details))
        else:
            evaluation, call = self._vault(lambda vc: authz.explain_direct(
                vc, self.agent, self.path, self.operation))
        native = self.native or {"status": None, "ok": False}
        native_allow = bool(native["ok"])
        self.gates = evaluation["gates"]
        self.decision = "allow" if native_allow else "deny"
        self.reason = authz.reason_for(native_allow, evaluation, self.path, self.operation,
                                       self.human, self.agent, self.mode, native["status"])
        self.evaluation = {**evaluation, "native_status": native["status"],
                           "native_decision": self.decision,
                           "consistent": evaluation["permitted"] == native_allow}
        res.update(vault_call=call, data=self.evaluation, detail=self.reason,
                   status=("ok" if native_allow else "fail"))

    def _issue(self, res: dict) -> None:
        native = self.native or {"status": None}
        if self.decision != "allow":
            res.update(status="fail",
                       detail=f"拒否: Vault は HTTP {native['status']} を返し、"
                              f"資格情報 / シークレットは発行されません")
            res["edge"] = {"from": "vault", "to": "agent", "token": None}
            return
        body = self.state.get("native_body") or {}
        if config.is_db_path(self.path):
            data = body.get("data", {})
            dc = {
                "username": data.get("username"),
                "password": data.get("password"),
                "lease_id": body.get("lease_id"),
                "lease_duration": body.get("lease_duration"),
                "renewable": body.get("renewable"),
                "role": self.path.split("/")[-1],
                "engine": "database (postgresql-database-plugin)",
            }
            self.result = {"kind": "db", "db_creds": dc, "secret": None}
            res.update(data={"db_creds": dc},
                       detail=f"動的DB資格情報を発行: user={dc['username']} "
                              f"lease={dc['lease_duration']}s (PostgreSQL)")
            res["edge"] = {"from": "vault", "to": "db", "token": None}
        else:
            secret = (body.get("data") or {}).get("data")
            self.result = {"kind": "kv", "db_creds": None, "secret": secret}
            res.update(data={"secret": secret}, detail=f"KV シークレットを読取: {self.path}")
            res["edge"] = {"from": "vault", "to": "kv", "token": None}

    def summary(self) -> dict:
        return {
            "session_id": self.id, "mode": self.mode, "operation": self.operation,
            "path": self.path, "resource": _resource(self.path),
            "human": self.human, "agent": self.agent,
            "rar_paths": self.rar_paths,
            "obo": self.obo_claims, "native": self.native, "evaluation": self.evaluation,
            "decision": self.decision, "reason": self.reason, "result": self.result,
            "vault_trace": self.vault_trace,
            "cursor": self.cursor, "total": len(self.plan),
            "done": self.cursor >= len(self.plan),
        }


def _prune() -> None:
    now = time.time()
    for sid in [s for s, v in SESSIONS.items() if now - v.created > SESSION_TTL_SECONDS]:
        SESSIONS.pop(sid, None)
    if len(SESSIONS) > MAX_SESSIONS:
        for sid, _ in sorted(SESSIONS.items(), key=lambda kv: kv[1].created)[: len(SESSIONS) - MAX_SESSIONS]:
            SESSIONS.pop(sid, None)


def _get(sid: str) -> Session:
    s = SESSIONS.get(sid)
    if s is None:
        raise HTTPException(status_code=404, detail=f"session '{sid}' not found")
    return s


@router.post("/broker/session/start")
def start(req: StartRequest) -> dict:
    if req.mode not in ("obo", "direct"):
        raise HTTPException(status_code=400, detail="mode must be 'obo' or 'direct'")
    if req.mode == "obo" and not req.human:
        raise HTTPException(status_code=400, detail="human is required for obo mode")
    if req.human is not None and req.human not in config.IDENTITIES:
        raise HTTPException(status_code=400, detail=f"unknown human '{req.human}'")
    _prune()
    s = Session(req)
    SESSIONS[s.id] = s
    return {
        "session_id": s.id, "mode": s.mode,
        "plan": s.plan, "total": len(s.plan),
        "audit_baseline": s.audit_baseline, "summary": s.summary(),
    }


@router.post("/broker/session/{sid}/step")
def step(sid: str) -> dict:
    s = _get(sid)
    result = s.step()
    return {"step": result, "summary": s.summary()}


@router.post("/broker/session/{sid}/run-remaining")
def run_remaining(sid: str) -> dict:
    s = _get(sid)
    steps = []
    while s.cursor < len(s.plan):
        steps.append(s.step())
    return {"steps": steps, "summary": s.summary()}


@router.get("/broker/session/{sid}")
def get_session(sid: str) -> dict:
    return _get(sid).summary()


@router.delete("/broker/session/{sid}")
def delete_session(sid: str) -> dict:
    SESSIONS.pop(sid, None)
    return {"deleted": True}
