"""Dual policy boundary."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _inspect_dual_path_switch_record(_owner, policy_doc, root, diagnostics):
    default_route = None
    a_write_allowed = None
    if isinstance(policy_doc, dict) and isinstance(policy_doc.get("switch_boundary"), dict):
        sb = policy_doc["switch_boundary"]
        default_route = sb.get("default_route")
        a_write_allowed = sb.get("a_write_allowed")

    policy_raw_digest: str | None = None
    try:
        policy_raw = _owner.reward_core._safe_read_bytes(root, "docs/planning/b-route/policy.v1.json", allow_logs=False)
        policy_raw_digest = _owner.codec.raw_digest(policy_raw)
    except (OSError, ValueError):
        policy_raw_digest = None

    switch_commit_valid = False
    switch_commit_digest: str | None = None
    try:
        commit_path = _owner.reward_core._safe_path(root, _owner.POST_58_SWITCH_COMMIT_REL, allow_logs=False)
        if _owner.os.path.lexists(commit_path):
            if not commit_path.is_file():
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.UNSAFE_PATH,
                    _owner.codec.Stage.PATH,
                    _owner.POST_58_SWITCH_COMMIT_REL,
                    "regular non-reparse Story 5.8 switch commit JSON",
                    "not_a_regular_file",
                    _owner.POST_58_SWITCH_COMMIT_REL,
                ))
            else:
                commit_raw = commit_path.read_bytes()
                commit_doc = _owner.codec.strict_json_loads(commit_raw)
                if isinstance(commit_doc, dict) and commit_doc.get("operation_id") == "OP-b-route-default-switch-58":
                    switch_commit_valid = True
                    switch_commit_digest = _owner.codec.raw_digest(commit_raw)
                else:
                    diagnostics.append(_owner._diag(
                        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
                        _owner.codec.Stage.CONTENT,
                        _owner.POST_58_SWITCH_COMMIT_REL,
                        "JSON object with operation_id='OP-b-route-default-switch-58'",
                        commit_doc.get("operation_id") if isinstance(commit_doc, dict) else type(commit_doc).__name__,
                        _owner.POST_58_SWITCH_COMMIT_REL,
                    ))
    except (OSError, ValueError, _owner.codec.CodecError) as exc:
        if isinstance(exc, _owner.codec.CodecError):
            diagnostics.append(exc.diagnostic.to_dict())
        else:
            diagnostics.append(_owner._diag(
                _owner.reward_core._classify_read_exc(exc),
                _owner.codec.Stage.PATH,
                _owner.POST_58_SWITCH_COMMIT_REL,
                "readable non-reparse Story 5.8 switch commit JSON",
                str(exc)[:200],
                _owner.POST_58_SWITCH_COMMIT_REL,
            ))
    return default_route, a_write_allowed, policy_raw_digest, switch_commit_valid, switch_commit_digest


def _verify_dual_path_switch_boundary(
    _owner, default_route, a_write_allowed, policy_raw_digest, switch_commit_valid, switch_commit_digest,
    diagnostics, catalog_doc,
):
    policy_ref_digest_matches = False
    scope_head_matches = False
    if isinstance(catalog_doc, dict):
        pref = catalog_doc.get("policy_ref")
        if (
            isinstance(pref, dict)
            and policy_raw_digest is not None
            and pref.get("digest") == policy_raw_digest
        ):
            policy_ref_digest_matches = True
        for sh in catalog_doc.get("scope_heads") or []:
            if not isinstance(sh, dict):
                continue
            if sh.get("scope_id") != "policy:default":
                continue
            rref = sh.get("receipt_ref")
            if (
                isinstance(rref, dict)
                and rref.get("path") == _owner.POST_58_SWITCH_COMMIT_REL
                and switch_commit_digest is not None
                and rref.get("digest") == switch_commit_digest
            ):
                scope_head_matches = True
                break

    governed_switch_valid = switch_commit_valid and policy_ref_digest_matches and scope_head_matches

    if default_route == "A":
        default_b_enabled = False
    elif default_route == "B":
        if governed_switch_valid:
            default_b_enabled = True
        else:
            default_b_enabled = False
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                "docs/planning/b-route/policy.v1.json",
                "default_route='A' pre-5.8 or governed post-5.8 OP-b-route-default-switch-58 commit matching catalog policy_ref.digest and policy:default scope_head receipt_ref.digest",
                {
                    "default_route": default_route,
                    "switch_commit_valid": switch_commit_valid,
                    "policy_ref_digest_matches": policy_ref_digest_matches,
                    "scope_head_matches": scope_head_matches,
                },
                "docs/planning/b-route/policy.v1.json",
            ))
    else:
        default_b_enabled = False
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.SCHEMA_MISMATCH,
            _owner.codec.Stage.CONTENT,
            "docs/planning/b-route/policy.v1.json",
            "switch_boundary.default_route in {'A', 'B'}",
            default_route,
            "docs/planning/b-route/policy.v1.json",
        ))

    return default_b_enabled, {
        "default_route": default_route,
        "a_write_allowed": a_write_allowed,
        "default_b_enabled": default_b_enabled,
        "post_58_switch_commit_present": governed_switch_valid,
    }


def _inspect_live_policy_and_switch_boundary(_owner, root: Path, policy_doc: dict[str, Any] | None, catalog_doc: dict[str, Any] | None, diagnostics: list[dict[str, Any]]) -> tuple[bool, dict[str, Any]]:
    default_route, a_write_allowed, policy_raw_digest, switch_commit_valid, switch_commit_digest = _inspect_dual_path_switch_record(
        _owner, policy_doc, root, diagnostics,
    )

    return _verify_dual_path_switch_boundary(
        _owner, default_route, a_write_allowed, policy_raw_digest, switch_commit_valid,
        switch_commit_digest, diagnostics, catalog_doc,
    )
