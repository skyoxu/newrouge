"""Chapter6 recovery recovery current result."""

from __future__ import annotations

from typing import Any
import _b_route_chapter6_recovery_recovery_stop_loss_block as _recovery_stop_loss_block


def _complete_governed_recovery(_owner, state):
    return {
        "schema_version": _owner.SCHEMA,
        "ok": True,
        "execution_allowed": state.gate_exec_allowed,
        "task_id": state.validated_tid,
        "operation": state.operation,
        "consumer": state.consumer,
        "recommendation_only": bool(state.recommendation_only),
        "route": str(state.gate_res.get("route") or "B"),
        "legacy_a_passthrough": bool(state.gate_res.get("legacy_a_passthrough")),
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "reason": "ready",
        "return_stage": None,
        "resume_ref": None,
        "input_set_digest": state.gate_res.get("input_set_digest"),
        "applicable_set_digest": state.gate_res.get("applicable_set_digest"),
        "scope_ids": list(state.gate_res.get("scope_ids") or []),
        "plan_refs": _owner.deepcopy(state.gate_res.get("plan_refs") or []),
        "binding_refs": _owner.deepcopy(state.gate_res.get("binding_refs") or []),
        "binding_revisions": _owner._extract_binding_revisions(state.gate_res),
        "requires_chapter6_reverification": bool(state.gate_res.get("requires_chapter6_reverification")),
        "old_done_covers_new_obligations": False,
        "self_done_required": False,
        "post_edit_preserved": True,
        "stop_loss_active": state.stop_loss_active,
        "stop_loss_blocked_by": state.stop_loss_blocked_by,
        "stop_loss_reason": state.stop_loss_reason,
        "durable_signals": state.durable_signals,
        "reopen_check": state.reopen_check,
        "eligibility": state.elig,
        "baseline_comparison": state.baseline_cmp,
        "gate_result": state.gate_res,
        "diagnostics": [],
        "metrics": {"active_elapsed_seconds": state.elapsed},
        **_owner.INVARIANT_FLAGS,
    }


def _evaluate_governed_recovery(_owner, state):
    blocked = _observe_governed_chapter6_gate(_owner, state)
    if blocked is not None:
        return blocked
    blocked = _verify_governed_recovery_eligibility(_owner, state)
    if blocked is not None:
        return blocked
    blocked = _verify_live_recovery_revocations(_owner, state)
    if blocked is not None:
        return blocked
    blocked = _verify_frozen_recovery_baseline(_owner, state)
    if blocked is not None:
        return blocked

    _recovery_stop_loss_block._observe_recovery_stop_loss_obligations(_owner, state)
    blocked = _recovery_stop_loss_block._block_active_recovery_stop_loss(_owner, state)
    if blocked is not None:
        return blocked
    blocked = _recovery_stop_loss_block._verify_recovery_execution_permission(_owner, state)
    if blocked is not None:
        return blocked
    return _complete_governed_recovery(_owner, state)


def _observe_governed_chapter6_gate(_owner, state):
    state.gate_res = _owner.ch6_gate.evaluate_chapter6_gate(
        state.root_path,
        state.validated_tid,
        operation=state.operation,
        consumer=state.consumer,
        lock_mode=state.lock_mode,
    )
    if not state.gate_res.get("ok"):
        diags = list(state.gate_res.get("diagnostics") or [])
        return _owner._blocked_recovery_result(
            task_id=state.validated_tid,
            operation=state.operation,
            consumer=state.consumer,
            recommendation_only=state.recommendation_only,
            route=str(state.gate_res.get("route") or "blocked"),
            reason_code=str(state.gate_res.get("reason_code") or _owner.codec.ReasonCode.CONFLICT.value),
            reason=str(state.gate_res.get("reason") or "chapter6_gate_blocked"),
            return_stage=state.gate_res.get("return_stage") or "5",
            resume_ref=_owner._extract_resume_ref(diags),
            diagnostics=diags,
            started=state.started,
            durable_signals=state.durable_signals,
            route_required=state.gate_res.get("route_required"),
            extra={
                "input_set_digest": state.gate_res.get("input_set_digest"),
                "applicable_set_digest": state.gate_res.get("applicable_set_digest"),
                "scope_ids": list(state.gate_res.get("scope_ids") or []),
                "plan_refs": list(state.gate_res.get("plan_refs") or []),
                "binding_refs": list(state.gate_res.get("binding_refs") or []),
                "gate_result": state.gate_res,
            },
        )


def _verify_governed_recovery_eligibility(_owner, state):
    state.elig = _owner._check_task_and_dependency_eligibility(state.root_path, state.validated_tid, gate_res=state.gate_res)
    if not state.elig["ok"]:
        diags = list(state.elig.get("diagnostics") or [])
        return _owner._blocked_recovery_result(
            task_id=state.validated_tid,
            operation=state.operation,
            consumer=state.consumer,
            recommendation_only=state.recommendation_only,
            route=str(state.gate_res.get("route") or "B"),
            reason_code=str(state.elig["reason_code"]),
            reason=str(state.elig["reason"]),
            return_stage=state.elig.get("return_stage") or "3C",
            resume_ref=_owner._extract_resume_ref(diags),
            diagnostics=diags,
            started=state.started,
            durable_signals=state.durable_signals,
            route_required=state.gate_res.get("route_required"),
            extra={
                "input_set_digest": state.gate_res.get("input_set_digest"),
                "applicable_set_digest": state.gate_res.get("applicable_set_digest"),
                "scope_ids": list(state.gate_res.get("scope_ids") or []),
                "eligibility": state.elig,
                "gate_result": state.gate_res,
            },
        )


def _verify_live_recovery_revocations(_owner, state):
    state.reopen_check = _owner._check_epoch_and_reopen_revocations(
        state.root_path,
        state.validated_tid,
        gate_res=state.gate_res,
        run_baseline=state.run_baseline,
        durable_signals=state.durable_signals,
    )
    if not state.reopen_check["ok"]:
        diags = list(state.reopen_check.get("diagnostics") or [])
        return _owner._blocked_recovery_result(
            task_id=state.validated_tid,
            operation=state.operation,
            consumer=state.consumer,
            recommendation_only=state.recommendation_only,
            route=str(state.gate_res.get("route") or "B"),
            reason_code=str(state.reopen_check["reason_code"]),
            reason=str(state.reopen_check["reason"]),
            return_stage=state.reopen_check.get("return_stage") or "3B",
            resume_ref=state.reopen_check.get("resume_ref"),
            diagnostics=diags,
            started=state.started,
            durable_signals=state.durable_signals,
            route_required=state.gate_res.get("route_required"),
            extra={
                "input_set_digest": state.gate_res.get("input_set_digest"),
                "applicable_set_digest": state.gate_res.get("applicable_set_digest"),
                "scope_ids": list(state.gate_res.get("scope_ids") or []),
                "reopen_check": state.reopen_check,
                "eligibility": state.elig,
                "gate_result": state.gate_res,
            },
        )


def _verify_frozen_recovery_baseline(_owner, state):
    state.baseline_cmp: dict[str, Any] = {"ok": True, "reason": "no_prior_baseline"}
    state.live_iset_snapshot: dict[str, Any] | None = None
    if state.run_baseline is not None:
        if isinstance(state.run_baseline.get("input_set_snapshot"), dict):
            state.live_iset_snapshot = _owner.input_set.resolve_input_set(state.root_path, state.validated_tid, operation=state.operation)
        state.baseline_cmp = _owner._compare_run_baseline_to_live(
            tid=state.validated_tid,
            run_baseline=state.run_baseline,
            gate_res=state.gate_res,
            live_iset=state.live_iset_snapshot,
        )
        if not state.baseline_cmp["ok"]:
            diags = list(state.baseline_cmp.get("diagnostics") or [])
            return _owner._blocked_recovery_result(
                task_id=state.validated_tid,
                operation=state.operation,
                consumer=state.consumer,
                recommendation_only=state.recommendation_only,
                route=str(state.gate_res.get("route") or "B"),
                reason_code=str(state.baseline_cmp["reason_code"]),
                reason=str(state.baseline_cmp["reason"]),
                return_stage=state.baseline_cmp.get("return_stage") or "5",
                resume_ref=_owner._extract_resume_ref(diags),
                diagnostics=diags,
                started=state.started,
                durable_signals=state.durable_signals,
                extra={
                    "input_set_digest": state.gate_res.get("input_set_digest"),
                    "applicable_set_digest": state.gate_res.get("applicable_set_digest"),
                    "scope_ids": list(state.gate_res.get("scope_ids") or []),
                    "baseline_comparison": state.baseline_cmp,
                    "reopen_check": state.reopen_check,
                    "eligibility": state.elig,
                    "gate_result": state.gate_res,
                },
            )
