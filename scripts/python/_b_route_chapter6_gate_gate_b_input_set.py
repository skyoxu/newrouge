"""Chapter6 gate gate b input set."""

from __future__ import annotations


def _observe_gate_b_input_set(_owner, state):
    state.live_iset = (
        _owner.deepcopy(state._preverified_iset)
        if (
            type(state._preverified_iset) is dict
            and state._preverified_iset.get("ok") is True
            and state._preverified_iset.get("applicable_set_digest") == state.origin.get("applicable_set_digest")
        )
        else _owner.input_set.resolve_input_set(state.root_path, state.tid, operation=state.operation)
    )
    if not state.live_iset["ok"] or not state.live_iset["stable"] or not state.live_iset["valid_input_set"] or state.live_iset["route"] != "B":
        diags = list(state.live_iset.get("diagnostics") or [])
        if not diags:
            diags = [
                _owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=state.entity_id,
                    expected="valid B-route InputSet",
                    actual={"route": state.live_iset.get("route"), "return_stage": "5"},
                )
            ]
        first_code = str(diags[0]["reason_code"])
        rstage = state.live_iset.get("return_stage") or _owner._extract_return_stage_from_diag(diags[0], default="5")
        return (
            _owner._blocked_result(
                task_id=state.tid,
                operation=state.operation,
                consumer=state.consumer,
                lock_mode=state.lock_mode,
                route="B",
                reason_code=first_code,
                reason=f"input_set_blocked:{first_code}",
                return_stage=rstage,
                diagnostics=diags,
                started=state.started,
                extra={
                    "applicable_set_digest": state.origin["applicable_set_digest"],
                    "plan_refs": _owner.deepcopy(state.origin["plan_refs"]),
                    "binding_refs": _owner.deepcopy(state.origin["binding_refs"]),
                },
            ),
            None,
        )


def _verify_expected_b_input_set(_owner, state):
    if state.expected_input_set_digest is not None and state.live_iset["input_set_digest"] != state.expected_input_set_digest:
        if state.expected_input_set_snapshot is not None:
            cmp_res = _owner.input_set.compare_input_sets(state.expected_input_set_snapshot, state.live_iset)
            diags = list(cmp_res.get("diagnostics") or [])
            rstage = cmp_res.get("return_stage") or "5"
            invalidated = list(cmp_res.get("invalidated_items") or [])
        else:
            rstage = "5"
            invalidated = []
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
                route="B",
                reason_code=_owner.codec.ReasonCode.INPUT_STALE.value,
                reason="input_set_digest_drift",
                return_stage=rstage,
                diagnostics=diags,
                started=state.started,
                extra={
                    "input_set_digest": state.live_iset["input_set_digest"],
                    "expected_input_set_digest": state.expected_input_set_digest,
                    "invalidated_items": invalidated,
                    "applicable_set_digest": state.origin["applicable_set_digest"],
                    "scope_ids": list(state.live_iset["scope_ids"]),
                    "plan_refs": _owner.deepcopy(state.origin["plan_refs"]),
                    "binding_refs": _owner.deepcopy(state.origin["binding_refs"]),
                },
            ),
            state.live_iset,
        )


def _verify_governed_b_obligations(_owner, state):
    try:
        state.stage5_summary, state.live_reverification = _owner._validate_stage5_bindings_for_gate(state.root_path, state.tid, state.origin)
    except _owner.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        if d.get("entity_id") is None:
            d["entity_id"] = state.entity_id
        rstage = _owner._extract_return_stage_from_diag(d, default="5")
        return (
            _owner._blocked_result(
                task_id=state.tid,
                operation=state.operation,
                consumer=state.consumer,
                lock_mode=state.lock_mode,
                route="B",
                reason_code=d["reason_code"],
                reason=f"stage5_obligations_blocked:{d['reason_code']}",
                return_stage=rstage,
                diagnostics=[d],
                started=state.started,
                extra={
                    "input_set_digest": state.live_iset["input_set_digest"],
                    "applicable_set_digest": state.origin["applicable_set_digest"],
                    "scope_ids": list(state.live_iset["scope_ids"]),
                    "plan_refs": _owner.deepcopy(state.origin["plan_refs"]),
                    "binding_refs": _owner.deepcopy(state.origin["binding_refs"]),
                },
            ),
            state.live_iset,
        )
