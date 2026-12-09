"""Chapter6 gate gate b readiness."""

from __future__ import annotations

import _b_route_chapter6_gate_gate_b_input_set as _gate_b_input_set


def _verify_governed_b_readiness(_owner, state):
    state.readiness_res = _owner.ch5_b.verify_b_route_chapter5_readiness(
        state.root_path,
        task_id=state.tid,
        operation=state.operation,
        lock_mode="none",
        _preverified_origin=state.origin if state.origin_op == state.operation else None,
        _preverified_live_iset=state.live_iset,
    )
    if (
        not state.readiness_res.get("ok")
        or not state.readiness_res.get("fresh")
        or not state.readiness_res.get("closure_allowed")
    ):
        diags = list(state.readiness_res.get("diagnostics") or [])
        if not diags:
            rstage_fb = state.readiness_res.get("return_stage") or "5"
            diags = [
                _owner._diag(
                    _owner.codec.ReasonCode.INPUT_STALE,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=state.entity_id,
                    expected="fresh valid B-route Chapter 5 readiness",
                    actual={"reason": state.readiness_res.get("reason"), "return_stage": rstage_fb},
                    resume_ref=state.readiness_res.get("readiness_path"),
                )
            ]
        first_code = str(diags[0]["reason_code"])
        rstage = state.readiness_res.get("return_stage") or _owner._extract_return_stage_from_diag(diags[0], default="5")
        return (
            _owner._blocked_result(
                task_id=state.tid,
                operation=state.operation,
                consumer=state.consumer,
                lock_mode=state.lock_mode,
                route="B",
                reason_code=first_code,
                reason=str(state.readiness_res.get("reason") or f"chapter5_readiness_blocked:{first_code}"),
                return_stage=rstage,
                diagnostics=diags,
                started=state.started,
                extra={
                    "input_set_digest": state.live_iset["input_set_digest"],
                    "applicable_set_digest": state.origin["applicable_set_digest"],
                    "scope_ids": list(state.live_iset["scope_ids"]),
                    "plan_refs": _owner.deepcopy(state.origin["plan_refs"]),
                    "binding_refs": _owner.deepcopy(state.origin["binding_refs"]),
                    "stage5_summary": state.stage5_summary,
                    "readiness_path": state.readiness_res.get("readiness_path"),
                    "reconciliation_path": state.readiness_res.get("reconciliation_path"),
                    "invalidated_items": list(state.readiness_res.get("invalidated_items") or []),
                },
            ),
            state.live_iset,
        )


def _verify_governed_b_readiness_bindings(_owner, state):
    if state.readiness_res.get("input_set_digest") != state.live_iset["input_set_digest"]:
        d = _owner._diag(
            _owner.codec.ReasonCode.INPUT_STALE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=state.entity_id,
            expected=state.readiness_res.get("input_set_digest"),
            actual={"input_set_digest": state.live_iset["input_set_digest"], "return_stage": "5"},
            resume_ref=state.readiness_res.get("readiness_path"),
        )
        return (
            _owner._blocked_result(
                task_id=state.tid,
                operation=state.operation,
                consumer=state.consumer,
                lock_mode=state.lock_mode,
                route="B",
                reason_code=_owner.codec.ReasonCode.INPUT_STALE.value,
                reason="readiness_input_set_digest_mismatch",
                return_stage="5",
                diagnostics=[d],
                started=state.started,
            ),
            state.live_iset,
        )
    if state.readiness_res.get("applicable_set_digest") != state.origin["applicable_set_digest"]:
        d = _owner._diag(
            _owner.codec.ReasonCode.INPUT_STALE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=state.entity_id,
            expected=state.readiness_res.get("applicable_set_digest"),
            actual={"applicable_set_digest": state.origin["applicable_set_digest"], "return_stage": "3B"},
            resume_ref=state.readiness_res.get("readiness_path"),
        )
        return (
            _owner._blocked_result(
                task_id=state.tid,
                operation=state.operation,
                consumer=state.consumer,
                lock_mode=state.lock_mode,
                route="B",
                reason_code=_owner.codec.ReasonCode.INPUT_STALE.value,
                reason="readiness_applicable_set_digest_mismatch",
                return_stage="3B",
                diagnostics=[d],
                started=state.started,
            ),
            state.live_iset,
        )
    if list(state.readiness_res.get("scope_ids") or []) != list(state.live_iset["scope_ids"]):
        d = _owner._diag(
            _owner.codec.ReasonCode.INPUT_STALE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=state.entity_id,
            expected=state.readiness_res.get("scope_ids"),
            actual={"scope_ids": state.live_iset["scope_ids"], "return_stage": "5"},
            resume_ref=state.readiness_res.get("readiness_path"),
        )
        return (
            _owner._blocked_result(
                task_id=state.tid,
                operation=state.operation,
                consumer=state.consumer,
                lock_mode=state.lock_mode,
                route="B",
                reason_code=_owner.codec.ReasonCode.INPUT_STALE.value,
                reason="readiness_scope_ids_mismatch",
                return_stage="5",
                diagnostics=[d],
                started=state.started,
            ),
            state.live_iset,
        )


def _verify_governed_b_execution_eligibility(_owner, state, ch6_recovery):
    elig_b = ch6_recovery._check_task_and_dependency_eligibility(state.root_path, state.tid)
    if not elig_b["ok"] and (
        state.enforce_eligibility or str(elig_b.get("reason") or "").startswith("task_status_ineligible:")
    ):
        return (
            _owner._blocked_result(
                task_id=state.tid,
                operation=state.operation,
                consumer=state.consumer,
                lock_mode=state.lock_mode,
                route="B",
                reason_code=str(elig_b["reason_code"]),
                reason=str(elig_b["reason"]),
                return_stage=str(elig_b.get("return_stage") or "3C"),
                diagnostics=list(elig_b.get("diagnostics") or []),
                started=state.started,
                extra={
                    "input_set_digest": state.live_iset["input_set_digest"],
                    "applicable_set_digest": state.origin["applicable_set_digest"],
                    "scope_ids": list(state.live_iset["scope_ids"]),
                    "plan_refs": _owner.deepcopy(state.origin["plan_refs"]),
                    "binding_refs": _owner.deepcopy(state.origin["binding_refs"]),
                    "stage5_summary": state.stage5_summary,
                },
            ),
            state.live_iset,
        )


def _complete_governed_b_gate(_owner, state):
    elapsed = round(max(0.0, _owner.time.monotonic() - state.started), 6)
    requires_reverify = bool(
        state.live_reverification["requires_chapter6_reverification"]
        or state.readiness_res.get("requires_chapter6_reverification")
    )
    return (
        {
            "schema_version": _owner.SCHEMA,
            "ok": True,
            "stable": True,
            "execution_allowed": True,
            "task_id": state.tid,
            "operation": state.operation,
            "consumer": state.consumer,
            "route": "B",
            "route_required": "B",
            "legacy_a_passthrough": False,
            "reason_code": _owner.codec.ReasonCode.OK.value,
            "reason": "ready",
            "return_stage": None,
            "lock_mode": state.lock_mode,
            "uses_global_writer_lock": False,
            "input_set_digest": state.live_iset["input_set_digest"],
            "applicable_set_digest": state.origin["applicable_set_digest"],
            "scope_ids": list(state.live_iset["scope_ids"]),
            "plan_refs": _owner.deepcopy(state.origin["plan_refs"]),
            "binding_refs": _owner.deepcopy(state.origin["binding_refs"]),
            "readiness": state.readiness_res.get("readiness"),
            "closure_allowed": True,
            "requires_chapter6_reverification": requires_reverify,
            "old_done_covers_new_obligations": False,
            "self_done_required": False,
            "stage5_summary": state.stage5_summary,
            "readiness_path": state.readiness_res.get("readiness_path"),
            "reconciliation_path": state.readiness_res.get("reconciliation_path"),
            "reconciliation_sha256": state.readiness_res.get("reconciliation_sha256"),
            "milestone_handoff_paths": [],
            "metrics": {
                "active_elapsed_seconds": elapsed,
                "model_invocation_count": 0,
                "reused": bool((state.readiness_res.get("source_audit_reuse") or {}).get("reused")),
            },
            "diagnostics": [],
            "report_path": None,
            **_owner.INVARIANT_FLAGS,
        },
        state.live_iset,
    )


def _evaluate_governed_b_gate(_owner, state, ch6_recovery):
    blocked = _gate_b_input_set._observe_gate_b_input_set(_owner, state)
    if blocked is not None:
        return blocked
    blocked = _gate_b_input_set._verify_expected_b_input_set(_owner, state)
    if blocked is not None:
        return blocked
    blocked = _gate_b_input_set._verify_governed_b_obligations(_owner, state)
    if blocked is not None:
        return blocked
    blocked = _verify_governed_b_readiness(_owner, state)
    if blocked is not None:
        return blocked
    blocked = _verify_governed_b_readiness_bindings(_owner, state)
    if blocked is not None:
        return blocked
    blocked = _verify_governed_b_execution_eligibility(_owner, state, ch6_recovery)
    if blocked is not None:
        return blocked
    return _complete_governed_b_gate(_owner, state)
