"""Defect routing defect recovery authority."""

from __future__ import annotations


def _collect_defect_recovery_authority(_owner, state):
    state.rec_res = (
        _owner.deepcopy(state.recovery_result)
        if isinstance(state.recovery_result, dict)
        else _owner.ch6_recovery.evaluate_chapter6_recovery(
            state.root_path,
            state.validated_tid,
            run_dir=state.run_dir_path,
            operation="defect_routing",
            recommendation_only=True,
            consumer="b_route_defect_routing",
            lock_mode="none",
        )
    )
    state.gate_res = state.rec_res.get("gate_result") if isinstance(state.rec_res.get("gate_result"), dict) else None
    state.durable_signals = state.rec_res.get("durable_signals") if isinstance(state.rec_res.get("durable_signals"), dict) else _owner.ch6_recovery.scan_durable_recovery_signals(state.root_path, state.validated_tid)
    state.run_baseline = _owner.ch6_recovery.load_run_recovery_baseline(state.root_path, state.run_dir_path)
    state.durable_info = _owner._collect_durable_history_and_recurrence(
        state.root_path,
        state.validated_tid,
        state.durable_signals,
        run_dir_path=state.run_dir_path,
    )

    state.triplet_info = _owner._load_triplet_for_task(state.root_path, state.validated_tid)
    state.obligations = _owner._collect_bound_obligations(state.root_path, state.validated_tid, state.triplet_info, state.gate_res)
    state.di = state.defect_doc or {}


def _collect_review_and_reuse_observations(_owner, state):
    combined_findings = list(state.durable_info["latest_review_findings"])
    if isinstance(state.di.get("review_findings"), list):
        combined_findings.extend(f for f in state.di["review_findings"] if isinstance(f, dict))
    state.needs_fix_eval = _owner._evaluate_needs_fix_findings(combined_findings, fix_through=state.norm_fix_through)

    # Assemble candidate changed paths from args, defect_input, and run execution-context.
    state.cand_paths: list[str] = []
    for raw_list in (state.changed_paths or [], state.di.get("changed_paths") or [], state.durable_info["inferred_changed_paths"]):
        for p in raw_list:
            np = _owner._norm_rel(str(p))
            if np and np not in state.cand_paths:
                state.cand_paths.append(np)

    # Upstream artifacts eligible for reuse when gate/recovery is healthy.
    state.reused_artifacts: list[str] = []
    if isinstance(state.gate_res, dict) and state.gate_res.get("ok"):
        for ref_key in ("plan_refs", "binding_refs"):
            for ref in state.gate_res.get(ref_key) or []:
                if isinstance(ref, dict) and ref.get("path"):
                    state.reused_artifacts.append(str(ref["path"]))
        for pkey in ("readiness_path", "reconciliation_path"):
            if state.gate_res.get(pkey):
                state.reused_artifacts.append(str(state.gate_res[pkey]))
    state.reused_artifacts = sorted(set(state.reused_artifacts))
    state.upstream_valid = bool(state.rec_res.get("ok") and not state.rec_res.get("legacy_a_passthrough"))


def _summarize_defect_recurrence_and_cost(_owner, state):
    state.recurrence_analysis = {
        "recurrence_detected": state.durable_info["recurrence_detected"],
        "recurrence_count": state.durable_info["recurrence_count"],
        "recurring_failure_signature": state.durable_info["recurring_failure_signature"],
        "durable_failed_runs": int(state.durable_signals.get("failed_runs") or 0),
        "consecutive_failures": int(state.durable_signals.get("consecutive_failures") or 0),
        "cumulative_step_retries": int(state.durable_signals.get("total_step_retries") or 0),
        "cumulative_resume_count": int(state.durable_signals.get("total_resume_count") or 0),
        "active_stop_loss_signals": list(state.durable_signals.get("active_stop_loss_signals") or []),
        "rerun_guard_active": bool("rerun_guard" in list(state.durable_signals.get("active_stop_loss_signals") or [])),
        "source_changed_since_last_stop": bool(state.durable_signals.get("source_changed_since_last_stop")),
        "budget_preserved": True,
        "candidate_generation_masking_blocked": True,
        "global_knowledge_refresh": "forbidden",
        "failure_history": state.durable_info["history"],
    }

    state.metrics_base = {
        "model_invocation_count": 0,
        "durable_model_invocation_count": state.durable_info["durable_model_invocation_count"],
        "reused_upstream_artifacts": len(state.reused_artifacts),
        "rework_count": state.durable_info["rework_count"],
    }
