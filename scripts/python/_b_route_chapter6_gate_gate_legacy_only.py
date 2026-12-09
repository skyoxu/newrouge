"""Chapter6 gate gate legacy only."""

from __future__ import annotations

from typing import Any


def _verify_explicit_legacy_cleanliness(_owner, state):
    orphan_diag = _owner._check_orphan_b_readiness_markers(state.root_path, state.tid)
    if orphan_diag is not None:
        return (
            _owner._blocked_result(
                task_id=state.tid,
                operation=state.operation,
                consumer=state.consumer,
                lock_mode=state.lock_mode,
                route="blocked",
                reason_code=orphan_diag["reason_code"],
                reason="orphan_b_route_readiness_marker",
                return_stage="5",
                diagnostics=[orphan_diag],
                started=state.started,
            ),
            None,
        )
    presence = _owner.ch5_b.detect_repo_b_route_presence(state.root_path, state.tid)
    if presence["has_b_traces"]:
        d = _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=state.entity_id,
            expected="zero B-route traces under explicit_not_enabled_a",
            actual={"reasons": presence["reasons"], "return_stage": "3C"},
            resume_ref=_owner.task_resolver.ADR_0040,
        )
        return (
            _owner._blocked_result(
                task_id=state.tid,
                operation=state.operation,
                consumer=state.consumer,
                lock_mode=state.lock_mode,
                route="blocked",
                reason_code=d["reason_code"],
                reason="unexpected_b_route_traces_under_explicit_a",
                return_stage="3C",
                diagnostics=[d],
                started=state.started,
            ),
            None,
        )


def _verify_explicit_legacy_inputs(_owner, state):
    state.live_iset_a: dict[str, Any] | None = None
    if state.expected_input_set_digest is not None:
        state.live_iset_a = _owner.input_set.resolve_input_set(state.root_path, state.tid, operation=state.operation)
        if not state.live_iset_a["ok"] or not state.live_iset_a["stable"]:
            diags = list(state.live_iset_a.get("diagnostics") or [])
            first_code = str(diags[0]["reason_code"]) if diags else _owner.codec.ReasonCode.INPUT_STALE.value
            rstage = state.live_iset_a.get("return_stage") or "3C"
            return (
                _owner._blocked_result(
                    task_id=state.tid,
                    operation=state.operation,
                    consumer=state.consumer,
                    lock_mode=state.lock_mode,
                    route="blocked",
                    reason_code=first_code,
                    reason=f"input_set_blocked:{first_code}",
                    return_stage=rstage,
                    diagnostics=diags,
                    started=state.started,
                ),
                None,
            )
        if state.live_iset_a["input_set_digest"] != state.expected_input_set_digest:
            if state.expected_input_set_snapshot is not None:
                cmp_res = _owner.input_set.compare_input_sets(state.expected_input_set_snapshot, state.live_iset_a)
                diags = list(cmp_res.get("diagnostics") or [])
                rstage = cmp_res.get("return_stage") or "3C"
            else:
                rstage = "3C"
                diags = [
                    _owner._diag(
                        _owner.codec.ReasonCode.INPUT_STALE,
                        stage=_owner.codec.Stage.BUNDLE,
                        entity_id=state.entity_id,
                        expected=state.expected_input_set_digest,
                        actual={"input_set_digest": state.live_iset_a["input_set_digest"], "return_stage": rstage},
                    )
                ]
            return (
                _owner._blocked_result(
                    task_id=state.tid,
                    operation=state.operation,
                    consumer=state.consumer,
                    lock_mode=state.lock_mode,
                    route="explicit_not_enabled_a",
                    reason_code=_owner.codec.ReasonCode.INPUT_STALE.value,
                    reason="input_set_digest_drift",
                    return_stage=rstage,
                    diagnostics=diags,
                    started=state.started,
                ),
                state.live_iset_a,
            )


def _complete_explicit_legacy_gate(_owner, state):
    elapsed = round(max(0.0, _owner.time.monotonic() - state.started), 6)
    return (
        {
            "schema_version": _owner.SCHEMA,
            "ok": True,
            "stable": True,
            "execution_allowed": True,
            "task_id": state.tid,
            "operation": state.operation,
            "consumer": state.consumer,
            "route": "explicit_not_enabled_a",
            "legacy_a_passthrough": True,
            "reason_code": _owner.codec.ReasonCode.OK.value,
            "reason": "explicit_not_enabled_a",
            "return_stage": None,
            "lock_mode": state.lock_mode,
            "uses_global_writer_lock": False,
            "input_set_digest": state.live_iset_a["input_set_digest"] if state.live_iset_a else None,
            "applicable_set_digest": None,
            "scope_ids": list(state.live_iset_a["scope_ids"]) if state.live_iset_a else list(_owner.op_scope.resource_scopes(task_ids=[state.tid])),
            "plan_refs": [],
            "binding_refs": [],
            "readiness": None,
            "closure_allowed": True,
            "requires_chapter6_reverification": False,
            "old_done_covers_new_obligations": False,
            "self_done_required": False,
            "stage5_summary": None,
            "readiness_path": None,
            "reconciliation_path": None,
            "reconciliation_sha256": None,
            "milestone_handoff_paths": [],
            "metrics": {
                "active_elapsed_seconds": elapsed,
                "model_invocation_count": 0,
                "reused": False,
            },
            "diagnostics": [],
            "report_path": None,
            **_owner.INVARIANT_FLAGS,
        },
        state.live_iset_a,
    )


def _evaluate_explicit_legacy_gate(_owner, state):
    blocked = _verify_explicit_legacy_cleanliness(_owner, state)
    if blocked is not None:
        return blocked
    blocked = _verify_explicit_legacy_inputs(_owner, state)
    if blocked is not None:
        return blocked
    return _complete_explicit_legacy_gate(_owner, state)
