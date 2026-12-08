"""Chapter6 recovery recovery legacy result."""

from __future__ import annotations


def _complete_legacy_recovery(_owner, state):
    state.elapsed = round(max(0.0, _owner.time.monotonic() - state.started), 6)
    return {
        "schema_version": _owner.SCHEMA,
        "ok": True,
        "execution_allowed": state.a_exec_ok,
        "task_id": state.validated_tid,
        "operation": state.operation,
        "consumer": state.consumer,
        "recommendation_only": bool(state.recommendation_only),
        "route": "explicit_not_enabled_a",
        "legacy_a_passthrough": True,
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "reason": "explicit_not_enabled_a",
        "return_stage": None,
        "resume_ref": None,
        "input_set_digest": None,
        "applicable_set_digest": None,
        "scope_ids": list(_owner.op_scope.resource_scopes(task_ids=[state.validated_tid])),
        "plan_refs": [],
        "binding_refs": [],
        "requires_chapter6_reverification": False,
        "old_done_covers_new_obligations": False,
        "self_done_required": False,
        "post_edit_preserved": True,
        "stop_loss_active": bool(state.durable_signals.get("has_active_stop_loss")),
        "stop_loss_blocked_by": str(state.durable_signals.get("blocked_by") or ""),
        "stop_loss_reason": str(state.durable_signals.get("blocking_reason") or ""),
        "durable_signals": state.durable_signals,
        "reopen_check": state.reopen_check_a,
        "diagnostics": [],
        "metrics": {"active_elapsed_seconds": state.elapsed},
        **_owner.INVARIANT_FLAGS,
    }


def _evaluate_legacy_recovery(_owner, state):
    blocked = _verify_legacy_recovery_epoch(_owner, state)
    if blocked is not None:
        return blocked
    blocked = _verify_legacy_recovery_execution_gate(_owner, state)
    if blocked is not None:
        return blocked
    return _complete_legacy_recovery(_owner, state)


def _verify_legacy_recovery_epoch(_owner, state):
    state.reopen_check_a = _owner._check_epoch_and_reopen_revocations(
        state.root_path,
        state.validated_tid,
        gate_res=None,
        run_baseline=state.run_baseline,
        durable_signals=state.durable_signals,
    )
    if not state.reopen_check_a["ok"]:
        return _owner._blocked_recovery_result(
            task_id=state.validated_tid,
            operation=state.operation,
            consumer=state.consumer,
            recommendation_only=state.recommendation_only,
            route="blocked",
            reason_code=state.reopen_check_a["reason_code"],
            reason=state.reopen_check_a["reason"],
            return_stage=state.reopen_check_a["return_stage"],
            resume_ref=state.reopen_check_a.get("resume_ref"),
            diagnostics=list(state.reopen_check_a.get("diagnostics") or []),
            started=state.started,
            durable_signals=state.durable_signals,
            extra={"reopen_check": state.reopen_check_a},
        )


def _verify_legacy_recovery_execution_gate(_owner, state):
    state.a_exec_ok = True
    if state.presence.get("has_adr_0040") and (state.root_path / _owner.task_resolver.TRIPLET["master"]).is_file():
        gate_a = _owner.ch6_gate.evaluate_chapter6_gate(
            state.root_path,
            state.validated_tid,
            operation=state.operation,
            consumer=state.consumer,
            lock_mode="none",
        )
        if not gate_a.get("ok"):
            diags = list(gate_a.get("diagnostics") or [])
            return _owner._blocked_recovery_result(
                task_id=state.validated_tid,
                operation=state.operation,
                consumer=state.consumer,
                recommendation_only=state.recommendation_only,
                route=str(gate_a.get("route") or "blocked"),
                reason_code=str(gate_a.get("reason_code") or _owner.codec.ReasonCode.CONFLICT.value),
                reason=str(gate_a.get("reason") or "gate_blocked"),
                return_stage=gate_a.get("return_stage") or "5",
                resume_ref=_owner._extract_resume_ref(diags),
                diagnostics=diags,
                started=state.started,
                durable_signals=state.durable_signals,
                route_required=gate_a.get("route_required"),
                extra={"gate_result": gate_a},
            )
        state.a_exec_ok = bool(gate_a.get("execution_allowed", True))
        if not state.a_exec_ok and not state.recommendation_only:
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
                extra={"gate_result": gate_a},
            )
