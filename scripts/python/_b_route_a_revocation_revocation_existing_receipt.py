"""Revocation existing receipt."""

from __future__ import annotations

from pathlib import Path


def _read_checked_existing_revocation_receipt(_owner, commit_rel, operation_id, root, action):
    rcpt_raw, rcpt_doc = _owner._read_json(root, commit_rel)
    pol_raw, pol_doc = _owner._read_json(root, _owner.POLICY_PATH)
    cat_raw, cat_doc = _owner._read_json(root, _owner.CATALOG_PATH)
    assert rcpt_raw is not None and pol_raw is not None and cat_raw is not None
    if not (
        _owner.records.validate_record(rcpt_raw, path=commit_rel).ok
        and _owner.records.validate_record(pol_raw, path=_owner.POLICY_PATH).ok
        and _owner.records.validate_record(cat_raw, path=_owner.CATALOG_PATH).ok
        and isinstance(rcpt_doc, dict)
        and isinstance(pol_doc, dict)
        and isinstance(cat_doc, dict)
    ):
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            "valid Story 5.10 receipt matching live policy and catalog",
            commit_rel,
            entity_id=operation_id,
            resume_ref=commit_rel,
        )
    pol_dg = _owner.codec.raw_digest(pol_raw)
    rcpt_dg = _owner.codec.raw_digest(rcpt_raw)
    targets = rcpt_doc.get("targets") or []
    sb = pol_doc.get("switch_boundary") or {}
    head_rref = next(
        (
            sh.get("receipt_ref")
            for sh in (cat_doc.get("scope_heads") or [])
            if isinstance(sh, dict) and sh.get("scope_id") == _owner.TARGET_SCOPE
        ),
        None,
    )
    expected_action_state = (
        (
            int(pol_doc.get("policy_revision") or 0) >= 3
            and sb.get("a_write_allowed") is False
            and list(sb.get("allowed_a_operations") or []) == list(_owner.REVOKED_ALLOWED_A_OPERATIONS)
        )
        if action == "revoke_a_write_compatibility"
        else (
            int(pol_doc.get("policy_revision") or 0) >= 4
            and sb.get("a_write_allowed") is True
            and list(sb.get("allowed_a_operations") or []) == list(_owner.ACTIVE_A_OPERATIONS)
        )
    )
    return cat_doc, pol_dg, rcpt_dg, targets, head_rref, expected_action_state


def _verify_exact_existing_revocation_noop(
    _owner, commit_rel, operation_id, cat_doc, pol_dg, rcpt_dg, targets, head_rref,
    expected_action_state,
):
    valid_noop = (
        len(targets) == 1
        and targets[0].get("path") == _owner.POLICY_PATH
        and targets[0].get("after_digest") == pol_dg
        and (cat_doc.get("policy_ref") or {}).get("digest") == pol_dg
        and isinstance(head_rref, dict)
        and head_rref.get("path") == commit_rel
        and head_rref.get("digest") == rcpt_dg
        and expected_action_state
    )
    if not valid_noop:
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            "matching Story 5.10 revocation receipt sealing current live policy.v1.json",
            commit_rel,
            entity_id=operation_id,
            resume_ref=commit_rel,
        )
    return True


def _check_existing_receipt_collision_or_clean_noop(_owner, root: Path, operation_id: str, action: str, *, allow_clean_clone_noop: bool) -> bool:
    """Inspect docs/planning/b-route/commits/<operation_id>.json before any pending write."""
    commit_rel = f"docs/planning/b-route/commits/{operation_id}.json"
    commit_path = _owner.journal._operation_path(root, commit_rel)
    if not _owner.os.path.lexists(commit_path):
        return False
    if not allow_clean_clone_noop or operation_id == "OP-b-route-default-switch-58":
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            "unused governed Story 5.10 operation_id without existing receipt collision",
            commit_rel,
            entity_id=operation_id,
            resume_ref=commit_rel,
        )
    cat_doc, pol_dg, rcpt_dg, targets, head_rref, expected_action_state = _read_checked_existing_revocation_receipt(
        _owner, commit_rel, operation_id, root, action,
    )
    return _verify_exact_existing_revocation_noop(
        _owner, commit_rel, operation_id, cat_doc, pol_dg, rcpt_dg, targets, head_rref,
        expected_action_state,
    )
