"""Revocation apply."""

from __future__ import annotations

from _b_route_a_revocation_revocation_apply_existing import _recover_pending_revocation_intent
from _b_route_a_revocation_revocation_apply_existing import _report_published_revocation_noop
from _b_route_a_revocation_revocation_apply_existing import _resume_existing_revocation_publication
from _b_route_a_revocation_revocation_apply_existing import _verify_existing_revocation_producer_and_intent
from _b_route_a_revocation_revocation_apply_scope import _report_blocked_live_revocation_gate
from _b_route_a_revocation_revocation_apply_scope import _reserve_bound_policy_compensation
from _b_route_a_revocation_revocation_apply_scope import _reserve_revocation_under_current_scope
from pathlib import Path
from typing import Any


def _publish_revocation_and_read_completion(
    _owner, root_path, operation_id, before_pointers, action, gate, prep, res,
):
    _owner.commit.execute(root_path, operation_id=operation_id, stage="apply")
    _owner.commit.execute(root_path, operation_id=operation_id, stage="verify")
    committed = _owner.commit.execute(root_path, operation_id=operation_id, stage="publish")
    completion = _owner.evaluate_story_5_10_completion(root_path)
    return {
        "schema_version": _owner.REPORT_SCHEMA,
        "mode": "apply",
        "ok": True,
        "action": action,
        "operation_id": operation_id,
        "revocation_status": (
            "policy_revoked_committed" if action == "revoke_a_write_compatibility" else "policy_compensation_committed"
        ),
        "applied": True,
        "published": bool(committed.get("published")),
        "noop": bool(committed.get("noop")),
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "policy_revision": prep["policy_revision"],
        "gate_authority_digest": prep["gate_authority_digest"],
        "gate_report": gate,
        "applicable_lease_scopes": prep["applicable_lease_scopes"],
        "receipt_path": f"docs/planning/b-route/commits/{operation_id}.json",
        "prepare_result": prep,
        "reserve_result": res,
        "commit_result": committed,
        "story_5_10_completed": bool(completion["story_5_10_completed"]),
        "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
        "story_5_10_status": completion["story_5_10_status"],
        "completion_truth": completion,
        "diagnostics": [],
        "invariants": {
            **_owner.STATIC_SAFETY_INVARIANTS,
            "a_write_compatibility_retired": bool(completion["a_write_compatibility_retired"]),
            "publish_pointer_mutated": _owner._pointer_snapshot(root_path) != before_pointers,
        },
    }


def apply_a_revocation(_owner, root: Path | str, *, operation_id: str, action: str, prior_eligibility: dict[str, Any] | str | Path | None, compensates: dict[str, Any] | None, compensates_operation_id: str | None, extra_targets: list[Any] | None) -> dict[str, Any]:
    """Apply governed policy revocation or policy-only compensation under real-time 5.9 gate + shared leases."""
    root_path = _owner.observability._validate_root(root)
    _owner.codec.validate_business_id(operation_id)
    _owner._reject_source_or_non_policy_targets(extra_targets, operation_id=operation_id)
    before_pointers = _owner._pointer_snapshot(root_path)

    # 1. Cross-type collision & idempotent/interrupted operation handling BEFORE any pending write.
    inv = _owner.journal.operation_inventory(root_path)
    existing = next((row for row in inv if row["operation_id"] == operation_id), None)
    if existing is not None:
        local_intent = _verify_existing_revocation_producer_and_intent(
            _owner, root_path, operation_id, existing, action,
        )
        if local_intent is not None and _owner.commit.terminal_valid(root_path, existing, local_intent):
            return _resume_existing_revocation_publication(
                _owner, root_path, operation_id, before_pointers, existing, action,
            )
        return _recover_pending_revocation_intent(
            _owner, root_path, operation_id, before_pointers, existing, action,
        )

    if _owner._check_existing_receipt_collision_or_clean_noop(
        root_path, operation_id, action, allow_clean_clone_noop=True,
    ):
        return _report_published_revocation_noop(_owner, root_path, operation_id, before_pointers, action)

    # 2. Real-time Story 5.9 gate re-verification + prepare + reserve under ONE continuous shared scope lease.
    prior_ref_str = str(prior_eligibility) if isinstance(prior_eligibility, (str, _owner.Path)) else None
    gate: dict[str, _owner.Any] | None = None
    if action == "revoke_a_write_compatibility":
        gate, prep, res, before_snap, lease_failed_gate = _reserve_revocation_under_current_scope(
            _owner, root_path, operation_id, extra_targets, action, prior_ref_str, prior_eligibility,
            gate, compensates,
        )
        if lease_failed_gate is not None:
            gate = lease_failed_gate
        assert gate is not None
        if not gate.get("allowed") or gate.get("eligibility_status") != "allowed" or gate.get("lock_contended"):
            return _report_blocked_live_revocation_gate(
                _owner, root_path, operation_id, before_pointers, action, gate, before_snap,
            )
    else:
        (prep, res) = _reserve_bound_policy_compensation(
            _owner, root_path, operation_id, extra_targets, action, prior_ref_str, gate,
            compensates, compensates_operation_id,
        )

    return _publish_revocation_and_read_completion(
        _owner, root_path, operation_id, before_pointers, action, gate, prep, res,
    )
