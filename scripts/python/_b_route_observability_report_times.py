"""Observability report times."""

from __future__ import annotations


def _summarize_observability_timing(_owner, agg):
    observed_active_total: float | str = (
        round(agg.active_elapsed_sum, 4) if agg.measured_event_count > 0 else "unknown"
    )
    overall_active_complete = (agg.measured_event_count > 0 and agg.unmeasured_event_count == 0)
    wall_clock_total: float | str = (
        round(sum(item["paused_or_wall_clock_seconds"] for item in agg.wall_clock_spans), 4)
        if agg.wall_clock_spans else "unknown"
    )
    reserved_budget_total: int | str = (
        sum(int(item["reserved_request_budget"]) for item in agg.reserved_budget_entries)
        if agg.reserved_budget_entries else "unknown"
    )

    timing_and_cost_summary = {
        "observed_active_elapsed_seconds": observed_active_total,
        "measured_event_count": agg.measured_event_count,
        "unmeasured_event_count": agg.unmeasured_event_count,
        "overall_active_elapsed_complete": overall_active_complete,
        "paused_or_wall_clock_seconds": wall_clock_total,
        "paused_wall_clock_is_active_elapsed": False,
        "wall_clock_spans": agg.wall_clock_spans,
        "reserved_request_budget": reserved_budget_total,
        "reserved_budget_breakdown": agg.reserved_budget_entries,
        "observed_actual_dispatches": agg.observed_actual_dispatches,
        "reserved_only_not_dispatched": agg.reserved_only_not_dispatched,
        "correlated_dispatches": agg.correlated_dispatches,
        "coordinator_reservation_plus_worker_plus_dispatch_deduplicated": True,
        "model_estimated_metrics": {
            "estimated_not_billed": True,
            "available": agg.has_model_estimates,
            "estimated_tokens_in": agg.estimated_tokens_in if agg.has_model_estimates else "unknown",
            "estimated_tokens_out": agg.estimated_tokens_out if agg.has_model_estimates else "unknown",
            "estimated_cost_usd": agg.estimated_cost_usd if agg.has_model_estimates else "unknown",
        },
        "billed_cost": agg.verified_billed_cost if agg.verified_billed_cost is not None else "unknown",
        "billed_cost_currency": agg.verified_billed_currency,
        "billed_cost_verified": agg.verified_billed_cost is not None,
    }
    return timing_and_cost_summary, observed_active_total, overall_active_complete
