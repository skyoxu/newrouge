"""Entrypoint parity runtime task decisions."""

from __future__ import annotations

from typing import Any
import _b_route_entrypoint_parity_runtime_gate_response as _runtime_gate_response


def _evaluate_runtime_task_selection(_owner, root_path, parsed_tids, mode, consumer, has_b_markers, started):
    per_task: list[dict[str, Any]] = []
    gated_ids: list[int] = []
    union_scopes: set[str] = set()
    for tid in parsed_tids:
        decision = _owner._evaluate_unified_live_decision(
            root_path,
            tid,
            operation="implement",
            consumer=consumer,
            enforce_durable_stop_loss=False,
        )
        per_task.append(
            {
                "task_id": tid,
                "ok": decision["ok"],
                "route": decision["route"],
                "reason_code": decision["public_reason_code"],
                "blocked_by": decision["blocked_by"],
                "return_stage": decision["return_stage"],
                "applicable_set_digest": decision["applicable_set_digest"],
                "input_set_digest": decision["input_set_digest"],
                "scope_ids": decision["scope_ids"],
                "readiness_invalidated": decision["readiness_invalidated"],
            }
        )
        if not decision["ok"]:
            return _runtime_gate_response._reject_runtime_task_decision(_owner, tid, decision, mode, gated_ids, union_scopes, per_task, started)
        if decision["route"] in ("B", "A"):
            gated_ids.append(tid)
            union_scopes.update(decision["scope_ids"])
    return _runtime_gate_response._admit_runtime_task_selection(_owner, per_task, gated_ids, has_b_markers, union_scopes, mode, started)
