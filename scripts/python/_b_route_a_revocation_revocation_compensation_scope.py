"""Revocation compensation scope."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _reject_source_or_non_policy_targets(_owner, targets: Any, *, operation_id: str | None) -> None:
    """Strictly forbid using the policy revocation journal to delete or touch source code."""
    if targets is None:
        return
    if not isinstance(targets, (list, tuple)):
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_TYPE,
            "list of governed policy targets",
            type(targets).__name__,
            entity_id=operation_id,
            stage=_owner.codec.Stage.TARGET,
        )
    for item in targets:
        path_val = item.get("path") if isinstance(item, dict) else item
        if type(path_val) is not str or not path_val.strip():
            _owner._fail(
                _owner.codec.ReasonCode.UNSAFE_PATH,
                _owner.POLICY_PATH,
                path_val,
                entity_id=operation_id,
                stage=_owner.codec.Stage.TARGET,
            )
        norm = path_val.replace("\\", "/").strip()
        lower = norm.lower()
        if lower.endswith(_owner.SOURCE_CODE_SUFFIXES) or norm != _owner.POLICY_PATH:
            _owner._fail(
                _owner.codec.ReasonCode.UNSAFE_PATH,
                "governed policy target only (docs/planning/b-route/policy.v1.json); journal never deletes source code",
                norm,
                entity_id=operation_id,
                resume_ref=norm,
                stage=_owner.codec.Stage.TARGET,
            )


def _relation_for(_owner, operation: dict[str, Any]) -> dict[str, Any]:
    return {
        "operation_id": operation["operation_id"],
        "frozen_digest": operation["frozen_digest"],
        "request_raw_digest": operation["request_raw_digest"],
        "effects_digest": _owner.codec.canonical_digest(operation["frozen"]["targets"]),
    }


def _extract_compensates_relation(_owner, root: Path, prior_operation_id: str) -> dict[str, Any]:
    _owner.codec.validate_business_id(prior_operation_id)
    pol_raw, pol_doc = _owner._read_json(root, _owner.POLICY_PATH)
    cat_raw, cat_doc = _owner._read_json(root, _owner.CATALOG_PATH)
    assert pol_raw is not None and isinstance(pol_doc, dict)
    assert cat_raw is not None and isinstance(cat_doc, dict)
    pol_dg = _owner.codec.raw_digest(pol_raw)
    sb = pol_doc.get("switch_boundary") or {}
    _owner._require(
        sb.get("a_write_allowed") is False
        and list(sb.get("allowed_a_operations") or []) == list(_owner.REVOKED_ALLOWED_A_OPERATIONS),
        {"a_write_allowed": False, "allowed_a_operations": list(_owner.REVOKED_ALLOWED_A_OPERATIONS)},
        {"a_write_allowed": sb.get("a_write_allowed"), "allowed_a_operations": sb.get("allowed_a_operations")},
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=prior_operation_id,
        resume_ref=_owner.POLICY_PATH,
    )
    prior_commit_rel = f"docs/planning/b-route/commits/{prior_operation_id}.json"
    prior_commit_raw, prior_commit_doc = _owner._read_json(root, prior_commit_rel)
    assert prior_commit_raw is not None and isinstance(prior_commit_doc, dict)
    checked = _owner.records.validate_record(prior_commit_raw, path=prior_commit_rel)
    if not checked.ok:
        raise _owner.codec.CodecError(checked.diagnostic)
    rcpt_dg = _owner.codec.raw_digest(prior_commit_raw)
    rcpt_targets = prior_commit_doc.get("targets") or []
    _owner._require(
        len(rcpt_targets) == 1
        and rcpt_targets[0].get("path") == _owner.POLICY_PATH
        and rcpt_targets[0].get("after_digest") == pol_dg,
        {"path": _owner.POLICY_PATH, "after_digest": pol_dg},
        rcpt_targets,
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=prior_operation_id,
        resume_ref=prior_commit_rel,
    )
    head_rref = next(
        (
            sh.get("receipt_ref")
            for sh in (cat_doc.get("scope_heads") or [])
            if isinstance(sh, dict) and sh.get("scope_id") == _owner.TARGET_SCOPE
        ),
        None,
    )
    _owner._require(
        isinstance(head_rref, dict)
        and head_rref.get("path") == prior_commit_rel
        and head_rref.get("digest") == rcpt_dg
        and (cat_doc.get("policy_ref") or {}).get("digest") == pol_dg,
        {"policy_head_receipt": prior_commit_rel, "policy_digest": pol_dg},
        head_rref,
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=prior_operation_id,
        resume_ref=_owner.CATALOG_PATH,
    )
    inv = _owner.journal.operation_inventory(root)
    prior_op = next((row for row in inv if row["operation_id"] == prior_operation_id), None)
    prior_op_rel = _owner.journal._operation_ref(prior_operation_id)
    _owner._require(
        prior_op is not None
        and prior_op.get("schema_version") == _owner.OPERATION_SCHEMA
        and prior_op.get("frozen", {}).get("producer") == _owner.PRODUCER
        and prior_op.get("frozen", {}).get("request", {}).get("action") == "revoke_a_write_compatibility"
        and _owner.commit.terminal_valid(root, prior_op)
        and prior_op["frozen"]["targets"][0]["after_raw_digest"] == pol_dg,
        "terminally committed Story 5.10 revoke_a_write_compatibility operation matching current policy head",
        None if prior_op is None else {
            "schema_version": prior_op.get("schema_version"),
            "action": prior_op.get("frozen", {}).get("request", {}).get("action"),
        },
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=prior_operation_id,
        resume_ref=prior_op_rel,
    )
    assert prior_op is not None
    return _owner._relation_for(prior_op)
