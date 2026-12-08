"""Switch policy."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _assemble_candidate_policy_image(
    _owner, root_path, current_policy_doc, cur_rev, target_default_route, ops, a_write_allowed,
):
    adr_raw = _owner._read_bytes(root_path, _owner.ADR_0040_PATH)
    assert adr_raw is not None
    ev_raw = _owner._read_bytes(root_path, _owner.REWARD_DUAL_PATH_EVIDENCE_PATH)
    assert ev_raw is not None

    authority_refs: list[dict[str, _owner.Any]] = [
        {
            "owner": "adr",
            "ref": _owner.ADR_0040_PATH,
            "files": [
                {
                    "path": _owner.ADR_0040_PATH,
                    "raw_digest": _owner.codec.raw_digest(adr_raw),
                }
            ],
        },
        {
            "owner": "authority",
            "ref": _owner.REWARD_DUAL_PATH_EVIDENCE_PATH,
            "files": [
                {
                    "path": _owner.REWARD_DUAL_PATH_EVIDENCE_PATH,
                    "raw_digest": _owner.codec.raw_digest(ev_raw),
                }
            ],
        },
    ]
    candidate = {
        "schema_version": _owner.CONTRACT_VERSION,
        "policy_id": current_policy_doc["policy_id"],
        "policy_revision": cur_rev + 1,
        "switch_boundary": {
            "default_route": target_default_route,
            "a_write_allowed": bool(a_write_allowed),
            "allowed_a_operations": ops,
            "authority_refs": authority_refs,
        },
        "frozen_a_refs": _owner.deepcopy(current_policy_doc["frozen_a_refs"]),
    }
    return candidate


def compute_rehearsal_binding_digest(_owner, candidate_policy: dict[str, Any], *, target_scope: str, contract_version: str) -> str:
    """Bind rehearsal eligibility to canonical candidate policy, target scope, and contract version."""
    return _owner.codec.canonical_digest({
        "candidate_policy": candidate_policy,
        "target_scope": target_scope,
        "contract_version": contract_version,
    })


def build_candidate_policy(_owner, root: Path | str, *, current_policy_doc: dict[str, Any] | None, target_default_route: str, a_write_allowed: bool, allowed_a_operations: list[str] | tuple[str, ...] | None) -> dict[str, Any]:
    """Construct canonical candidate policy.v1.json advancing policy_revision by +1."""
    root_path = _owner.Path(root).resolve()
    if current_policy_doc is None:
        _, current_policy_doc = _owner._read_json(root_path, _owner.POLICY_PATH)
    _owner._require(
        isinstance(current_policy_doc, dict)
        and current_policy_doc.get("schema_version") == _owner.CONTRACT_VERSION,
        _owner.CONTRACT_VERSION,
        None if not isinstance(current_policy_doc, dict) else current_policy_doc.get("schema_version"),
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        resume_ref=_owner.POLICY_PATH,
    )
    assert isinstance(current_policy_doc, dict)
    cur_rev = current_policy_doc.get("policy_revision")
    _owner._require(
        type(cur_rev) is int and cur_rev >= 1,
        "positive integer policy_revision",
        cur_rev,
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        resume_ref=_owner.POLICY_PATH,
    )
    _owner._require(
        target_default_route in ("A", "B"),
        "default_route in ('A', 'B')",
        target_default_route,
        _owner.codec.ReasonCode.INVALID_ENUM,
    )
    cur_sb = current_policy_doc.get("switch_boundary") or {}
    ops = list(allowed_a_operations if allowed_a_operations is not None else cur_sb.get("allowed_a_operations") or _owner.ALLOWED_A_OPERATIONS)

    candidate = _assemble_candidate_policy_image(
        _owner, root_path, current_policy_doc, cur_rev, target_default_route, ops, a_write_allowed,
    )
    checked = _owner.records.validate_record(candidate, path=_owner.POLICY_PATH)
    if not checked.ok:
        raise _owner.codec.CodecError(checked.diagnostic)
    return candidate


def _policy_scope_ids(_owner) -> list[str]:
    return sorted({_owner.TARGET_SCOPE, *_owner.op_scope.resource_scopes(target_paths=[_owner.POLICY_PATH])})
