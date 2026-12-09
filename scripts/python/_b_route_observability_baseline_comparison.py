"""Observability baseline comparison."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_observability_baseline_io as _baseline_io


def _baseline_denominator_mismatches(_owner, agg, bdata):
    if agg.filter_scope_id:
        cur_scope: str | None = agg.filter_scope_id
    elif agg.filter_flow_id:
        cur_scope = agg.filter_flow_id
    elif len(agg.observed_scope_ids) == 1:
        cur_scope = sorted(agg.observed_scope_ids)[0]
    elif len(agg.observed_scope_ids) == 0 and len(agg.observed_flow_ids) == 1:
        cur_scope = sorted(agg.observed_flow_ids)[0]
    else:
        cur_scope = None
    base_denom = bdata.get("denominator") if isinstance(bdata.get("denominator"), dict) else {}
    base_scope = bdata.get("scope_id") or bdata.get("flow_id") or base_denom.get("scope_or_flow_id")
    if isinstance(base_scope, str):
        base_scope = base_scope.strip() or None
    else:
        base_scope = None

    cur_obligations = sorted(agg.observed_obligation_ids)
    base_obligations_raw = (
        bdata.get("obligation_ids") if isinstance(bdata.get("obligation_ids"), list)
        else base_denom.get("obligation_ids")
    )
    base_obligations = (
        sorted(str(x).strip() for x in base_obligations_raw if isinstance(x, str) and x.strip())
        if isinstance(base_obligations_raw, list)
        else []
    )

    mismatches: list[str] = []
    if cur_scope is None:
        mismatches.append("current_missing_single_scope_or_flow")
    if base_scope is None:
        mismatches.append("baseline_missing_scope_or_flow")
    if cur_scope is not None and base_scope is not None and str(base_scope) != str(cur_scope):
        mismatches.append(f"scope_mismatch:{base_scope}!={cur_scope}")
    if not cur_obligations:
        mismatches.append("current_missing_obligation_denominator")
    if not base_obligations:
        mismatches.append("baseline_missing_obligation_denominator")
    if cur_obligations and base_obligations and base_obligations != cur_obligations:
        mismatches.append(f"obligation_denominator_mismatch:{len(base_obligations)}!={len(cur_obligations)}")
    return mismatches


def _baseline_factual_deltas(_owner, bdata, brel, bsha, current_active_elapsed, current_active_complete, current_dispatches):
    base_timing = bdata.get("timing_and_cost_summary") if isinstance(bdata.get("timing_and_cost_summary"), dict) else bdata
    base_active = _owner._finite_nonneg_float(base_timing.get("observed_active_elapsed_seconds"))
    base_complete = base_timing.get("overall_active_elapsed_complete") is True
    base_disp = _owner._positive_or_zero_int(base_timing.get("observed_actual_dispatches"))

    # Only compute numeric elapsed delta when BOTH current and baseline have overall_active_elapsed_complete == True!
    active_delta: float | str = (
        round(current_active_elapsed - base_active, 4)
        if (current_active_complete and base_complete and isinstance(current_active_elapsed, float) and base_active is not None)
        else "unknown"
    )
    disp_delta: int | str = (
        current_dispatches - base_disp
        if base_disp is not None
        else "unknown"
    )
    return {
        "available": True,
        "comparable": True,
        "status": "comparable_historical_reference",
        "reason": "same_denominator_historical_reference",
        "baseline_ref": _owner._locator(brel, bsha),
        "factual_deltas": {
            "observed_active_elapsed_seconds_delta": active_delta,
            "observed_actual_dispatches_delta": disp_delta,
            "baseline_observed_active_elapsed_seconds": base_active if base_active is not None else "unknown",
            "baseline_overall_active_elapsed_complete": base_complete,
            "baseline_observed_actual_dispatches": base_disp if base_disp is not None else "unknown",
        },
        "is_gate": False,
    }


def _evaluate_baseline(
    _owner,
    agg: _Aggregator,
    root: Path,
    baseline_ref: str | None,
    *,
    current_active_elapsed: float | str,
    current_active_complete: bool,
    current_dispatches: int,
) -> dict[str, Any]:
    if baseline_ref is None:
        agg.add_data_gap({
            "kind": "missing_baseline",
            "locator": None,
            "reason_code": _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD.value,
            "detail": "no_comparable_baseline_supplied",
        })
        return {
            "available": False,
            "comparable": False,
            "status": "unknown",
            "reason": "no_comparable_baseline_supplied",
            "baseline_ref": None,
            "factual_deltas": None,
            "is_gate": False,
        }

    candidate, rejection = _baseline_io._load_comparable_baseline_candidate(_owner, agg, root, baseline_ref)
    if rejection is not None:
        return rejection
    bdata, brel, bsha = candidate
    mismatches = _baseline_denominator_mismatches(_owner, agg, bdata)

    if mismatches:
        return {
            "available": True,
            "comparable": False,
            "status": "not_comparable",
            "reason": "baseline_denominator_mismatch",
            "mismatch_details": mismatches,
            "baseline_ref": _owner._locator(brel, bsha),
            "factual_deltas": None,
            "is_gate": False,
        }

    return _baseline_factual_deltas(_owner,
        bdata, brel, bsha, current_active_elapsed, current_active_complete, current_dispatches,
    )
