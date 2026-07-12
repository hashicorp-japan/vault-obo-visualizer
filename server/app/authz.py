"""Explanatory authorization analysis for the OBO/RAR model.

    permitted = subject baseline  ∩  agent ceiling  ∩  RAR

IMPORTANT: with Vault Enterprise 2.0.3 Native AI Agent Support, the *authoritative*
decision is made by Vault itself: the agent presents the OBO/RAR token as
`X-Vault-Token` and Vault's OAuth Resource Server resolves the identity, looks up
the Agent Registry ceiling, and enforces `subject ∩ ceiling ∩ RAR` per request
(see `vault_client.present`).

The helpers here do NOT make that decision. They produce an *explanation* — a
gate-by-gate breakdown of why Vault allowed or denied — by inspecting each layer
independently:

- subject baseline / agent ceiling: minted a short-lived policy-scoped token and
  asked `sys/capabilities-self` what that single policy grants on the path.
- RAR (authorization_details, RFC 9396): a claim inside the presented token.

The intersection of these layers matches Vault's native verdict for every demo
scenario; the breakdown is shown alongside the native result so the audience can
see *which* layer was decisive.
"""
from __future__ import annotations

from . import config
from .vault_client import VaultClient


def build_rar(paths: list[str], capability: str = "read") -> list[dict]:
    """Build RFC 9396 authorization_details for the given Vault paths."""
    return [
        {"type": config.RAR_TYPE, "path": p, "capabilities": [capability]}
        for p in paths
    ]


def rar_allows(authorization_details: list[dict] | None, path: str, capability: str = "read") -> bool:
    for ad in authorization_details or []:
        if ad.get("path") == path and capability in (ad.get("capabilities") or []):
            return True
    return False


def policy_permits(
    vc: VaultClient, policy: str, path: str, operation: str = "read", step: str | None = None
) -> tuple[bool, list[str]]:
    """Ask Vault what a single `policy` grants on `path` (via capabilities-self)."""
    auth = vc.token_create(
        policies=[policy],
        ttl=config.POLICY_TOKEN_TTL,
        display_name=f"explain-{policy}",
        step=step or f"解説: policy={policy} のトークンを発行",
    )
    caps = vc.capabilities_self(
        auth["client_token"], path, step=f"解説: capabilities-self [{policy}] {path}"
    )
    return (operation in caps), caps


def subject_gate(vc: VaultClient, human: str, path: str, operation: str = "read") -> dict:
    policy = config.baseline_policy(human)
    ok, caps = policy_permits(vc, policy, path, operation)
    return {"kind": "subject-baseline", "principal": human, "policy": policy,
            "capabilities": caps, "authorized": ok}


def ceiling_gate(vc: VaultClient, agent: str, path: str, operation: str = "read") -> dict:
    policy = config.ceiling_policy(agent)
    ok, caps = policy_permits(vc, policy, path, operation)
    return {"kind": "agent-ceiling", "principal": agent, "policy": policy,
            "capabilities": caps, "authorized": ok}


def rar_gate(authorization_details: list[dict] | None, path: str, operation: str = "read") -> dict:
    ok = rar_allows(authorization_details, path, operation)
    return {"kind": "rar", "authorization_details": authorization_details or [], "authorized": ok}


def explain_obo(vc: VaultClient, human: str, agent: str, path: str, operation: str,
                authorization_details: list[dict] | None) -> dict:
    """Explanatory gate breakdown for the OBO flow (not the authoritative decision)."""
    subject = subject_gate(vc, human, path, operation)
    ceiling = ceiling_gate(vc, agent, path, operation)
    rar = rar_gate(authorization_details, path, operation)
    permitted = subject["authorized"] and ceiling["authorized"] and rar["authorized"]
    return {
        "mode": "obo", "target_path": path,
        "gates": {"subject": subject, "ceiling": ceiling, "rar": rar},
        "permitted": permitted,
    }


def explain_direct(vc: VaultClient, agent: str, path: str, operation: str) -> dict:
    """Explanatory breakdown for the direct flow: the agent carries no baseline."""
    ok, caps = policy_permits(vc, "default", path, operation,
                              step=f"解説: {agent} の baseline(default のみ) を確認")
    subject = {"kind": "agent-baseline", "principal": agent, "policy": "(baseline なし / default)",
               "capabilities": caps, "authorized": ok}
    return {
        "mode": "direct", "target_path": path,
        "gates": {"subject": subject, "ceiling": None, "rar": None},
        "permitted": ok,
    }


def reason_for(native_allow: bool, evaluation: dict, path: str, operation: str,
               human: str | None, agent: str, mode: str, native_status: int) -> str:
    """Human-readable reason that pairs Vault's native verdict with the decisive gate(s)."""
    gates = evaluation["gates"]
    if mode == "obo":
        s, c, r = gates["subject"], gates["ceiling"], gates["rar"]
        if native_allow:
            return (f"Vault(OAuth RS) が許可 (200): subject({human}) ∩ agent ceiling({agent}) ∩ RAR を"
                    f"すべて満たす → {path} を {operation}")
        failed = []
        if not s["authorized"]:
            failed.append(f"subject baseline({human}) に権限なし")
        if not c["authorized"]:
            failed.append(f"outside the agent ceiling ({agent})")
        if not r["authorized"]:
            failed.append("outside the request RAR")
        tail = " / ".join(failed) if failed else "権限の交差が空"
        return f"Vault(OAuth RS) が拒否 ({native_status}): {tail}"
    # direct
    if native_allow:
        return f"許可 (200): {agent} が単独で {path} を {operation} 可"
    return (f"Vault(OAuth RS) が拒否 ({native_status}): {agent} は baseline を持たない"
            f"（直接フローでは権限なし。OBO で人間の代理が必要）")
