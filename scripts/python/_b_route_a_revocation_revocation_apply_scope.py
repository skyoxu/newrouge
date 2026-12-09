"""Revocation apply scope."""

from __future__ import annotations

from typing import Any


def _reserve_revocation_under_current_scope(
    _owner, root_path, operation_id, extra_targets, action, prior_ref_str, prior_eligibility, gate,
    compensates,
):
    prep = res = None
    before_snap = _owner._protected_state_snapshot(root_path)
    _owner.op_scope.initialize_lock_namespace(root_path)
    lease_scopes = _owner._revocation_scope_ids(root_path)
    lease_failed_gate: dict[str, _owner.Any] | None = None
    try:
        with _owner.op_scope.business_guard(root_path, lease_scopes, review_only=True):
            gate = _owner._evaluate_live_a_exit_eligibility(
                root_path,
                prior_eligibility=prior_eligibility,
                require_scope_leases=True,
                _leases_already_held=True,
            )
            if gate.get("allowed") and gate.get("eligibility_status") == "allowed" and not gate.get("lock_contended"):
                _owner._require(
                    _owner._revocation_scope_ids(root_path) == lease_scopes,
                    lease_scopes,
                    _owner._revocation_scope_ids(root_path),
                    _owner.codec.ReasonCode.INPUT_STALE,
                    entity_id=operation_id,
                )
                request = _owner.build_revocation_request(
                    root_path,
                    operation_id=operation_id,
                    action=action,
                    gate_report=gate,
                    prior_eligibility_ref=prior_ref_str,
                    compensates=compensates,
                    extra_targets=extra_targets,
                )
                req_raw = _owner.projection.serialized(request)
                prep = _owner._run_prepare_or_reserve(
                    root_path, operation_id, req_raw, reserve_only=False, gate_report=gate, _leases_held=True,
                )
                res = _owner._run_prepare_or_reserve(
                    root_path, operation_id, req_raw, reserve_only=True, gate_report=gate, _leases_held=True,
                )
    except (_owner.codec.CodecError, OSError, ValueError) as exc:
        is_busy = (
            (isinstance(exc, _owner.codec.CodecError) and exc.diagnostic.reason_code == _owner.codec.ReasonCode.CONFLICT and str(exc.diagnostic.actual) in ("busy scope", "busy writer"))
            or (isinstance(exc, ValueError) and ("busy" in str(exc).lower() or str(exc) == "capability_coordinator_busy"))
            or (isinstance(exc, OSError) and getattr(exc, "winerror", None) in (32, 33))
        )
        if not is_busy:
            raise
        lease_failed_gate = {
            "allowed": False,
            "eligibility_status": "blocked",
            "lock_contended": True,
            "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
            "default_b_enabled": True,
            "authority_digest": None,
            "unmet_conditions": [],
            "story_5_10_handoff": None,
            "diagnostics": [_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.BUNDLE,
                _owner.TARGET_SCOPE,
                "available business lease",
                "busy scope",
                _owner.op_scope.STORE,
            )],
        }
    return gate, prep, res, before_snap, lease_failed_gate


def _report_blocked_live_revocation_gate(
    _owner, root_path, operation_id, before_pointers, action, gate, before_snap,
):
    completion = _owner.evaluate_story_5_10_completion(root_path)
    after_snap = _owner._protected_state_snapshot(root_path)
    elig_st = gate.get("eligibility_status")
    rev_st = (
        "locked"
        if gate.get("lock_contended")
        else ("stale" if elig_st == "stale" else "blocked_prerequisites_unmet")
    )
    return {
        "schema_version": _owner.REPORT_SCHEMA,
        "mode": "apply",
        "ok": False,
        "action": action,
        "operation_id": operation_id,
        "revocation_status": rev_st,
        "applied": False,
        "published": False,
        "noop": False,
        "reason_code": gate.get("reason_code") or _owner.codec.ReasonCode.CONFLICT.value,
        "eligibility_status": elig_st,
        "gate_allowed": False,
        "lock_contended": bool(gate.get("lock_contended")),
        "default_b_enabled": bool(gate.get("default_b_enabled")),
        "bounded_live_a_preserved": True,
        "code_deleted": False,
        "story_5_10_completed": bool(completion["story_5_10_completed"]),
        "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
        "story_5_10_status": completion["story_5_10_status"],
        "gate_authority_digest": gate.get("authority_digest"),
        "unmet_conditions": list(gate.get("unmet_conditions") or []),
        "story_5_10_handoff": _owner.deepcopy(gate.get("story_5_10_handoff")),
        "completion_truth": completion,
        "diagnostics": list(gate.get("diagnostics") or []),
        "invariants": {
            **_owner.STATIC_SAFETY_INVARIANTS,
            "default_b_enabled": bool(gate.get("default_b_enabled")),
            "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
            "protected_files_unchanged": before_snap == after_snap,
            "publish_pointer_mutated": _owner._pointer_snapshot(root_path) != before_pointers,
        },
    }


def _reserve_bound_policy_compensation(
    _owner, root_path, operation_id, extra_targets, action, prior_ref_str, gate, compensates,
    compensates_operation_id,
):
    if compensates is None:
        _owner._require(
            type(compensates_operation_id) is str and bool(compensates_operation_id.strip()),
            "explicit compensates relation or compensates_operation_id for compensate_a_revocation",
            compensates_operation_id,
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            entity_id=operation_id,
        )
        assert compensates_operation_id is not None
        compensates = _owner._extract_compensates_relation(root_path, compensates_operation_id)
    _owner.op_scope.initialize_lock_namespace(root_path)
    lease_scopes = _owner._revocation_scope_ids(root_path)
    with _owner.op_scope.business_guard(root_path, lease_scopes, review_only=True):
        request = _owner.build_revocation_request(
            root_path,
            operation_id=operation_id,
            action=action,
            gate_report=gate,
            prior_eligibility_ref=prior_ref_str,
            compensates=compensates,
            extra_targets=extra_targets,
        )
        req_raw = _owner.projection.serialized(request)
        prep = _owner._run_prepare_or_reserve(
            root_path, operation_id, req_raw, reserve_only=False, gate_report=gate, _leases_held=True,
        )
        res = _owner._run_prepare_or_reserve(
            root_path, operation_id, req_raw, reserve_only=True, gate_report=gate, _leases_held=True,
        )
    return prep, res
