"""Frozen origin boundary."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _read_frozen_boundary_policy_and_task_views(_owner, root_path, diagnostics, candidate_policy):
    pol_raw, pol_doc = _owner._read_json(root_path, _owner.POLICY_PATH)
    orig_raw, orig_doc = _owner._read_json(root_path, _owner.ORIGINS_PATH)
    cat_raw, cat_doc = _owner._read_json(root_path, _owner.CATALOG_PATH)
    _, master_doc = _owner._read_json(root_path, _owner.task_resolver.TRIPLET["master"])

    policy_to_check = candidate_policy if candidate_policy is not None else pol_doc
    sb = (policy_to_check or {}).get("switch_boundary") if isinstance(policy_to_check, dict) else None
    frozen_a_refs = (policy_to_check or {}).get("frozen_a_refs") if isinstance(policy_to_check, dict) else None

    if not isinstance(sb, dict):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.SCHEMA_MISMATCH,
            _owner.codec.Stage.CONTENT,
            _owner.POLICY_PATH,
            "policy.switch_boundary object",
            type(sb).__name__,
            _owner.POLICY_PATH,
        ))
    else:
        if sb.get("a_write_allowed") is not True:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                _owner.POLICY_PATH,
                {"a_write_allowed": True},
                {"a_write_allowed": sb.get("a_write_allowed")},
                _owner.POLICY_PATH,
            ))
        if list(sb.get("allowed_a_operations") or []) != list(_owner.ALLOWED_A_OPERATIONS):
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                _owner.POLICY_PATH,
                list(_owner.ALLOWED_A_OPERATIONS),
                sb.get("allowed_a_operations"),
                _owner.POLICY_PATH,
            ))
    return pol_raw, pol_doc, orig_raw, orig_doc, cat_raw, cat_doc, master_doc, sb, frozen_a_refs


def _verify_frozen_a_snapshot_references(
    _owner, root_path, diagnostics, pol_doc, candidate_policy, frozen_a_refs,
):
    if not isinstance(frozen_a_refs, list) or not frozen_a_refs:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            _owner.POLICY_PATH,
            "nonempty policy.frozen_a_refs",
            frozen_a_refs,
            _owner.POLICY_PATH,
        ))
    else:
        if isinstance(pol_doc, dict) and candidate_policy is not None:
            if frozen_a_refs != pol_doc.get("frozen_a_refs"):
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    _owner.codec.Stage.CONTENT,
                    _owner.POLICY_PATH,
                    "candidate policy preserves exact frozen_a_refs without stripping legacy boundaries",
                    "frozen_a_refs_modified",
                    _owner.POLICY_PATH,
                ))
        for fref in frozen_a_refs:
            if not isinstance(fref, dict):
                continue
            for fentry in fref.get("files") or []:
                if not isinstance(fentry, dict):
                    continue
                fpath = fentry.get("path")
                expected_dg = fentry.get("raw_digest")
                if type(fpath) is not str or not fpath:
                    continue
                fraw = _owner._read_bytes(root_path, fpath, optional=fpath.startswith("logs/"))
                if fraw is None:
                    if not fpath.startswith("logs/"):
                        diagnostics.append(_owner._diag(
                            _owner.codec.ReasonCode.FILE_NOT_FOUND,
                            _owner.codec.Stage.PATH,
                            fpath,
                            "existing frozen_a_refs tracked file",
                            None,
                            fpath,
                        ))
                elif _owner.codec.raw_digest(fraw) != expected_dg:
                    diagnostics.append(_owner._diag(
                        _owner.codec.ReasonCode.DIGEST_MISMATCH,
                        _owner.codec.Stage.CONTENT,
                        fpath,
                        expected_dg,
                        _owner.codec.raw_digest(fraw),
                        fpath,
                    ))


def _verify_b_origin_and_legacy_task_membership(_owner, diagnostics, orig_doc, master_doc):
    b_tasks_by_id: dict[int, dict[str, _owner.Any]] = {}
    if isinstance(orig_doc, dict) and isinstance(orig_doc.get("tasks"), list):
        for row in orig_doc["tasks"]:
            if isinstance(row, dict) and type(row.get("task_id")) is int:
                b_tasks_by_id[row["task_id"]] = row
    for tid in _owner.EXPECTED_B_TASK_IDS:
        row = b_tasks_by_id.get(tid)
        if (
            not isinstance(row, dict)
            or not row.get("plan_refs")
            or not row.get("binding_refs")
            or not row.get("source_refs")
        ):
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                _owner.codec.Stage.BUNDLE,
                str(tid),
                f"B-origin task {tid} preserved with plan_refs, binding_refs, and source_refs",
                row,
                _owner.ORIGINS_PATH,
            ))

    # Ensure legacy tasks 1..133 are NOT stripped from tasks.json and 134/135 retain live status "done"
    master_tasks: dict[int, dict[str, _owner.Any]] = {}
    if isinstance(master_doc, dict) and isinstance((master_doc.get("master") or {}).get("tasks"), list):
        for row in master_doc["master"]["tasks"]:
            if isinstance(row, dict) and type(row.get("id")) is int:
                master_tasks[row["id"]] = row

    legacy_ids = sorted(tid for tid in master_tasks if tid <= 133)
    b_task_statuses = {str(tid): (master_tasks.get(tid) or {}).get("status") for tid in _owner.EXPECTED_B_TASK_IDS}
    if len(legacy_ids) < 133:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.task_resolver.TRIPLET["master"],
            "all 133 legacy tasks preserved",
            {"legacy_task_count": len(legacy_ids)},
            _owner.task_resolver.TRIPLET["master"],
        ))
    for tid in _owner.EXPECTED_B_TASK_IDS:
        if b_task_statuses.get(str(tid)) != "done":
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                str(tid),
                "live Task status 'done' preserved",
                b_task_statuses.get(str(tid)),
                _owner.task_resolver.TRIPLET["master"],
            ))
        if tid in _owner.PRESERVED_LEGACY_REF_TASK_IDS:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                str(tid),
                "disjoint B-origin and frozen legacy task sets",
                tid,
                _owner.ORIGINS_PATH,
            ))
    return b_tasks_by_id, legacy_ids, b_task_statuses


def _summarize_frozen_a_and_b_boundary(
    _owner, diagnostics, pol_raw, orig_raw, cat_raw, cat_doc, sb, frozen_a_refs, b_tasks_by_id,
    legacy_ids, b_task_statuses,
):
    cat_tasks = {
        row["task_id"]: row
        for row in ((cat_doc or {}).get("task_index") or [])
        if isinstance(row, dict) and type(row.get("task_id")) is int
    }
    for tid in _owner.EXPECTED_B_TASK_IDS:
        if tid not in cat_tasks:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                _owner.codec.Stage.BUNDLE,
                str(tid),
                f"catalog.task_index entry for B-origin task {tid}",
                None,
                _owner.CATALOG_PATH,
            ))
    if set(cat_tasks) != set(b_tasks_by_id):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            _owner.codec.Stage.BUNDLE,
            _owner.CATALOG_PATH,
            sorted(b_tasks_by_id),
            sorted(cat_tasks),
            _owner.CATALOG_PATH,
        ))

    return {
        "ok": len(diagnostics) == 0,
        "legacy_task_count": len(legacy_ids),
        "preserved_b_task_ids": sorted(b_tasks_by_id),
        "b_task_statuses": b_task_statuses,
        "allowed_a_operations": list((sb or {}).get("allowed_a_operations") or []),
        "a_write_allowed": (sb or {}).get("a_write_allowed") if isinstance(sb, dict) else None,
        "frozen_a_refs_count": len(frozen_a_refs) if isinstance(frozen_a_refs, list) else 0,
        "b_downgrade_to_a_forbidden": True,
        "policy_raw_digest": _owner.codec.raw_digest(pol_raw) if pol_raw is not None else None,
        "origins_raw_digest": _owner.codec.raw_digest(orig_raw) if orig_raw is not None else None,
        "catalog_raw_digest": _owner.codec.raw_digest(cat_raw) if cat_raw is not None else None,
        "diagnostics": diagnostics,
    }


def verify_frozen_a_and_b_origin_boundary(_owner, root: Path | str, *, candidate_policy: dict[str, Any] | None) -> dict[str, Any]:
    """AC-2: Re-verify frozen-A refs, B-origin tasks 134/135, live Task statuses, and anti-downgrade."""
    root_path = _owner.observability._validate_root(root)
    diagnostics: list[dict[str, _owner.Any]] = []

    pol_raw, pol_doc, orig_raw, orig_doc, cat_raw, cat_doc, master_doc, sb, frozen_a_refs = _read_frozen_boundary_policy_and_task_views(
        _owner, root_path, diagnostics, candidate_policy,
    )

    _verify_frozen_a_snapshot_references(
        _owner, root_path, diagnostics, pol_doc, candidate_policy, frozen_a_refs,
    )

    # Check origins.tasks keeps B-origin tasks 134 & 135 with plan_refs, binding_refs, source_refs
    b_tasks_by_id, legacy_ids, b_task_statuses = _verify_b_origin_and_legacy_task_membership(
        _owner, diagnostics, orig_doc, master_doc,
    )

    # Ensure catalog.task_index agrees with origins.tasks for all B-origin tasks
    return _summarize_frozen_a_and_b_boundary(
        _owner, diagnostics, pol_raw, orig_raw, cat_raw, cat_doc, sb, frozen_a_refs, b_tasks_by_id,
        legacy_ids, b_task_statuses,
    )
