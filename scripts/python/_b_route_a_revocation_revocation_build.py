"""Revocation build."""

from __future__ import annotations

from _b_route_a_revocation_revocation_policy_changes import _verify_closed_policy_revision_boundaries
from _b_route_a_revocation_revocation_request_checks import _read_original_revocation_target_bytes
from _b_route_a_revocation_revocation_request_checks import _verify_reviewed_revocation_request
from _b_route_a_revocation_revocation_targets import _build_revocation_target_and_authority_refs
from _b_route_a_revocation_revocation_targets import _complete_revocation_scope_and_prior_gate_refs
from pathlib import Path
from typing import Any


def _validate_and_publish_frozen_revocation_shape(
    _owner, root_path, request, operation_id, action, candidate_policy, snapshot, task_join, policy_raw,
    origins_raw, catalog_raw, preserved_b_task_ids, after_policy_raw, target, authority_refs_map,
    applicable_lease_scopes, scope_ids,
):
    authority_refs = [
        {"path": p, "schema_version": sv, "raw_digest": d}
        for p, (sv, d) in sorted(authority_refs_map.items())
    ]
    allocations = {
        "policy_id": candidate_policy["policy_id"],
        "policy_revision": candidate_policy["policy_revision"],
        "target_scope": _owner.TARGET_SCOPE,
        "contract_version": _owner.CONTRACT_VERSION,
        "preserved_b_task_ids": preserved_b_task_ids,
        "task_definitions": {str(tid): snapshot.tasks[tid] for tid in preserved_b_task_ids if tid in snapshot.tasks},
    }
    revocation_meta = {
        "action": action,
        "target_scope": _owner.TARGET_SCOPE,
        "contract_version": _owner.CONTRACT_VERSION,
        "candidate_policy_digest": request["candidate_policy_digest"],
        "policy_before_digest": _owner.codec.raw_digest(policy_raw),
        "policy_after_digest": _owner.codec.raw_digest(after_policy_raw),
        "origins_digest": _owner.codec.raw_digest(origins_raw),
        "catalog_before_digest": _owner.codec.raw_digest(catalog_raw),
        "gate_authority_digest": request["gate_binding"]["authority_digest"],
        "applicable_lease_scopes": applicable_lease_scopes,
        "preserved_b_task_ids": preserved_b_task_ids,
        "journal_deletes_source_code": False,
        "automatic_source_code_restoration": False,
    }
    frozen = {
        "producer": _owner.PRODUCER,
        "request": _owner.deepcopy(request),
        "allocations": allocations,
        "scope_ids": scope_ids,
        "authority_refs": authority_refs,
        "targets": [target],
        "revocation_meta": revocation_meta,
    }
    _owner.journal._operation_schema(frozen, "Frozen", schema_id=_owner.OPERATION_SCHEMA)

    # Dry-run validate future minimal receipt + catalog bundle before any disk write.
    candidates: dict[str, bytes] = {
        _owner.POLICY_PATH: after_policy_raw,
        _owner.CATALOG_PATH: catalog_raw,
    }
    full_receipt = _owner.commit._draft(
        root_path,
        {"schema_version": _owner.OPERATION_SCHEMA, "operation_id": operation_id, "frozen": frozen},
        catalog_raw,
    )
    _owner.projection.catalog_for_receipt(
        current_catalog=catalog_raw,
        receipt=full_receipt,
        candidates=candidates,
        task_join=task_join,
        root=root_path,
        frozen=frozen,
    )
    snapshot.verify()
    return snapshot, frozen


def build(_owner, root: Path | str, request: dict[str, Any], *, read_operation_id: str | None, gate_report: dict[str, Any] | None, require_scope_leases: bool, _leases_already_held: bool) -> tuple[adoption.Snapshot, dict[str, Any]]:
    """Validate reviewed revocation/compensation request and freeze immutable targets."""
    root_path, operation_id, action, candidate_policy = _verify_reviewed_revocation_request(
        _owner, root, request, read_operation_id, gate_report, require_scope_leases,
        _leases_already_held,
    )

    snapshot, task_join, policy_raw, origins_raw, catalog_raw, current_origins, sb = _read_original_revocation_target_bytes(
        _owner, root_path, request, operation_id, candidate_policy,
    )

    _verify_closed_policy_revision_boundaries(_owner, root_path, request, operation_id, action, sb)

    # Pin all B-origin task IDs from task-origins.v1.json (never lose B origins or mature IDs).
    preserved_b_task_ids, after_policy_raw, target, authority_refs_map, allow_opt_logs = _build_revocation_target_and_authority_refs(
        _owner, operation_id, action, candidate_policy, snapshot, policy_raw, origins_raw, catalog_raw,
        current_origins, sb,
    )
    (applicable_lease_scopes, scope_ids) = _complete_revocation_scope_and_prior_gate_refs(
        _owner, root_path, request, operation_id, candidate_policy, snapshot, catalog_raw,
        authority_refs_map, allow_opt_logs,
    )

    return _validate_and_publish_frozen_revocation_shape(
        _owner, root_path, request, operation_id, action, candidate_policy, snapshot, task_join,
        policy_raw, origins_raw, catalog_raw, preserved_b_task_ids, after_policy_raw, target,
        authority_refs_map, applicable_lease_scopes, scope_ids,
    )
