"""Chapter6 gate gate frozen a readiness."""

from __future__ import annotations

import _b_route_chapter6_gate_gate_frozen_a_authority as _gate_frozen_a_authority


def _verify_frozen_a_readiness_payload(_owner, state):
    import chapter5_semantic_reconciliation as ch5

    rdy_ok, state.rdy_payload, rdy_reason = ch5.load_task_readiness(state.root_path, state.entity_id)
    if not rdy_ok:
        code = (
            _owner.codec.ReasonCode.FILE_NOT_FOUND
            if "missing" in str(rdy_reason)
            else (
                _owner.codec.ReasonCode.INPUT_STALE
                if "stale" in str(rdy_reason)
                else _owner.codec.ReasonCode.SEMANTIC_ERROR
            )
        )
        d = _owner._diag(
            code,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=state.entity_id,
            expected="valid original A Chapter 5 readiness within frozen boundary",
            actual={"reason": rdy_reason, "return_stage": "5"},
            resume_ref=(_owner.ch5_b.DEFAULT_READINESS_DIR / f"task-{state.tid}.json").as_posix(),
        )
        return (
            _owner._blocked_result(
                task_id=state.tid,
                operation=state.operation,
                consumer=state.consumer,
                lock_mode=state.lock_mode,
                route="A",
                reason_code=code.value,
                reason=f"frozen_a_readiness_blocked:{rdy_reason}",
                return_stage="5",
                diagnostics=[d],
                started=state.started,
                extra={
                    "input_set_digest": state.live_iset["input_set_digest"],
                    "scope_ids": list(state.live_iset["scope_ids"]),
                    "frozen_a_boundary": state.origin.get("frozen_a_boundary"),
                },
            ),
            state.live_iset,
        )


def _verify_frozen_a_legacy_obligations(_owner, state):
    state.legacy_handoffs: list[str] = []
    if state.check_legacy_a_obligations:
        import _mvg_obligations as mvg_obl

        leg_ok, leg_reason, leg_detail = mvg_obl._check_legacy_task_obligations(state.root_path, state.entity_id)
        if not leg_ok:
            code = _owner.codec.ReasonCode.INPUT_STALE if "stale" in str(leg_reason) or "drift" in str(leg_reason) else _owner.codec.ReasonCode.CONFLICT
            d = _owner._diag(
                code,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=state.entity_id,
                expected="valid legacy MVG obligations within frozen A boundary",
                actual={"reason": leg_reason, "return_stage": "5"},
                resume_ref=mvg_obl.TRACE_ROOT.as_posix(),
            )
            return (
                _owner._blocked_result(
                    task_id=state.tid,
                    operation=state.operation,
                    consumer=state.consumer,
                    lock_mode=state.lock_mode,
                    route="A",
                    reason_code=code.value,
                    reason=f"frozen_a_mvg_obligations_blocked:{leg_reason}",
                    return_stage="5",
                    diagnostics=[d],
                    started=state.started,
                    extra={
                        "input_set_digest": state.live_iset["input_set_digest"],
                        "scope_ids": list(state.live_iset["scope_ids"]),
                        "frozen_a_boundary": state.origin.get("frozen_a_boundary"),
                    },
                ),
                state.live_iset,
            )
        state.legacy_handoffs = list(leg_detail.get("milestone_handoff_paths") or [])


def _verify_frozen_a_execution_eligibility(_owner, state, ch6_recovery):
    elig_a = ch6_recovery._check_task_and_dependency_eligibility(state.root_path, state.tid)
    if not elig_a["ok"] and (
        state.enforce_eligibility or str(elig_a.get("reason") or "").startswith("task_status_ineligible:")
    ):
        return (
            _owner._blocked_result(
                task_id=state.tid,
                operation=state.operation,
                consumer=state.consumer,
                lock_mode=state.lock_mode,
                route="A",
                reason_code=str(elig_a["reason_code"]),
                reason=str(elig_a["reason"]),
                return_stage=str(elig_a.get("return_stage") or "3C"),
                diagnostics=list(elig_a.get("diagnostics") or []),
                started=state.started,
                extra={
                    "input_set_digest": state.live_iset["input_set_digest"],
                    "scope_ids": list(state.live_iset["scope_ids"]),
                    "frozen_a_boundary": state.origin.get("frozen_a_boundary"),
                },
            ),
            state.live_iset,
        )


def _complete_frozen_a_gate(_owner, state):
    elapsed = round(max(0.0, _owner.time.monotonic() - state.started), 6)
    a_exec_allowed = bool(state.a_write_allowed is not False)
    return (
        {
            "schema_version": _owner.SCHEMA,
            "ok": True,
            "stable": True,
            "execution_allowed": a_exec_allowed,
            "task_id": state.tid,
            "operation": state.operation,
            "consumer": state.consumer,
            "route": "A",
            "legacy_a_passthrough": False,
            "reason_code": _owner.codec.ReasonCode.OK.value,
            "reason": "frozen_a_ready" if a_exec_allowed else "frozen_a_readonly",
            "return_stage": None,
            "lock_mode": state.lock_mode,
            "uses_global_writer_lock": False,
            "input_set_digest": state.live_iset["input_set_digest"],
            "applicable_set_digest": None,
            "scope_ids": list(state.live_iset["scope_ids"]),
            "plan_refs": [],
            "binding_refs": [],
            "frozen_a_boundary": _owner.deepcopy(state.origin.get("frozen_a_boundary")),
            "readiness": state.rdy_payload.get("readiness"),
            "closure_allowed": a_exec_allowed,
            "requires_chapter6_reverification": False,
            "old_done_covers_new_obligations": False,
            "self_done_required": False,
            "stage5_summary": None,
            "readiness_path": (_owner.ch5_b.DEFAULT_READINESS_DIR / f"task-{state.tid}.json").as_posix(),
            "reconciliation_path": (_owner.ch5_b.DEFAULT_RECONCILIATION_DIR / f"task-{state.tid}.json").as_posix(),
            "reconciliation_sha256": state.rdy_payload.get("reconciliation_sha256"),
            "milestone_handoff_paths": state.legacy_handoffs,
            "metrics": {
                "active_elapsed_seconds": elapsed,
                "model_invocation_count": 0,
                "reused": False,
            },
            "diagnostics": [],
            "report_path": None,
            **_owner.INVARIANT_FLAGS,
        },
        state.live_iset,
    )


def _evaluate_frozen_a_gate(_owner, state, ch6_recovery):
    blocked = _gate_frozen_a_authority._verify_frozen_a_write_boundary(_owner, state)
    if blocked is not None:
        return blocked
    blocked = _gate_frozen_a_authority._verify_frozen_a_input_set(_owner, state)
    if blocked is not None:
        return blocked
    blocked = _verify_frozen_a_readiness_payload(_owner, state)
    if blocked is not None:
        return blocked
    blocked = _verify_frozen_a_legacy_obligations(_owner, state)
    if blocked is not None:
        return blocked
    blocked = _verify_frozen_a_execution_eligibility(_owner, state, ch6_recovery)
    if blocked is not None:
        return blocked
    return _complete_frozen_a_gate(_owner, state)
