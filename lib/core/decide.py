"""连接方式决策：候选排序 → 否决过滤 → 推荐 + 备选。

与 rules/10-connection.md 的排序表一致。没有加权评分。
"""

from __future__ import annotations

from .checks import EvalResult, evaluate, load_class, required_context
from .schema import Interface

_ORDER = {
    ("detach", "medium"): ["machine_screw_insert", "machine_screw_nut", "dovetail"],
    ("detach", "heavy"): ["machine_screw_insert", "machine_screw_nut", "dovetail"],
    ("detach", "light"): ["magnet_pair", "snap_hook", "machine_screw_insert"],
    ("detach", "trivial"): ["snap_hook", "magnet_pair", "pin_socket"],
    ("fixed", "heavy"): ["machine_screw_insert", "self_tap", "adhesive"],
    ("fixed", "medium"): ["machine_screw_insert", "self_tap", "adhesive"],
    ("fixed", "light"): ["snap_hook", "self_tap", "adhesive"],
    ("fixed", "trivial"): ["snap_hook", "adhesive", "self_tap"],
}

LOCATE_ONLY = ["pin_socket", "lip_register", "dovetail"]
SEAL = ["lip_register", "machine_screw_insert", "machine_screw_nut"]
CONDUCT = ["machine_screw_insert", "machine_screw_nut"]


def candidate_order(iface: Interface) -> list[str]:
    roles = set(iface.role)
    if roles == {"locate"}:
        return list(LOCATE_ONLY)
    if "conduct" in roles:
        return list(CONDUCT)
    if "seal" in roles:
        return list(SEAL)
    detach = "detach" in roles
    lc = load_class(iface.load.n)
    key = ("detach" if detach else "fixed", lc if lc != "none" else "trivial")
    order = list(_ORDER.get(key, ["machine_screw_insert", "snap_hook", "magnet_pair"]))
    if detach and "machine_screw_insert" not in order:
        order.append("machine_screw_insert")
    return order


def _split_vetoes(ev: EvalResult) -> tuple[list[str], list[str]]:
    hard = [v.id for v in ev.vetoes if not v.id.startswith("missing_ctx_")]
    need = [v.id.removeprefix("missing_ctx_") for v in ev.vetoes if v.id.startswith("missing_ctx_")]
    return hard, need


def decide(iface: Interface, contexts: dict[str, dict] | None = None) -> dict:
    """对单条接口选型。

    contexts: {method: context}；缺省用 iface.context。
    返回：recommended / alternatives / blocked_by / needs_context / status。
    """
    order = candidate_order(iface)
    rows = []
    for method in order:
        probe = Interface(
            id=iface.id, parts=iface.parts, role=iface.role, load=iface.load,
            method=method, context=(contexts or {}).get(method, iface.context),
        )
        ev = evaluate(probe)
        hard, need = _split_vetoes(ev)
        rows.append({"method": method, "hard": hard, "needs": need, "eval": ev})

    ready = [r for r in rows if not r["hard"] and not r["needs"]]
    partial = [r for r in rows if not r["hard"] and r["needs"]]

    if ready:
        top = ready[0]
        ambiguous = iface.load.type == "none" and len(ready) > 1
        return {
            "status": "needs_human" if ambiguous else "decided",
            "recommended": top["method"],
            "alternatives": [r["method"] for r in ready[1:3]],
            "rows": rows,
            "reason": "无载荷信息，多个候选都能满足，需人裁决" if ambiguous else "首个通过全部否决项的候选",
        }
    if partial:
        top = partial[0]
        return {
            "status": "needs_context",
            "recommended": top["method"],
            "alternatives": [],
            "needs_context": top["needs"] or required_context(top["method"]),
            "rows": rows,
            "reason": "排序首位，但上下文不足，补齐后复算",
        }
    return {
        "status": "blocked",
        "recommended": None,
        "alternatives": [],
        "rows": rows,
        "reason": "所有候选都被否决：改布局/加壁厚/减载荷，或换职责",
    }