"""Revocation request checks."""

from __future__ import annotations

from typing import Any


def _verify_reviewed_revocation_request(
    _owner, root, request, read_operation_id, gate_report, require_scope_leases, _leases_already_held,
):
    root_path = _owner.observability._validate_root(root)
    _owner.journal.validate_operation_request(request)
    operation_id = request["operation_id"]
    _owner._require(
        request.get("schema_version") == _owner.REQUEST_SCHEMA and request.get("producer") == _owner.PRODUCER,
        _owner.REQUEST_SCHEMA,
        request.get("schema_version"),
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        entity_id=operation_id,
    )
    action = request["action"]
    candidate_policy = request["candidate_policy"]
    _owner._require(
        _owner.codec.canonical_digest(candidate_policy) == request["candidate_policy_digest"],
        request["candidate_policy_digest"],
        _owner.codec.canonical_digest(candidate_policy),
        _owner.codec.ReasonCode.DIGEST_MISMATCH,
        entity_id=operation_id,
    )
    checked_pol = _owner.records.validate_record(candidate_policy, path=_owner.POLICY_PATH)
    if not checked_pol.ok:
        raise _owner.codec.CodecError(checked_pol.diagnostic)

    live_gate: dict[str, _owner.Any] | None = None
    if action == "revoke_a_write_compatibility":
        live_gate = _owner._verify_live_gate_for_revocation(
            root_path,
            operation_id=operation_id,
            request=request,
            read_operation_id=read_operation_id,
            gate_report=gate_report,
            require_scope_leases=require_scope_leases,
            _leases_already_held=_leases_already_held,
        )
    return root_path, operation_id, action, candidate_policy


def _read_original_revocation_target_bytes(_owner, root_path, request, operation_id, candidate_policy):
    snapshot = _owner.adoption.Snapshot(root_path)
    task_join = _owner.adoption._task_context(snapshot)
    policy_raw = snapshot.read(_owner.POLICY_PATH)
    origins_raw = snapshot.read(_owner.ORIGINS_PATH)
    catalog_raw = snapshot.read(_owner.CATALOG_PATH)

    expected_before = request["expected_before"]
    _owner._require(
        _owner.codec.raw_digest(policy_raw) == expected_before["policy_raw_digest"],
        expected_before["policy_raw_digest"],
        _owner.codec.raw_digest(policy_raw),
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
        resume_ref=_owner.POLICY_PATH,
    )
    _owner._require(
        _owner.codec.raw_digest(origins_raw) == expected_before["origins_raw_digest"],
        expected_before["origins_raw_digest"],
        _owner.codec.raw_digest(origins_raw),
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
        resume_ref=_owner.ORIGINS_PATH,
    )
    _owner._require(
        _owner.codec.raw_digest(catalog_raw) == expected_before["catalog_raw_digest"],
        expected_before["catalog_raw_digest"],
        _owner.codec.raw_digest(catalog_raw),
        _owner.codec.ReasonCode.INPUT_STALE,
        entity_id=operation_id,
        resume_ref=_owner.CATALOG_PATH,
    )

    current_policy = _owner.codec.strict_json_loads(policy_raw)
    current_origins = _owner.codec.strict_json_loads(origins_raw)
    sb = candidate_policy["switch_boundary"]
    _owner._require(
        candidate_policy["policy_id"] == current_policy["policy_id"]
        and candidate_policy["policy_revision"] == current_policy["policy_revision"] + 1
        and sb["default_route"] == "B"
        and candidate_policy["frozen_a_refs"] == current_policy["frozen_a_refs"],
        {
            "policy_id": current_policy["policy_id"],
            "policy_revision": current_policy["policy_revision"] + 1,
            "default_route": "B",
        },
        {
            "policy_id": candidate_policy["policy_id"],
            "policy_revision": candidate_policy["policy_revision"],
            "default_route": sb["default_route"],
        },
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=_owner.POLICY_PATH,
    )
    return snapshot, task_join, policy_raw, origins_raw, catalog_raw, current_origins, sb
