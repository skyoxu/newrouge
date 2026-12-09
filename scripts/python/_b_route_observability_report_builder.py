"""Observability report builder."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_observability_report_axes as _report_axes
import _b_route_observability_report_inputs as _report_inputs
import _b_route_observability_report_summary as _report_summary
import _b_route_observability_report_times as _report_times


def build_b_route_observability_report(
    _owner,
    root: Path | str,
    *,
    operation_id: str | None,
    run_id: str | None,
    scope_id: str | None,
    flow_id: str | None,
    stage: str | None,
    task_id: str | None,
    events_logs: list[str] | None,
    baseline_ref: str | None,
    verdict_or_scope_refs: list[str] | None,
) -> dict[str, Any]:
    """Build a read-only 5-axis process observability & unified diagnostics report."""
    root_path, filters = _report_inputs._validate_observability_report_filters(_owner,
        root, operation_id, run_id, scope_id, flow_id, stage, task_id,
    )
    validated_events_logs, validated_verdict_refs = _report_inputs._validate_explicit_observability_inputs(_owner,
        root_path, events_logs, verdict_or_scope_refs,
    )
    agg = _owner._Aggregator(root_path, **filters)
    duplicate_test_executions = _report_inputs._observe_report_evidence(_owner, agg, validated_events_logs, validated_verdict_refs)
    axes = _report_axes._index_observability_axes(_owner, agg)
    timing_and_cost_summary, observed_active_total, overall_active_complete = _report_times._summarize_observability_timing(_owner,
        agg,
    )

    baseline_comparison = _owner._evaluate_baseline(
        agg, root_path, baseline_ref,
        current_active_elapsed=observed_active_total,
        current_active_complete=overall_active_complete,
        current_dispatches=agg.observed_actual_dispatches,
    )

    reuse_breakdown = _report_summary._summarize_observability_reuse(_owner, agg)
    stop_loss_signals = _report_summary._summarize_observability_stop_loss(_owner, agg)
    return _report_summary._assemble_observability_report(_owner,
        agg, filters, axes, timing_and_cost_summary, baseline_comparison,
        duplicate_test_executions, reuse_breakdown, stop_loss_signals,
    )
