"""Scope runner run initial receipt."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _initial_scope_receipt(_owner, state, started_at, env_meta):
    state.receipt: dict[str, Any] = {
        "schema_version": _owner.RECEIPT_SCHEMA,
        "receipt_id": "",
        "run_id": state.run_id,
        "scope_id": None,
        "input_set_digest": None,
        "manifest": state.manifest_arg,
        "manifest_sha256": None,
        "source_revision": None,
        "snapshot_digest": None,
        "workspace_dirty": False,
        "mode": state.mode,
        "status": "blocked",
        "reason_code": "blocked",
        "reason": "",
        "automated_scope_passed": False,
        "runtime_verified": False,
        "execution_strategy_used": state.execution_strategy,
        "superset_executed": False,
        "selective_execution_claimed": False,
        "superset_extra_tests": [],
        "requested_tests": [],
        "executed_tests": [],
        "not_run": [],
        "manual_obligations": [],
        "out_of_scope_future_obligations": [],
        "challenges": [],
        "evidence_tiers": _owner._build_evidence_tiers_summary([], [], []),
        "static_wiring": {"applicable": False, "wiring_static_ok": True, "scenes_inspected": [], "adapters_inspected": [], "findings": []},
        "stop_loss": {"triggered": False, "source": None, "signals": [], "task_ids": [], "failed_prerequisite_id": None, "skipped_test_ids": []},
        "drift": {"pre_run_valid": False, "post_run_valid": False, "drift_detected": False, "invalidated_obligations": [], "invalidated_flows": [], "replacement_scope_id": None},
        "lease": {"acquired": False, "scope_keys": [], "uses_global_writer_lock": False, "lock_conflict": False},
        "build_artifacts": {"dotnet_build": None, "godot_prewarm": None},
        "reuse_rejections": [],
        **_initial_receipt_subrecords(_owner),
        "environment": env_meta,
        "diagnostics": [],
        "generated_at": started_at,
        "finished_at": "",
        "INVARIANT_FLAGS": dict(_owner.INVARIANT_FLAGS),
        **_owner.INVARIANT_FLAGS,
    }
    return state.receipt


def _initial_receipt_subrecords(_owner):
    return {
        "reuse_summary": {
            "unique_executed_test_count": 0,
            "freshly_executed_count": 0,
            "reused_test_count": 0,
            "reused_test_ids": [],
            "freshly_executed_test_ids": [],
            "build_reuse_count": 0,
            "rejection_count": 0,
            "events_emitted": 0,
            "events_deduplicated": 0,
            "build_reuse_implies_test_pass": False,
            "manual_satisfied_by_machine_reuse": False,
            "planning_adoption_interchangeable": False,
        },
        "state_isolation": {
            "per_test_dirs_isolated": True,
            "pollution_detected": False,
            "polluted_tests": [],
            "checks": [],
        },
        "metrics": {
            "observed_elapsed_seconds": 0.0,
            "total_run_elapsed_seconds": 0.0,
            "missed_build_elapsed_seconds": 0.0,
            "reserved_dispatches": 0,
            "observed_dispatches": 0,
            "reused_dispatches": 0,
            "build_reuses": 0,
            "reserved_budget_claimed_as_savings": False,
            "speedup_or_cost_gate_enforced": False,
        },
        "events_log_path": None,
        "coverage_summary": {
            "requested_count": 0,
            "executed_count": 0,
            "unique_executed_test_count": 0,
            "freshly_executed_count": 0,
            "reused_test_count": 0,
            "referencing_flow_link_count": 0,
            "flow_count_inflation_prevented": True,
            "passed_count": 0,
            "failed_count": 0,
            "skipped_count": 0,
            "not_run_blocking_count": 0,
            "not_run_future_count": 0,
            "manual_pending_count": 0,
            "all_requested_automated_passed": False,
        },
    }


def _initialize_scope_run(_owner, state):
    started_at = _owner._now()
    state.run_started_mono = _owner.time.monotonic()
    state.observed_elapsed = 0.0
    state.missed_build_elapsed = 0.0
    state.reserved_dispatches = 0
    state.observed_dispatches = 0
    state.reused_dispatches = 0
    state.build_reuses = 0
    state.events_path: Path | None = None
    state.events_emitted = 0
    state.events_deduplicated = 0

    env_meta = _owner.probe_environment(
        dotnet_bin=state.dotnet_bin,
        godot_bin=state.godot_bin,
        explicit_protocol_fixture=state.protocol_fixture,
    )
    _initial_scope_receipt(_owner, state, started_at, env_meta)
    state.summary: dict[str, Any] = {
        "schema_version": "newrouge.mvg-acceptance.v1",
        "run_id": state.run_id,
        "mode": state.mode,
        "status": "blocked",
        "runtime_verified": False,
        "automated_scope_passed": False,
        "steps": [],
        **_owner.INVARIANT_FLAGS,
    }
    state.exit_code = 1
