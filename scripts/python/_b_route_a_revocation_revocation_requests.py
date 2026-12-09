"""Revocation requests."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _assemble_bound_revocation_request(
    _owner, operation_id, policy_raw, origins_raw, catalog_raw, candidate_policy, action, prior_digest,
    prior_eligibility_ref, gate_report, compensates,
):
    if action == "revoke_a_write_compatibility":
        _owner._require(
            isinstance(gate_report, dict)
            and gate_report.get("eligibility_status") == "allowed"
            and gate_report.get("allowed") is True
            and type(gate_report.get("authority_digest")) is str,
            "live Story 5.9 eligibility_status=='allowed' with authority_digest",
            None if not isinstance(gate_report, dict) else gate_report.get("eligibility_status"),
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=operation_id,
        )
        gate_binding = {
            "eligibility_status": "allowed",
            "authority_digest": gate_report["authority_digest"],
            "prior_eligibility_ref": prior_eligibility_ref,
            "prior_eligibility_digest": prior_digest,
        }
    else:
        authority_dg = (
            gate_report["authority_digest"]
            if isinstance(gate_report, dict) and type(gate_report.get("authority_digest")) is str
            else _owner.codec.canonical_digest({
                "policy_raw_digest": _owner.codec.raw_digest(policy_raw),
                "origins_raw_digest": _owner.codec.raw_digest(origins_raw),
                "catalog_raw_digest": _owner.codec.raw_digest(catalog_raw),
            })
        )
        gate_binding = {
            "eligibility_status": "compensation_reviewed",
            "authority_digest": authority_dg,
            "prior_eligibility_ref": prior_eligibility_ref,
            "prior_eligibility_digest": prior_digest,
        }

    request = {
        "schema_version": _owner.REQUEST_SCHEMA,
        "producer": _owner.PRODUCER,
        "operation_id": operation_id,
        "action": action,
        "target_scope": _owner.TARGET_SCOPE,
        "contract_version": _owner.CONTRACT_VERSION,
        "candidate_policy": candidate_policy,
        "candidate_policy_digest": _owner.codec.canonical_digest(candidate_policy),
        "expected_before": {
            "policy_raw_digest": _owner.codec.raw_digest(policy_raw),
            "origins_raw_digest": _owner.codec.raw_digest(origins_raw),
            "catalog_raw_digest": _owner.codec.raw_digest(catalog_raw),
        },
        "gate_binding": gate_binding,
        "compensates": compensates,
    }
    _owner.journal.validate_operation_request(request)
    return request


def build_revocation_candidate_policy(_owner, root: Path | str, *, current_policy_doc: dict[str, Any] | None, action: str) -> dict[str, Any]:
    """Construct canonical candidate policy.v1.json advancing policy_revision by +1."""
    root_path = _owner.observability._validate_root(root)
    if current_policy_doc is None:
        _, current_policy_doc = _owner._read_json(root_path, _owner.POLICY_PATH)
    _owner._require(
        isinstance(current_policy_doc, dict) and current_policy_doc.get("schema_version") == _owner.CONTRACT_VERSION,
        _owner.CONTRACT_VERSION,
        None if not isinstance(current_policy_doc, dict) else current_policy_doc.get("schema_version"),
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        resume_ref=_owner.POLICY_PATH,
    )
    assert isinstance(current_policy_doc, dict)
    cur_rev = current_policy_doc.get("policy_revision")
    _owner._require(
        type(cur_rev) is int and cur_rev >= 2,
        "policy_revision >= 2 after Story 5.8 default-B switch",
        cur_rev,
        _owner.codec.ReasonCode.CONFLICT,
        resume_ref=_owner.POLICY_PATH,
    )
    _owner._require(
        action in ("revoke_a_write_compatibility", "compensate_a_revocation"),
        ("revoke_a_write_compatibility", "compensate_a_revocation"),
        action,
        _owner.codec.ReasonCode.INVALID_ENUM,
    )
    cur_sb = current_policy_doc.get("switch_boundary") or {}
    _owner._require(
        isinstance(cur_sb, dict) and cur_sb.get("default_route") == "B",
        "default_route == 'B'",
        None if not isinstance(cur_sb, dict) else cur_sb.get("default_route"),
        _owner.codec.ReasonCode.CONFLICT,
        resume_ref=_owner.POLICY_PATH,
    )
    if action == "revoke_a_write_compatibility":
        target_a_write = False
        target_ops = list(_owner.REVOKED_ALLOWED_A_OPERATIONS)
    else:
        target_a_write = True
        target_ops = list(_owner.ACTIVE_A_OPERATIONS)

    # Preserve all live verified authority_refs (including ADR-0040, reward evidence, closure proofs).
    authority_refs = _owner.deepcopy(cur_sb.get("authority_refs") or [])
    candidate = {
        "schema_version": _owner.CONTRACT_VERSION,
        "policy_id": current_policy_doc["policy_id"],
        "policy_revision": cur_rev + 1,
        "switch_boundary": {
            "default_route": "B",
            "a_write_allowed": target_a_write,
            "allowed_a_operations": target_ops,
            "authority_refs": authority_refs,
        },
        "frozen_a_refs": _owner.deepcopy(current_policy_doc["frozen_a_refs"]),
    }
    checked = _owner.records.validate_record(candidate, path=_owner.POLICY_PATH)
    if not checked.ok:
        raise _owner.codec.CodecError(checked.diagnostic)
    return candidate


def build_revocation_request(_owner, root: Path | str, *, operation_id: str, action: str, gate_report: dict[str, Any] | None, prior_eligibility_ref: str | None, compensates: dict[str, Any] | None, candidate_policy: dict[str, Any] | None, extra_targets: list[Any] | None) -> dict[str, Any]:
    """Build a schema-valid reviewed Story 5.10 policy revocation or compensation request."""
    root_path = _owner.observability._validate_root(root)
    _owner.codec.validate_business_id(operation_id)
    _owner._reject_source_or_non_policy_targets(extra_targets, operation_id=operation_id)

    policy_raw, policy_doc = _owner._read_json(root_path, _owner.POLICY_PATH)
    origins_raw, _ = _owner._read_json(root_path, _owner.ORIGINS_PATH)
    catalog_raw, _ = _owner._read_json(root_path, _owner.CATALOG_PATH)
    assert policy_raw is not None and origins_raw is not None and catalog_raw is not None

    if candidate_policy is None:
        candidate_policy = _owner.build_revocation_candidate_policy(
            root_path, current_policy_doc=policy_doc, action=action,
        )

    prior_digest: str | None = None
    if prior_eligibility_ref is not None:
        prior_raw = _owner._read_bytes(root_path, prior_eligibility_ref)
        assert prior_raw is not None
        prior_digest = _owner.codec.raw_digest(prior_raw)

    return _assemble_bound_revocation_request(
        _owner, operation_id, policy_raw, origins_raw, catalog_raw, candidate_policy, action,
        prior_digest, prior_eligibility_ref, gate_report, compensates,
    )


def _authority_map_without_pending(_owner, digest_map: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in digest_map.items() if k != "active_operation_state_digest"}
