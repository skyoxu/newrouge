"""Observability probe."""

from __future__ import annotations

from typing import Any


def _run_isolated_observability_probe(_owner) -> dict[str, Any]:
    """Verify observability active elapsed, dispatch correlation, reuse breakdown, and unknown billing in temp dir."""
    with _owner.tempfile.TemporaryDirectory(prefix="b_route_s52_obs_") as td:
        o_root = _owner.Path(td).resolve()
        _owner._write_temp_file(
            o_root,
            "logs/ci/2026-11-26/b-route-source-audit/probe-3a/audit-01/report.json",
            _owner._encode_json_bytes({
                "schema_version": "newrouge.b-route-sources-report.v1",
                "run_id": "probe-3a",
                "scope_id": _owner.EXPECTED_LOGICAL_FLOW_KEY,
                "stage": "audit",
                "attempt_id": "audit-01",
                "status": "ok",
                "planning_eligible": True,
                "active_elapsed_seconds": 14.5,
                "runner": "gemini-isolated",
                "reuse_reason": "prior_verified_extraction",
            }),
        )
        _owner._write_temp_file(
            o_root,
            "logs/ci/mvg-planning/probe-3b/run.json",
            _owner._encode_json_bytes({
                "run_id": "probe-3b",
                "scope_id": _owner.EXPECTED_LOGICAL_FLOW_KEY,
                "selection_status": "completed",
                "request_budget": 96,
                "logical_reserved_calls": 2,
                "reservations": [
                    {"number": 1, "request_identity": "req-52-001"},
                    {"number": 2, "request_identity": "req-52-002"},
                ],
                "started_at": "2026-11-26T00:00:00+00:00",
                "finished_at": "2026-11-26T00:10:00+00:00",
            }),
        )
        _owner._write_temp_file(
            o_root,
            "logs/ci/mvg-planning/probe-3b/candidates/candidate-1/projection.json",
            _owner._encode_json_bytes({"number": 1, "request_identity": "req-52-001", "candidate_id": "candidate-1"}),
        )
        _owner._write_temp_file(
            o_root,
            "logs/ci/mvg-planning/probe-3b/dispatch-receipts/dispatch-1.json",
            _owner._encode_json_bytes({
                "number": 1,
                "request_identity": "req-52-001",
                "status": "ok",
                "runner": "gemini-isolated",
                "active_elapsed_seconds": 21.0,
            }),
        )
        rep = _owner.observability.build_b_route_observability_report(o_root, scope_id=_owner.EXPECTED_LOGICAL_FLOW_KEY)
        tc = rep.get("timing_and_cost_summary") or {}
        gov = rep.get("governance_thresholds") or {}
        reuse_counts = (rep.get("reuse_breakdown") or {}).get("counts") or {}
        ok = (
            rep.get("ok") is True
            and float(tc.get("observed_active_elapsed_seconds") or 0.0) >= 35.5
            and tc.get("observed_actual_dispatches") == 1
            and tc.get("reserved_only_not_dispatched") == 1
            and tc.get("coordinator_reservation_plus_worker_plus_dispatch_deduplicated") is True
            and tc.get("billed_cost") == "unknown"
            and tc.get("budget_is_billing", False) is False
            and gov.get("speed_is_gate", False) is False
            and gov.get("cost_is_gate", False) is False
            and isinstance(reuse_counts, dict)
        )
        return {
            "ok": ok,
            "observed_active_elapsed_seconds": tc.get("observed_active_elapsed_seconds"),
            "observed_actual_dispatches": tc.get("observed_actual_dispatches"),
            "reserved_only_not_dispatched": tc.get("reserved_only_not_dispatched"),
            "dispatch_deduplicated": tc.get("coordinator_reservation_plus_worker_plus_dispatch_deduplicated"),
            "reuse_counts": reuse_counts,
            "billed_cost": tc.get("billed_cost"),
            "budget_is_billing": False,
        }
