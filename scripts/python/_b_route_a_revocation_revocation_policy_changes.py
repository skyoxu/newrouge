"""Revocation policy changes."""

from __future__ import annotations

def _verify_closed_policy_revision_boundaries(_owner, root_path, request, operation_id, action, sb):
    if action == "revoke_a_write_compatibility":
        _owner._require(
            sb["a_write_allowed"] is False
            and list(sb["allowed_a_operations"]) == list(_owner.REVOKED_ALLOWED_A_OPERATIONS)
            and request.get("compensates") is None,
            {
                "a_write_allowed": False,
                "allowed_a_operations": list(_owner.REVOKED_ALLOWED_A_OPERATIONS),
                "compensates": None,
            },
            {
                "a_write_allowed": sb["a_write_allowed"],
                "allowed_a_operations": list(sb["allowed_a_operations"]),
                "compensates": request.get("compensates"),
            },
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
            resume_ref=_owner.POLICY_PATH,
        )
    else:
        _owner._require(
            sb["a_write_allowed"] is True
            and list(sb["allowed_a_operations"]) == list(_owner.ACTIVE_A_OPERATIONS),
            {"a_write_allowed": True, "allowed_a_operations": list(_owner.ACTIVE_A_OPERATIONS)},
            {"a_write_allowed": sb["a_write_allowed"], "allowed_a_operations": list(sb["allowed_a_operations"])},
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
            resume_ref=_owner.POLICY_PATH,
        )
        comp = request.get("compensates")
        _owner._require(
            isinstance(comp, dict)
            and type(comp.get("operation_id")) is str
            and bool(comp.get("operation_id"))
            and comp.get("operation_id") != operation_id,
            "valid compensates relation referencing prior revocation operation",
            comp,
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        expected_rel = _owner._extract_compensates_relation(root_path, comp["operation_id"])
        _owner._require(
            comp == expected_rel,
            expected_rel,
            comp,
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            entity_id=operation_id,
            resume_ref=f"docs/planning/b-route/commits/{comp['operation_id']}.json",
        )
