"""Chapter6 recovery recovery stop loss block."""

from __future__ import annotations


def _block_active_recovery_stop_loss(_owner, state):
    if state.should_block_stop_loss:
        diag = _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.validated_tid),
            expected={"stop_loss_cleared_by_source_fix": True},
            actual={
                "blocked_by": state.stop_loss_blocked_by,
                "blocking_reason": state.stop_loss_reason,
                "blocking_run_dir": state.durable_signals.get("blocking_run_dir"),
                "failed_runs": state.durable_signals.get("failed_runs"),
                "consecutive_failures": state.durable_signals.get("consecutive_failures"),
                "source_changed_since_last_stop": False,
            },
            resume_ref=str(state.durable_signals.get("blocking_run_dir") or "") or None,
        )
        return _owner._blocked_recovery_result(
            task_id=state.validated_tid,
            operation=state.operation,
            consumer=state.consumer,
            recommendation_only=state.recommendation_only,
            route=str(state.gate_res.get("route") or "B"),
            reason_code=_owner.codec.ReasonCode.CONFLICT.value,
            reason=f"durable_stop_loss:{state.stop_loss_blocked_by}",
            return_stage="5",
            resume_ref=diag["resume_ref"],
            diagnostics=[diag],
            started=state.started,
            durable_signals=state.durable_signals,
            route_required=state.gate_res.get("route_required"),
            extra={
                "input_set_digest": state.gate_res.get("input_set_digest"),
                "applicable_set_digest": state.gate_res.get("applicable_set_digest"),
                "scope_ids": list(state.gate_res.get("scope_ids") or []),
                "stop_loss_active": True,
                "stop_loss_blocked_by": state.stop_loss_blocked_by,
                "stop_loss_reason": state.stop_loss_reason,
                "reopen_check": state.reopen_check,
                "eligibility": state.elig,
                "baseline_comparison": state.baseline_cmp,
                "gate_result": state.gate_res,
            },
        )


def _observe_recovery_stop_loss_obligations(_owner, state):
    state.stop_loss_active = bool(state.durable_signals.get("has_active_stop_loss"))
    state.stop_loss_blocked_by = str(state.durable_signals.get("blocked_by") or "")
    state.stop_loss_reason = str(state.durable_signals.get("blocking_reason") or "")
    state.active_sig_set = set(state.durable_signals.get("active_stop_loss_signals") or [])
    state.elapsed = round(max(0.0, _owner.time.monotonic() - state.started), 6)

    state.should_block_stop_loss = False
    if (
        state.enforce_durable_stop_loss
        and state.stop_loss_active
        and not state.recommendation_only
        and state.consumer not in _owner._READONLY_ROUTE_CONSUMERS
    ):
        if state.consumer == "llm_review_needs_fix_fast":
            # 6.8 targeted closure is allowed for llm_retry_stop_loss / review-only rerun guards,
            # but MUST block when deterministic stop-loss or failure budget signals are active.
            det_rerun_reason = state.stop_loss_reason.startswith(
                (
                    "rerun_blocked:repeat_deterministic_failure",
                    "rerun_blocked:chapter6_route_fix_deterministic",
                    "rerun_blocked:chapter6_route_repo_noise_stop",
                )
            )
            state.should_block_stop_loss = bool(state.active_sig_set & _owner._NEEDS_FIX_BLOCKING_STOP_LOSS) or det_rerun_reason
        else:
            state.should_block_stop_loss = True


def _verify_recovery_execution_permission(_owner, state):
    state.gate_exec_allowed = bool(state.gate_res.get("execution_allowed", True))
    if (
        state.gate_res.get("route") == "A"
        and (state.gate_res.get("frozen_a_boundary") or {}).get("a_write_allowed") is False
    ):
        state.gate_exec_allowed = False
    if not state.gate_exec_allowed and not state.recommendation_only:
        d_rev = _owner.ch6_gate._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.validated_tid),
            expected={"a_write_allowed": True, "route_required": "B"},
            actual={"operation": state.operation, "a_write_allowed": False, "route_required": "B"},
            resume_ref=_owner.task_resolver.POLICY_PATH,
        )
        return _owner._blocked_recovery_result(
            task_id=state.validated_tid,
            operation=state.operation,
            consumer=state.consumer,
            recommendation_only=state.recommendation_only,
            route="blocked",
            reason_code=_owner.codec.ReasonCode.CONFLICT.value,
            reason="frozen_a_write_revoked",
            return_stage="3C",
            resume_ref=_owner.task_resolver.POLICY_PATH,
            diagnostics=[d_rev],
            started=state.started,
            durable_signals=state.durable_signals,
            route_required="B",
            extra={
                "input_set_digest": state.gate_res.get("input_set_digest"),
                "applicable_set_digest": state.gate_res.get("applicable_set_digest"),
                "scope_ids": list(state.gate_res.get("scope_ids") or []),
                "gate_result": state.gate_res,
            },
        )
