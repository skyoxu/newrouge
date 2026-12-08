"""Switch build."""

from __future__ import annotations

from _b_route_default_switch_switch_lifecycle_checks import _verify_archived_compensation_policy_image
from _b_route_default_switch_switch_lifecycle_checks import _verify_prior_switch_compensation_identity
from _b_route_default_switch_switch_lifecycle_checks import _verify_switch_rehearsal_approval
from _b_route_default_switch_switch_start_materials import _check_switch_candidate_policy_and_boundary
from _b_route_default_switch_switch_start_materials import _read_switch_request_snapshot
from _b_route_default_switch_switch_start_materials import _verify_switch_request_preimages_and_evidence
from pathlib import Path
from typing import Any


def _build_switch_frozen_targets(
    _owner, operation_id, candidate_policy, snapshot, policy_raw, origins_raw, catalog_raw, adr_raw,
    ev_raw, prereq, current_origins,
):
    preserved_b_task_ids = sorted(
        row["task_id"]
        for row in current_origins.get("tasks", [])
        if isinstance(row, dict) and type(row.get("task_id")) is int
    )
    _owner._require(
        all(tid in preserved_b_task_ids for tid in _owner.EXPECTED_B_TASK_IDS),
        list(_owner.EXPECTED_B_TASK_IDS),
        preserved_b_task_ids,
        _owner.codec.ReasonCode.MAPPING_MISMATCH,
        entity_id=operation_id,
        resume_ref=_owner.ORIGINS_PATH,
    )

    after_policy_raw = _owner.projection.serialized(candidate_policy)
    target = {
        "path": _owner.POLICY_PATH,
        "schema_version": _owner.CONTRACT_VERSION,
        "before_raw_digest": _owner.codec.raw_digest(policy_raw),
        "after_payload": _owner.deepcopy(candidate_policy),
        "after_raw_digest": _owner.codec.raw_digest(after_policy_raw),
        "verification_mode": "immutable_bytes",
    }

    authority_refs_map: dict[str, tuple[str, str]] = {
        _owner.ADR_0040_PATH: ("newrouge.adr-markdown.v1", _owner.codec.raw_digest(adr_raw)),
        _owner.CATALOG_PATH: ("newrouge.b-route-catalog.v1", _owner.codec.raw_digest(catalog_raw)),
        _owner.ORIGINS_PATH: ("newrouge.b-route-origins.v1", _owner.codec.raw_digest(origins_raw)),
        _owner.REWARD_DUAL_PATH_EVIDENCE_PATH: ("newrouge.b-route-reward-dual-path-evidence.v1", _owner.codec.raw_digest(ev_raw)),
    }
    for fref in candidate_policy.get("frozen_a_refs", []):
        for fentry in fref.get("files", []):
            fpath = fentry["path"]
            fraw = snapshot.read(fpath, optional=fpath.startswith("logs/"))
            if fraw is not None:
                _owner._require(
                    _owner.codec.raw_digest(fraw) == fentry["raw_digest"],
                    fentry["raw_digest"],
                    _owner.codec.raw_digest(fraw),
                    _owner.codec.ReasonCode.INPUT_STALE,
                    entity_id=operation_id,
                    resume_ref=fpath,
                )
            authority_refs_map[fpath] = ("newrouge.b-route-frozen-a-snapshot.v1", fentry["raw_digest"])
    if prereq.get("rehearsal_receipt_ref") is not None and prereq.get("rehearsal_receipt_digest") is not None:
        authority_refs_map[prereq["rehearsal_receipt_ref"]] = (
            _owner.REHEARSAL_RECEIPT_SCHEMA,
            prereq["rehearsal_receipt_digest"],
        )
    authority_refs = [
        {"path": p, "schema_version": sv, "raw_digest": d}
        for p, (sv, d) in sorted(authority_refs_map.items())
    ]
    return preserved_b_task_ids, after_policy_raw, target, authority_refs


def _finalize_switch_frozen_record(
    _owner, root_path, request, operation_id, action, candidate_policy, snapshot, task_join, policy_raw,
    origins_raw, catalog_raw, binding_digest, preserved_b_task_ids, after_policy_raw, target,
    authority_refs,
):
    scope_ids = _owner._policy_scope_ids()
    allocations = {
        "policy_id": candidate_policy["policy_id"],
        "policy_revision": candidate_policy["policy_revision"],
        "target_scope": _owner.TARGET_SCOPE,
        "contract_version": _owner.CONTRACT_VERSION,
        "preserved_b_task_ids": preserved_b_task_ids,
        "task_definitions": {str(tid): snapshot.tasks[tid] for tid in preserved_b_task_ids if tid in snapshot.tasks},
    }
    switch_meta = {
        "action": action,
        "target_scope": _owner.TARGET_SCOPE,
        "contract_version": _owner.CONTRACT_VERSION,
        "candidate_policy_digest": request["candidate_policy_digest"],
        "policy_before_digest": _owner.codec.raw_digest(policy_raw),
        "policy_after_digest": _owner.codec.raw_digest(after_policy_raw),
        "origins_digest": _owner.codec.raw_digest(origins_raw),
        "catalog_before_digest": _owner.codec.raw_digest(catalog_raw),
        "rehearsal_binding_digest": binding_digest,
        "preserved_b_task_ids": preserved_b_task_ids,
    }
    frozen = {
        "producer": _owner.PRODUCER,
        "request": _owner.deepcopy(request),
        "allocations": allocations,
        "scope_ids": scope_ids,
        "authority_refs": authority_refs,
        "targets": [target],
        "switch_meta": switch_meta,
    }
    _owner.journal._operation_schema(frozen, "Frozen", schema_id=_owner.OPERATION_SCHEMA)

    # Dry-run validate future receipt + catalog bundle before any disk write!
    candidates: dict[str, bytes] = {
        _owner.POLICY_PATH: after_policy_raw,
        _owner.CATALOG_PATH: catalog_raw,
    }
    full_receipt = _owner.projection.receipt_for_frozen(
        operation_id=operation_id,
        frozen=frozen,
        resolved_definitions=[],
        catalog_before=catalog_raw,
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


def build(_owner, root: Path | str, request: dict[str, Any], *, read_operation_id: str | None) -> tuple[adoption.Snapshot, dict[str, Any]]:
    """Validate policy-switch/compensation request against live authority and freeze targets."""
    root_path, operation_id, action, candidate_policy, snapshot, task_join, policy_raw, origins_raw, catalog_raw, adr_raw, ev_raw = _read_switch_request_snapshot(
        _owner, root, request,
    )

    prereq = _verify_switch_request_preimages_and_evidence(
        _owner, request, operation_id, policy_raw, origins_raw, catalog_raw, ev_raw,
    )

    current_origins, sb, binding_digest, is_rehearsal = _check_switch_candidate_policy_and_boundary(
        _owner, root_path, operation_id, candidate_policy, task_join, policy_raw, origins_raw,
        catalog_raw, read_operation_id,
    )

    if action == "switch_default_to_b":
        _verify_switch_rehearsal_approval(
            _owner, request, operation_id, snapshot, prereq, sb, binding_digest, is_rehearsal,
        )
    else:
        comp, prior_op_id, prior_commit_rel, prior_commit_raw, prior_commit_doc, prior_op_rel = _verify_prior_switch_compensation_identity(
            _owner, request, operation_id, snapshot, sb,
        )
        _verify_archived_compensation_policy_image(
            _owner, root_path, operation_id, comp, prior_op_id, prior_commit_rel, prior_commit_raw,
            prior_commit_doc, prior_op_rel,
        )

    # Pin all B-origin task IDs from task-origins.v1.json (never downgrade B tasks to A!)
    preserved_b_task_ids, after_policy_raw, target, authority_refs = _build_switch_frozen_targets(
        _owner, operation_id, candidate_policy, snapshot, policy_raw, origins_raw, catalog_raw, adr_raw,
        ev_raw, prereq, current_origins,
    )

    return _finalize_switch_frozen_record(
        _owner, root_path, request, operation_id, action, candidate_policy, snapshot, task_join,
        policy_raw, origins_raw, catalog_raw, binding_digest, preserved_b_task_ids, after_policy_raw,
        target, authority_refs,
    )
