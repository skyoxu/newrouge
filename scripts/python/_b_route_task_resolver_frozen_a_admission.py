"""Task resolver frozen a admission."""

from __future__ import annotations


def _validate_frozen_a_admission(_owner, state):
    state.non_overlapping_ops = _owner._check_unapplied_overlap(
        state.unapplied_ops,
        task_business_scopes=set(_owner.op_scope.resource_scopes(task_ids=[state.task_id])),
        owning_scope_ids=set(),
    )

    # 2. Zero residual B references or free-text exemption labels on Task rows.
    if state.task_b_traces or state.task_na_labels:
        _owner._fail(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected="zero residual B references or exemption labels for frozen-A candidate",
            actual={
                "residual_b_traces": state.task_b_traces,
                "non_authoritative_labels": state.task_na_labels,
                "route_required": "B",
            },
            resume_ref=_owner.ORIGINS_PATH,
        )

    # 3. Verify policy.switch_boundary allowed_a_operations and a_write_allowed.
    state.switch = state.policy["switch_boundary"]
    state.allowed_a_ops = list(state.switch["allowed_a_operations"])
    state.a_write_allowed = state.switch["a_write_allowed"]
    if not state.allowed_a_ops:
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected={"allowed_a_operations": "nonempty", "route_required": "B"},
            actual={"allowed_a_operations": state.allowed_a_ops, "a_write_allowed": state.a_write_allowed},
            resume_ref=_owner.POLICY_PATH,
        )
    if state.operation is not None:
        if not state.a_write_allowed and state.operation not in _owner.A_READ_ONLY_OPERATIONS:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.task_id),
                expected={"a_write_allowed": True, "route_required": "B"},
                actual={"operation": state.operation, "a_write_allowed": False, "route_required": "B"},
                resume_ref=_owner.POLICY_PATH,
            )
        candidate_ops = _owner.A_OPERATION_ALIASES.get(state.operation, (state.operation,))
        if state.operation not in ("inspect", "read") and not any(alias in state.allowed_a_ops for alias in candidate_ops):
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.task_id),
                expected={"allowed_a_operations": state.allowed_a_ops, "route_required": "B"},
                actual={"operation": state.operation, "a_write_allowed": state.a_write_allowed, "route_required": "B"},
                resume_ref=_owner.POLICY_PATH,
            )

    # 4. Require readable, live-verified policy.frozen_a_refs (and origins.frozen_legacy_refs).
    state.frozen_a_refs = state.policy["frozen_a_refs"]
    if not state.frozen_a_refs:
        _owner._fail(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected="nonempty readable policy.frozen_a_refs proving frozen A baseline",
            actual={"frozen_a_refs": [], "route_required": "B"},
            resume_ref=_owner.POLICY_PATH,
        )

    for legacy_ref in state.origins["frozen_legacy_refs"]:
        _owner.preflight.owned(legacy_ref, state.observations)
