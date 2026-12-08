"""Entrypoint parity shared scope gate."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_entrypoint_parity_shared_scope_inputs as _shared_scope_inputs
import _b_route_entrypoint_parity_shared_scope_report as _shared_scope_report


def _check_live_shared_scope_union(_owner, root_path, tid, operation, fast_plan_ids):
    gate_res = _owner.ch6_gate.evaluate_chapter6_gate(
        root_path,
        tid,
        operation=operation,
        consumer="win_concurrency_check",
        lock_mode="none",
    )
    plan_ids = sorted(
        {
            str(ref.get("entity_id"))
            for ref in (gate_res.get("plan_refs") or [])
            if isinstance(ref, dict) and ref.get("entity_id")
        }
        or set(fast_plan_ids)
    )
    expected_scopes = sorted(
        set(_owner.op_scope.resource_scopes(plan_ids=plan_ids, task_ids=[tid]))
        | set(gate_res.get("scope_ids") or [])
    )
    if not gate_res.get("ok"):
        return None, {
            "schema_version": _owner.WIN_CONCURRENCY_SCHEMA,
            "ok": False,
            "task_id": tid,
            "plan_ids": plan_ids,
            "expected_union_scope_ids": expected_scopes,
            "locked_scope_ids": [],
            "union_scope_fully_locked": False,
            "marker_deletion_bypass_blocked": True,
            "unresolved_pending": [],
            "reason_code": str(gate_res.get("reason_code") or _owner.codec.ReasonCode.CONFLICT.value),
            "return_stage": gate_res.get("return_stage") or "5",
            "diagnostics": list(gate_res.get("diagnostics") or []),
            **_owner.INVARIANT_FLAGS,
        }
    return (gate_res, plan_ids, expected_scopes), None


def _read_inherited_shared_scope_ids(_owner, root_path, tid, plan_ids, expected_scopes):
    inherited_scopes: set[str] = set()
    env_p = _owner.os.environ.get(_owner.ch6_gate.ENV_LEASE_PATH)
    env_s = _owner.os.environ.get(_owner.ch6_gate.ENV_LEASE_SECRET)
    if env_p is not None or env_s is not None:
        try:
            rec = _owner.ch6_gate._verify_inherited_lease_receipt(root_path, tid, str(env_p or ""), str(env_s or ""))
            inherited_scopes = set(rec.get("scope_ids") or [])
        except _owner.codec.CodecError as err:
            d = err.diagnostic.to_dict()
            return None, {
                "schema_version": _owner.WIN_CONCURRENCY_SCHEMA,
                "ok": False,
                "task_id": tid,
                "plan_ids": plan_ids,
                "expected_union_scope_ids": expected_scopes,
                "locked_scope_ids": [],
                "union_scope_fully_locked": False,
                "marker_deletion_bypass_blocked": True,
                "unresolved_pending": [],
                "reason_code": d["reason_code"],
                "return_stage": "5",
                "diagnostics": [d],
                **_owner.INVARIANT_FLAGS,
            }
    return inherited_scopes, None


def verify_shared_task_union_scope_and_pending_guard(
    _owner,
    root: Path | str,
    *,
    task_id: Any,
    operation: str | None,
) -> dict[str, Any]:
    """Read-only zero-write verifier that shared Task covers union scope_ids and blocks on unresolved pending/contention."""
    root_path = _owner.task_resolver._validate_root(Path(root))
    tid = _owner.ch6_gate.parse_strict_task_id(task_id)
    cand_scopes, fast_plan_ids, unresolved = _shared_scope_inputs._scan_shared_task_origins(_owner, root_path, tid, operation)
    if unresolved:
        return _shared_scope_inputs._reject_pending_shared_scopes(_owner, unresolved, tid, cand_scopes, fast_plan_ids)
    gate_facts, rejection = _check_live_shared_scope_union(_owner, root_path, tid, operation, fast_plan_ids)
    if rejection is not None:
        return rejection
    gate_res, plan_ids, expected_scopes = gate_facts

    locked = sorted(set(gate_res.get("scope_ids") or []))
    inherited_scopes, rejection = _read_inherited_shared_scope_ids(_owner, root_path, tid, plan_ids, expected_scopes)
    if rejection is not None:
        return rejection
    return _shared_scope_report._verify_shared_scope_lock_coverage(_owner, root_path, tid, expected_scopes, locked, inherited_scopes, plan_ids, gate_res)
