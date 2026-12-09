"""Planning page planner run progress."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_planning_page_planner_run_revocations as _planner_run_revocations


def _budget(_owner, state: dict[str, Any]) -> dict[str, Any]:
    raw_budget = state.get("request_budget")
    runtime = state.get("planning_runtime") if isinstance(state.get("planning_runtime"), dict) else {}
    runtime_limits = runtime.get("limits") if isinstance(runtime.get("limits"), dict) else {}
    mvg_section = state.get("mvg") if isinstance(state.get("mvg"), dict) else {}
    selection = state.get("capability_selection") if isinstance(state.get("capability_selection"), dict) else {}
    legacy_budget = state.get("budget") if isinstance(state.get("budget"), dict) else {}
    limit_candidates = [
        raw_budget.get("limit") if isinstance(raw_budget, dict) else raw_budget,
        state.get("request_limit"),
        state.get("mvg.run_invocation_limit"),
        mvg_section.get("run_invocation_limit"),
        runtime_limits.get("request_limit"),
        runtime.get("request_limit"),
        legacy_budget.get("request_limit"),
        legacy_budget.get("max_requests"),
    ]
    limit = next((v for v in limit_candidates if type(v) is int), None)
    used_candidates = [
        state.get("dispatches_used"),
        selection.get("total_invocations"),
        state.get("total_invocations"),
        state.get("lineage_calls"),
        raw_budget.get("used") if isinstance(raw_budget, dict) else None,
        raw_budget.get("observed") if isinstance(raw_budget, dict) else None,
        runtime.get("dispatches_used"),
        runtime.get("total_invocations"),
        legacy_budget.get("used"),
    ]
    used = next((v for v in used_candidates if type(v) is int), None)
    reserved = raw_budget.get("reserved") if isinstance(raw_budget, dict) and type(raw_budget.get("reserved")) is int else None
    repairs = state.get("repair_attempts")
    repair_count = len(repairs) if isinstance(repairs, (list, dict)) else repairs if type(repairs) is int else 0
    candidates = state.get("candidate_attempts")
    exhausted = (state.get("request_budget_exhausted") is True
                 or selection.get("request_budget_exhausted") is True
                 or runtime.get("request_budget_exhausted") is True
                 or state.get("selection_block_reason") == _owner.BUDGET_BLOCK_REASON
                 or selection.get("block_reason") == _owner.BUDGET_BLOCK_REASON
                 or state.get("phase") == _owner.BUDGET_BLOCK_REASON
                 or (limit is not None and used is not None and used >= limit))
    return {"request_budget": raw_budget, "request_limit": limit, "dispatches_used": used, "reserved": reserved,
            "repair_attempts": repair_count,
            "candidate_attempts": len(candidates) if isinstance(candidates, (dict, list)) else 0,
            "legacy_budget": legacy_budget or None,
            "budget_exhausted": bool(exhausted), "budget_is_billing": False}


def _match_reopen_marker(_owner, state: dict[str, Any], reopen_markers: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(reopen_markers, dict):
        return None
    if reopen_markers.get("global"):
        return reopen_markers["global"][0]
    if reopen_markers.get("damaged"):
        damaged = reopen_markers["damaged"][0]
        return {"path": damaged.get("path"), "resume_ref": damaged.get("path"), "reason_code": "conflict",
                "status": "damaged", "diagnostic": damaged.get("diagnostic")}
    runtime = state.get("planning_runtime") if isinstance(state.get("planning_runtime"), dict) else {}
    contract = state.get("contract") if isinstance(state.get("contract"), dict) else {}
    contract_scope = contract.get("scope") if isinstance(contract.get("scope"), dict) else {}
    scope_ids = [v for v in (state.get("scope_id"), runtime.get("scope_id"), contract_scope.get("scope_id"))
                 if type(v) is str and v]
    for sid in scope_ids:
        matches = (reopen_markers.get("scopes") or {}).get(sid)
        if matches:
            return matches[0]
    plan_ids = [v for v in (state.get("plan_id"), runtime.get("plan_id")) if type(v) is str and v]
    for pid in plan_ids:
        matches = (reopen_markers.get("plans") or {}).get(pid)
        if matches:
            return matches[0]
    task_ids: list[str] = []
    if state.get("task_id") is not None and type(state.get("task_id")) is not bool:
        task_ids.append(str(state["task_id"]))
    if isinstance(state.get("task_ids"), list):
        task_ids.extend(str(t) for t in state["task_ids"] if t is not None and type(t) is not bool)
    for tid in task_ids:
        matches = (reopen_markers.get("tasks") or {}).get(tid)
        if matches:
            return matches[0]
    return None


def _run_record(
    _owner, root: Path, family: str, run_id: str, registry_value: dict[str, Any] | None,
    registry_problem: dict[str, Any] | None, *, archived_tids: set[str] | None,
    reopen_markers: dict[str, Any] | None,
) -> dict[str, Any] | None:
    rel = f"logs/ci/{family}/{run_id}/run.json"
    state, problem = _owner._read_json(root, rel)
    if problem is not None:
        return {"kind": "planner_run", "family": family, "run_id": run_id, "original_locator": rel,
                "resume_ref": rel, "recoverable": False, "revoked": False, "budget_exhausted": False,
                "status": "corrupt", "diagnostic": problem}
    if not isinstance(state, dict):
        return None
    selection = state.get("capability_selection") if isinstance(state.get("capability_selection"), dict) else {}
    selected = selection.get("selected") if isinstance(selection.get("selected"), list) else []
    generated = (selection.get("generated") if isinstance(selection.get("generated"), list)
                 else state.get("generated") if isinstance(state.get("generated"), list) else [])
    completed_count = len(selected) if selected else len(generated)
    order = (selection.get("order") if isinstance(selection.get("order"), list)
             else state.get("order") if isinstance(state.get("order"), list) else None)
    scopes = selection.get("scopes") if isinstance(selection.get("scopes"), list) else None
    total = (selection.get("total") if type(selection.get("total")) is int
             else len(order) if order is not None
             else len(scopes) if scopes is not None else None)
    reasons, diagnostic = _planner_run_revocations._classify_revoked_planner_run(_owner,
        root, family, run_id, rel, state, selected, generated, registry_value, registry_problem, archived_tids, reopen_markers,
    )
    budget = _owner._budget(state)
    phase = str(state.get("phase") or state.get("status") or "").strip().lower()
    selection_status = str(state.get("selection_status") or selection.get("status") or "").strip().lower() or None
    complete = (selection_status == "selected" and (total is None or completed_count >= total)) or phase in _owner._TERMINAL_RUN_PHASES
    terminal = (state.get("terminal") is True or selection.get("terminal") is True
                or selection_status in ("selected", "blocked") or phase in _owner._TERMINAL_RUN_PHASES)
    candidates = []
    attempts = state.get("candidate_attempts")
    if isinstance(attempts, dict):
        for key, row in list(attempts.items())[:100]:
            final = isinstance(row, dict) and bool(row.get("final_meta"))
            candidates.append({"candidate_id": str(key), "run_id": run_id, "family": family,
                               "status": "candidate_uncommitted" if final else "candidate_in_progress",
                               "adopted": False, "planning_complete": False, "original_locator": rel})
    if budget["budget_exhausted"] and diagnostic is None:
        diagnostic = _owner._diag(_owner.codec.ReasonCode.BUDGET_EXHAUSTED, _owner.codec.Stage.TARGET, run_id,
                           "remaining planner request budget", {"selection_block_reason":
                                                                state.get("selection_block_reason"),
                                                                "dispatches_used": budget["dispatches_used"],
                                                                "request_limit": budget["request_limit"]}, rel)
    revoked_flag = bool(reasons)
    partial_flag = bool((completed_count > 0 and not complete)
                        or (not complete and not terminal and (total is None or completed_count < total)))
    return {"kind": "planner_run", "family": family, "run_id": run_id, "input_stage": state.get("input_stage"),
            "phase": phase or None, "selection_status": selection_status, "terminal": bool(terminal),
            "complete": bool(complete), "selected": completed_count, "total": total,
            "partial_planning": partial_flag,
            "planning_complete": False, "runtime_verified": False, "candidates": candidates, "budget": budget,
            "revoked": revoked_flag, "revocation_reasons": reasons,
            "budget_exhausted": budget["budget_exhausted"],
            "recoverable": not revoked_flag and not budget["budget_exhausted"] and not terminal,
            "original_locator": rel, "resume_ref": rel, "diagnostic": diagnostic}
