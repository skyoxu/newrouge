"""Knowledge projection projection conditions."""

from __future__ import annotations

from typing import Any


def _durable_signals(_owner, ctx: _Context, task_ids: list[str]) -> dict[str, dict[str, Any]]:
    signals: dict[str, dict[str, Any]] = {}
    if not task_ids:
        return signals
    try:
        from _b_route_chapter6_recovery import scan_durable_recovery_signals
    except Exception as exc:  # pragma: no cover - fail closed on unavailable recovery scanner
        ctx.issue("blocked", _owner.codec.ReasonCode.DEPENDENCY_UNAVAILABLE, _owner.codec.Stage.TARGET, "chapter6-recovery",
                  "durable Chapter 6 stop-loss scanner", type(exc).__name__, "logs/ci")
        return signals
    for tid in task_ids[:_owner.MAX_IMPACT_ROOTS]:
        try:
            scan = scan_durable_recovery_signals(ctx.root, tid)
        except Exception as exc:  # pragma: no cover - defensive read-only boundary
            ctx.issue("blocked", _owner.codec.ReasonCode.READ_ERROR, _owner.codec.Stage.TARGET, tid,
                      "readable durable Chapter 6 recovery signals", type(exc).__name__, "logs/ci",
                      subject={"kind": "task", "id": tid})
            continue
        if isinstance(scan, dict) and scan.get("has_active_stop_loss"):
            signals[tid] = {"path": scan.get("blocking_run_dir") or "logs/ci",
                            "status": str(scan.get("blocked_by") or "stop_loss"),
                            "resume_ref": scan.get("blocking_run_dir") or f"resume-task:{tid}",
                            "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
                            "blocking_reason": scan.get("blocking_reason")}
    return signals


def _apply_revocations(
    _owner, ctx: _Context, built: dict[str, Any], chain: dict[str, Any], reopen: dict[str, Any],
    durable: dict[str, dict[str, Any]], filter_task: str | None,
) -> list[dict[str, Any]]:
    revocations: list[dict[str, Any]] = []
    layers = built["layers"]
    governed_chain = chain["present"]

    def revoke(node: dict[str, Any], markers: list[dict[str, Any]], kind: str) -> None:
        first = markers[0]
        code = _owner.codec.ReasonCode(first.get("reason_code") or _owner.codec.ReasonCode.CONFLICT.value)
        entry = ctx.issue("revoked", code, _owner.codec.Stage.TARGET, node["id"],
                          "no active persistent reopen/stop-loss/epoch revocation",
                          [marker["status"] for marker in markers], first["path"],
                          resume_ref=str(first["resume_ref"]), blocking=False,
                          subject={"kind": kind, "id": node["id"]})
        node["planning_state"] = "revoked"
        node["revocation_markers"] = [marker["path"] for marker in markers]
        node["diagnostics"].append(entry["diagnostic"])
        revocations.append(entry)

    for node in layers["tasks"]:
        tid = node["id"]
        governed = node.get("governed") or tid == filter_task
        markers = list(reopen["tasks"].get(tid, []))
        if governed:
            markers += list(reopen["global"])
            for plan_id in node.get("plan_ids") or []:
                markers += reopen["plans"].get(plan_id, [])
            for scope_id in node.get("scope_ids") or []:
                markers += reopen["scopes"].get(scope_id, [])
        if tid in durable:
            markers.append(durable[tid])
        if markers:
            node["local_qualification"] = "revoked"
            revoke(node, markers, "task")
    for layer in ("requirements", "capabilities", "flows", "four_parts", "obligations", "sources"):
        for node in layers[layer]:
            plan_id = node.get("plan_id")
            if plan_id is None:
                continue
            markers = list(reopen["plans"].get(plan_id, []))
            scope_id = node.get("scope_id")
            if scope_id is not None:
                markers += reopen["scopes"].get(scope_id, [])
            if governed_chain:
                markers += reopen["global"]
            if markers:
                revoke(node, markers, node["kind"])
    for scope in chain["scopes"]:
        markers = list(reopen["scopes"].get(scope["scope_id"], []))
        for plan_id in scope.get("plan_ids") or []:
            markers += reopen["plans"].get(plan_id, [])
        if governed_chain:
            markers += reopen["global"]
        if markers:
            scope["status"] = "revoked"
            scope["revocation_markers"] = sorted({marker["path"] for marker in markers})
    return revocations
