"""Observability planning reservations."""

from __future__ import annotations

from typing import Any


def _observe_run_reservations(_owner, agg, run_data, run_rel, run_sha, run_id, _resolve_or_register_key, reservations_by_key):
    reserved_budget_ceiling: int | None = None
    logical_reserved_count = 0

    if isinstance(run_data, dict):
        agg.ingest_payload_diagnostics(run_data, rel=run_rel, sha=run_sha, entity=run_id)
        agg.inspect_quality_floor(run_data, rel=run_rel, sha=run_sha, entity=run_id)
        agg.record_model_estimates(run_data)

        sel = run_data.get("capability_selection") if isinstance(run_data.get("capability_selection"), dict) else {}
        for budget_key in ("mvg.run_invocation_limit", "run_invocation_limit", "request_budget", "logical_reserved_calls"):
            val = _owner._positive_or_zero_int(run_data.get(budget_key))
            if val is not None:
                reserved_budget_ceiling = max(reserved_budget_ceiling or 0, val)
        sel_inv = _owner._positive_or_zero_int(sel.get("total_invocations"))
        if sel_inv is not None:
            logical_reserved_count = max(logical_reserved_count, sel_inv)
        lrc = _owner._positive_or_zero_int(run_data.get("logical_reserved_calls"))
        if lrc is not None:
            logical_reserved_count = max(logical_reserved_count, lrc)

        # Real 3B coordinator capability_selection.calls + legacy reservation arrays.
        coord_rows: list[Any] = []
        if isinstance(sel.get("calls"), list):
            coord_rows.extend(sel["calls"])
        for list_key in ("reservations", "candidate_attempts", "reserved_dispatches"):
            rows = run_data.get(list_key)
            if isinstance(rows, list):
                coord_rows.extend(rows)

        for idx, row in enumerate(coord_rows, start=1):
            if not isinstance(row, dict):
                continue
            num = _owner._first_nonneg_int(row.get("number"), row.get("dispatch_number"))
            dkey = _resolve_or_register_key(
                reservation_id=row.get("reservation_id"),
                request_identity=row.get("request_identity"),
                dispatch_id=row.get("dispatch_id"),
                number=num if num is not None else idx,
            )
            if dkey is not None:
                reservations_by_key[dkey] = row

        # Extract Class 1 (Story 2.9) planning adoption items from selected checkpoints.
        for step in sel.get("selected", []) if isinstance(sel.get("selected"), list) else []:
            if not isinstance(step, dict) or step.get("kind") != "adoption":
                continue
            adopt = step.get("adoption") if isinstance(step.get("adoption"), dict) else {}
            # Cross-class guard: planning adoption must never claim runtime build/test or apply journal reuse.
            claimed_cls = str(adopt.get("reuse_class") or "").strip().lower()
            if claimed_cls in ("runtime_build_and_test_reuse", "apply_idempotent_noop"):
                agg.has_hard_conflict = True
                agg.add_diagnostic(_owner._make_diag(
                    _owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, run_id,
                    "planning_adoption_reuse class only", claimed_cls, run_rel,
                    original_locator=_owner._locator(run_rel, run_sha), explicit_category="conflict",
                ))
                continue
            agg.add_planning_adoption_record({
                "reuse_class": "planning_adoption_reuse",
                "source_run_id": adopt.get("source_run_id"),
                "source_transaction_id": adopt.get("source_transaction_id"),
                "target_run_id": run_id,
                "capability_id": adopt.get("capability_id") or (step.get("record") or {}).get("capability_id"),
                "decision": "adopted",
                "reason": adopt.get("reason") or "committed_capability_checkpoint_adopted",
                "original_locator": _owner._locator(run_rel, run_sha),
            })
    return reserved_budget_ceiling, logical_reserved_count
