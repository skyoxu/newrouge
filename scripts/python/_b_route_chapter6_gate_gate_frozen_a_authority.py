"""Chapter6 gate gate frozen a authority."""

from __future__ import annotations


def _verify_frozen_a_write_boundary(_owner, state):
    state.fab = state.origin.get("frozen_a_boundary") or {}
    state.a_write_allowed = state.fab.get("a_write_allowed", True)
    if state.a_write_allowed is False and (state.operation is None or state.operation not in _owner.task_resolver.A_READ_ONLY_OPERATIONS):
        d = _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=state.entity_id,
            expected={"a_write_allowed": True, "route_required": "B"},
            actual={"operation": state.operation, "a_write_allowed": False, "route_required": "B"},
            resume_ref=_owner.task_resolver.POLICY_PATH,
        )
        return (
            _owner._blocked_result(
                task_id=state.tid,
                operation=state.operation,
                consumer=state.consumer,
                lock_mode=state.lock_mode,
                route="blocked",
                reason_code=_owner.codec.ReasonCode.CONFLICT.value,
                reason="frozen_a_write_revoked",
                return_stage="3C",
                diagnostics=[d],
                started=state.started,
                route_required="B",
                extra={"frozen_a_boundary": _owner.deepcopy(state.fab)},
            ),
            None,
        )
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


def _verify_frozen_a_input_set(_owner, state):
    state.live_iset = (
        _owner.deepcopy(state._preverified_iset)
        if (
            type(state._preverified_iset) is dict
            and state._preverified_iset.get("ok") is True
            and state._preverified_iset.get("applicable_set_digest") == state.origin.get("applicable_set_digest")
        )
        else _owner.input_set.resolve_input_set(state.root_path, state.tid, operation=state.operation)
    )
    if not state.live_iset["ok"] or not state.live_iset["stable"] or not state.live_iset["valid_input_set"] or state.live_iset["route"] != "A":
        diags = list(state.live_iset.get("diagnostics") or [])
        if not diags:
            diags = [
                _owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=state.entity_id,
                    expected="valid frozen A InputSet",
                    actual={"route": state.live_iset.get("route"), "return_stage": "3C"},
                )
            ]
        first_code = str(diags[0]["reason_code"])
        rstage = state.live_iset.get("return_stage") or _owner._extract_return_stage_from_diag(diags[0], default="3C")
        return (
            _owner._blocked_result(
                task_id=state.tid,
                operation=state.operation,
                consumer=state.consumer,
                lock_mode=state.lock_mode,
                route="blocked",
                reason_code=first_code,
                reason=f"frozen_a_input_set_blocked:{first_code}",
                return_stage=rstage,
                diagnostics=diags,
                started=state.started,
            ),
            None,
        )
    if state.expected_input_set_digest is not None and state.live_iset["input_set_digest"] != state.expected_input_set_digest:
        if state.expected_input_set_snapshot is not None:
            cmp_res = _owner.input_set.compare_input_sets(state.expected_input_set_snapshot, state.live_iset)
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
                    actual={"input_set_digest": state.live_iset["input_set_digest"], "return_stage": rstage},
                )
            ]
        return (
            _owner._blocked_result(
                task_id=state.tid,
                operation=state.operation,
                consumer=state.consumer,
                lock_mode=state.lock_mode,
                route="A",
                reason_code=_owner.codec.ReasonCode.INPUT_STALE.value,
                reason="frozen_a_input_set_drift",
                return_stage=rstage,
                diagnostics=diags,
                started=state.started,
            ),
            state.live_iset,
        )
