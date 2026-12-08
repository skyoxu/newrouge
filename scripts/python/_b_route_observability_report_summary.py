"""Observability report summary."""

from __future__ import annotations

from typing import Any


def _summarize_observability_reuse(_owner, agg):
    reuse_breakdown = {
        "cross_class_proof_allowed": False,
        "original_timestamps_preserved": agg.original_timestamps_preserved,
        "planning_adoption_reuse": agg.planning_adoption_reuse,
        "apply_idempotent_noop": agg.apply_idempotent_noop,
        "runtime_build_and_test_reuse": agg.runtime_build_and_test_reuse,
        "counts": {
            "planning_adoption_reuse": len(agg.planning_adoption_reuse),
            "apply_idempotent_noop": len(agg.apply_idempotent_noop),
            "runtime_build_and_test_reuse": len(agg.runtime_build_and_test_reuse),
        },
    }
    return reuse_breakdown


def _summarize_observability_stop_loss(_owner, agg):
    no_progress_retries = agg.compute_no_progress_retries()
    stop_loss_signals = {
        "rerun_guard": agg.stop_loss["rerun_guard"],
        "llm_retry_stop_loss": agg.stop_loss["llm_retry_stop_loss"],
        "sc_test_retry_stop_loss": agg.stop_loss["sc_test_retry_stop_loss"],
        "waste_signals": agg.stop_loss["waste_signals"],
        "deterministic_stop_loss": agg.stop_loss["deterministic_stop_loss"],
        "no_progress_retries": no_progress_retries,
        "active_count": (
            len(agg.stop_loss["rerun_guard"])
            + len(agg.stop_loss["llm_retry_stop_loss"])
            + len(agg.stop_loss["sc_test_retry_stop_loss"])
            + len(agg.stop_loss["waste_signals"])
            + len(agg.stop_loss["deterministic_stop_loss"])
            + len(no_progress_retries)
        ),
    }
    return stop_loss_signals


def _determine_observability_status(_owner, agg):
    reg_kinds = {r["kind"] for r in agg.quality_regressions}
    quality_floor = {
        "violated": bool(agg.quality_regressions),
        "process_metrics_can_offset": False,
        "regressions": agg.quality_regressions,
        "checks": {kind: (kind in reg_kinds) for kind in _owner.QUALITY_FLOOR_KINDS},
    }

    # Diagnostics grouping (AC-3)
    diagnostics_by_category: dict[str, list[dict[str, Any]]] = {cat: [] for cat in _owner.DIAGNOSTIC_CATEGORIES}
    for diag in agg.diagnostics:
        cat = diag["diagnostic_category"]
        diagnostics_by_category.setdefault(cat, []).append(diag)
    categories_present = sorted(cat for cat, items in diagnostics_by_category.items() if items)

    # Determine overall ok/status deterministically: corrupt/unsafe/unknown-version logs, hard conflicts, or quality-floor regressions fail closed!
    blocking_categories = {"corrupt_reference", "unknown_version"}
    blocking_diags = [d for d in agg.diagnostics if d["diagnostic_category"] in blocking_categories]
    ok = (not quality_floor["violated"]) and (not blocking_diags) and (not agg.has_hard_conflict)
    status = "ok" if ok else "blocked"

    if ok:
        top_reason_code = _owner.codec.ReasonCode.OK.value
    elif agg.quality_regressions:
        top_reason_code = agg.quality_regressions[0]["reason_code"]
    elif blocking_diags:
        top_reason_code = blocking_diags[0]["reason_code"]
    elif agg.has_hard_conflict:
        top_reason_code = _owner.codec.ReasonCode.CONFLICT.value
    elif agg.diagnostics:
        top_reason_code = agg.diagnostics[0]["reason_code"]
    else:
        top_reason_code = _owner.codec.ReasonCode.CONFLICT.value
    return quality_floor, diagnostics_by_category, categories_present, ok, status, top_reason_code


def _assemble_observability_report(
    _owner,
    agg,
    filters,
    axes,
    timing_and_cost_summary,
    baseline_comparison,
    duplicate_test_executions,
    reuse_breakdown,
    stop_loss_signals,
):
    quality_floor, diagnostics_by_category, categories_present, ok, status, top_reason_code = _determine_observability_status(_owner,
        agg,
    )
    return {
        "schema_version": _owner.SCHEMA_VERSION,
        "ok": ok,
        "status": status,
        "reason_code": top_reason_code,
        "filters": filters,
        "denominator": {
            "scope_or_flow_id": (
                filters["scope_id"]
                or filters["flow_id"]
                or (sorted(agg.observed_scope_ids)[0] if len(agg.observed_scope_ids) == 1 else None)
                or (sorted(agg.observed_flow_ids)[0] if len(agg.observed_scope_ids) == 0 and len(agg.observed_flow_ids) == 1 else None)
            ),
            "scope_ids": sorted(agg.observed_scope_ids),
            "flow_ids": sorted(agg.observed_flow_ids),
            "obligation_ids": sorted(agg.observed_obligation_ids),
        },
        "events": agg.events,
        "event_count": len(agg.events),
        "deduplicated_duplicate_events_count": agg.deduplicated_duplicate_events_count,
        "retry_attempts_preserved": True,
        "axes": axes,
        "timing_and_cost_summary": timing_and_cost_summary,
        "baseline_comparison": baseline_comparison,
        "governance_thresholds": dict(_owner.GOVERNANCE_THRESHOLDS),
        "build_prewarm_summary": dict(agg.build_prewarm_summary),
        "duplicate_test_executions": duplicate_test_executions,
        "reuse_breakdown": reuse_breakdown,
        "stop_loss_signals": stop_loss_signals,
        "rework_returns": agg.rework_returns,
        "data_gaps": agg.data_gaps,
        "quality_floor": quality_floor,
        "diagnostics": agg.diagnostics,
        "categories_present": categories_present,
        "diagnostics_by_category": diagnostics_by_category,
        "implicit_global_refresh_performed": False,
        "runtime_verified": False,
        "default_b_enabled": False,
        "invariants": dict(_owner.INVARIANTS),
    }
