"""Exit public gate."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _classify_exit_lease_error(_owner, err):
    if isinstance(err, _owner.codec.CodecError):
        rc_enum = err.diagnostic.reason_code
        diag = err.diagnostic.to_dict()
        is_busy = (
            rc_enum == _owner.codec.ReasonCode.CONFLICT
            and str(err.diagnostic.actual) in ("busy scope", "busy writer", "capability_coordinator_busy")
        )
    elif isinstance(err, ValueError):
        msg = str(err)
        if msg == "capability_coordinator_busy" or "busy" in msg.lower():
            is_busy = True
            rc_enum = _owner.codec.ReasonCode.CONFLICT
            diag = _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.BUNDLE,
                _owner.POLICY_TARGET_SCOPE,
                "available business lease",
                "busy scope",
                _owner.op_scope.STORE,
            )
        elif any(tok in msg.lower() for tok in ("reparse", "outside_repo", "path_invalid", "alias")):
            is_busy = False
            rc_enum = _owner.codec.ReasonCode.UNSAFE_PATH
            diag = _owner._diag(
                _owner.codec.ReasonCode.UNSAFE_PATH,
                _owner.codec.Stage.PATH,
                _owner.POLICY_TARGET_SCOPE,
                "safe business lease path without reparse points",
                msg[:200],
                _owner.op_scope.STORE,
            )
        else:
            is_busy = False
            rc_enum = _owner.codec.ReasonCode.IDENTITY_UNPROVABLE
            diag = _owner._diag(
                _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
                _owner.codec.Stage.BUNDLE,
                _owner.POLICY_TARGET_SCOPE,
                "valid business scope lease state",
                msg[:200],
                _owner.op_scope.STORE,
            )
    else:
        winerr = getattr(err, "winerror", None)
        if winerr in (32, 33):
            is_busy = True
            rc_enum = _owner.codec.ReasonCode.CONFLICT
            diag = _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.BUNDLE,
                _owner.POLICY_TARGET_SCOPE,
                "available business lease",
                "busy scope",
                _owner.op_scope.STORE,
            )
        else:
            is_busy = False
            rc_enum = _owner.codec.ReasonCode.READ_ERROR
            diag = _owner._diag(
                _owner.codec.ReasonCode.READ_ERROR,
                _owner.codec.Stage.PATH,
                _owner.POLICY_TARGET_SCOPE,
                "readable business scope lease directory",
                str(err)[:200],
                _owner.op_scope.STORE,
            )
    return rc_enum, diag, is_busy


def _report_exit_lease_error(_owner, prior_ref, prior_err, prior_eligibility, rc_enum, diag, is_busy):
    if is_busy:
        lease_status = "blocked"
        reconsume_verdict = "rejected_locked"
    elif rc_enum == _owner.codec.ReasonCode.PENDING:
        lease_status = "stale" if prior_eligibility is not None else "blocked"
        reconsume_verdict = "stale" if prior_eligibility is not None else "rejected_pending"
    else:
        lease_status = "stale" if prior_eligibility is not None else "unknown"
        reconsume_verdict = (
            "invalid_prior"
            if prior_err is not None
            else ("stale" if prior_eligibility is not None else "rejected_lease_error")
        )

    diags = [prior_err, diag] if prior_err is not None else [diag]
    invariants = {
        **_owner.STATIC_INVARIANTS,
        "default_b_enabled": False,
        "scope_leases_acquired": False,
    }
    return {
        "schema_version": _owner.SCHEMA_VERSION,
        "ok": False,
        "eligibility_status": lease_status,
        "allowed": False,
        "reason_code": rc_enum.value,
        "lock_contended": is_busy,
        "scope_leases_acquired": False,
        "authority_digest": None,
        "authority_digest_map": None,
        "default_b_enabled": False,
        "story_5_10_recommended_status": "blocked",
        "reconsume": {
            "requested": prior_eligibility is not None,
            "prior_ref": prior_ref,
            "verdict": reconsume_verdict,
            "drifted_fields": [],
        },
        "unmet_conditions": [
            {
                "condition": "shared_business_scope_lease_available",
                "owning_scope": _owner.POLICY_TARGET_SCOPE,
                "next_governance_entrypoint": "b-route-a-exit-gate",
                "reason_code": rc_enum.value,
            }
        ],
        "story_5_10_handoff": {
            "story_5_10_recommended_status": "blocked",
            "next_governance_entrypoint": "b-route-a-exit-gate",
            "remaining_active_a_task_ids": [],
            "remaining_unknown_or_unproven_task_ids": [],
            "unresolved_pending_operation_ids": [],
            "unresolved_legacy_journal_ids": [],
            "requires_live_recheck_at_apply_boundary": True,
            "fixture_result_is_not_live_repo_retirement": True,
            "epic_5_completion_requires_story_5_10": True,
        },
        "diagnostics": diags,
        **_owner.STATIC_INVARIANTS,
        "invariants": invariants,
    }


def evaluate_a_exit_eligibility(_owner, root: Path | str, *, prior_eligibility: dict[str, Any] | str | Path | None, require_scope_leases: bool, _leases_already_held: bool, _inflight_before_candidates: dict[str, bytes] | None) -> dict[str, Any]:
    """Unified read-only A-exit eligibility gate and Story 5.10 apply-boundary re-check API."""
    root_path = _owner.observability._validate_root(root)

    prior_doc: dict[str, _owner.Any] | None = None
    prior_ref: str | None = None
    prior_err: dict[str, _owner.Any] | None = None
    if prior_eligibility is not None:
        prior_doc, prior_ref, prior_err = _owner._load_prior_eligibility(root_path, prior_eligibility)

    try:
        lease_ctx = (
            _owner.op_scope.business_guard(root_path, _owner._lease_scopes(root_path), review_only=True)
            if (require_scope_leases and not _leases_already_held)
            else _owner.nullcontext()
        )
        with lease_ctx:
            return _owner._evaluate_unlocked(
                root_path,
                prior_doc=prior_doc,
                prior_ref=prior_ref,
                prior_err=prior_err,
                scope_leases_acquired=bool(require_scope_leases or _leases_already_held),
                inflight_before_candidates=_inflight_before_candidates,
            )
    except (_owner.codec.CodecError, OSError, ValueError) as err:
        rc_enum, diag, is_busy = _classify_exit_lease_error(_owner, err)

        return _report_exit_lease_error(
            _owner, prior_ref, prior_err, prior_eligibility, rc_enum, diag, is_busy,
        )
