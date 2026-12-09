"""Exit frozen inventory."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _read_exit_frozen_snapshot(
    _owner, ref_digests, snapshot_valid, diagnostics, seen_snapshot_paths, source_label, fentry, root,
):
    if not isinstance(fentry, dict) or type(fentry.get("path")) is not str or type(fentry.get("raw_digest")) is not str:
        snapshot_valid = False
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_REFERENCE,
            _owner.codec.Stage.REFERENCE,
            source_label,
            "file entry with path and raw_digest",
            fentry,
            _owner.POLICY_PATH,
        ))
        return True, snapshot_valid, None, None
    fpath = fentry["path"]
    declared_dg = fentry["raw_digest"]
    raw, doc, err = _owner._safe_read_json(root, fpath)
    if err is not None or raw is None or doc is None:
        snapshot_valid = False
        ref_digests.append({
            "source": source_label,
            "path": fpath,
            "declared_raw_digest": declared_dg,
            "live_raw_digest": _owner.codec.raw_digest(raw) if raw is not None else None,
        })
        diagnostics.append(err or _owner._diag(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            _owner.codec.Stage.REFERENCE,
            fpath,
            declared_dg,
            "missing or unreadable frozen-A snapshot",
            fpath,
        ))
        return True, snapshot_valid, None, None

    live_dg = _owner.codec.raw_digest(raw)
    ref_digests.append({
        "source": source_label,
        "path": fpath,
        "declared_raw_digest": declared_dg,
        "live_raw_digest": live_dg,
    })
    if live_dg != declared_dg:
        snapshot_valid = False
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            _owner.codec.Stage.REFERENCE,
            fpath,
            declared_dg,
            live_dg,
            fpath,
        ))
        return True, snapshot_valid, None, None

    if not isinstance(doc, dict):
        snapshot_valid = False
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE,
            _owner.codec.Stage.SCHEMA,
            fpath,
            "frozen-A snapshot JSON object",
            type(doc).__name__,
            fpath,
        ))
        return True, snapshot_valid, None, None

    if fpath in seen_snapshot_paths:
        return True, snapshot_valid, None, None
    seen_snapshot_paths[fpath] = live_dg
    return False, snapshot_valid, fpath, doc


def _index_exit_frozen_snapshot(
    _owner, expected_tasks, expected_candidates, snapshot_valid, loaded_snapshots, diagnostics, fpath,
    doc,
):
    if doc.get("schema_version") == _owner.protection.SCHEMA:
        if doc.get("capture_complete") is not True:
            snapshot_valid = False
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
                _owner.codec.Stage.BUNDLE,
                fpath,
                {"capture_complete": True},
                {"capture_complete": doc.get("capture_complete")},
                fpath,
            ))
            return True, snapshot_valid, loaded_snapshots
        snap_tasks = doc.get("tasks")
        frozen_a = doc.get("frozen_a")
        cands = frozen_a.get("candidates") if isinstance(frozen_a, dict) else None
        if not isinstance(snap_tasks, list) or not isinstance(cands, list):
            snapshot_valid = False
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                _owner.codec.Stage.SCHEMA,
                fpath,
                "snapshot with tasks[] and frozen_a.candidates[] lists",
                {"tasks_type": type(snap_tasks).__name__, "candidates_type": type(cands).__name__},
                fpath,
            ))
            return True, snapshot_valid, loaded_snapshots
        loaded_snapshots += 1
        for row in snap_tasks:
            if not isinstance(row, dict) or type(row.get("task_id")) is not int:
                snapshot_valid = False
                continue
            tid = row["task_id"]
            if tid in expected_tasks and expected_tasks[tid].get("definition_digest") != row.get("definition_digest"):
                snapshot_valid = False
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    _owner.codec.Stage.BUNDLE,
                    f"task:{tid}",
                    expected_tasks[tid].get("definition_digest"),
                    row.get("definition_digest"),
                    fpath,
                ))
            expected_tasks[tid] = row
        for crow in cands:
            if not isinstance(crow, dict) or type(crow.get("task_id")) is not int:
                snapshot_valid = False
                continue
            tid = crow["task_id"]
            if tid in expected_candidates and expected_candidates[tid].get("definition_digest") != crow.get("definition_digest"):
                snapshot_valid = False
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    _owner.codec.Stage.BUNDLE,
                    f"task:{tid}",
                    expected_candidates[tid].get("definition_digest"),
                    crow.get("definition_digest"),
                    fpath,
                ))
            expected_candidates[tid] = crow
    else:
        snapshot_valid = False
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.UNKNOWN_SCHEMA,
            _owner.codec.Stage.SCHEMA,
            fpath,
            _owner.protection.SCHEMA,
            doc.get("schema_version"),
            fpath,
        ))
    return False, snapshot_valid, loaded_snapshots


def _index_bound_frozen_snapshot_refs(
    _owner, ref_digests, expected_tasks, expected_candidates, snapshot_valid, loaded_snapshots,
    diagnostics, all_refs, seen_snapshot_paths, root,
):
    for source_label, ref in all_refs:
        if not isinstance(ref, dict):
            snapshot_valid = False
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.INVALID_TYPE,
                _owner.codec.Stage.REFERENCE,
                source_label,
                "OwnedRef object",
                type(ref).__name__,
                _owner.POLICY_PATH,
            ))
            continue
        files = ref.get("files")
        if not isinstance(files, list) or not files:
            snapshot_valid = False
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.INVALID_REFERENCE,
                _owner.codec.Stage.REFERENCE,
                source_label,
                "nonempty files list in frozen_a_refs entry",
                ref,
                _owner.POLICY_PATH,
            ))
            continue
        for fentry in files:
            section_continues, snapshot_valid, fpath, doc = _read_exit_frozen_snapshot(
                _owner, ref_digests, snapshot_valid, diagnostics, seen_snapshot_paths, source_label,
                fentry, root,
            )
            if section_continues:
                continue

            section_continues, snapshot_valid, loaded_snapshots = _index_exit_frozen_snapshot(
                _owner, expected_tasks, expected_candidates, snapshot_valid, loaded_snapshots,
                diagnostics, fpath, doc,
            )
            if section_continues:
                continue
    return snapshot_valid, loaded_snapshots


def _load_frozen_a_inventory(_owner, root: Path, policy_doc: dict[str, Any], origins_doc: dict[str, Any] | None, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    """Verify policy.frozen_a_refs and origins.frozen_legacy_refs snapshots without writing anything."""
    frozen_refs = policy_doc.get("frozen_a_refs") if isinstance(policy_doc, dict) else None
    ref_digests: list[dict[str, _owner.Any]] = []
    expected_tasks: dict[int, dict[str, _owner.Any]] = {}
    expected_candidates: dict[int, dict[str, _owner.Any]] = {}
    snapshot_valid = True
    loaded_snapshots = 0

    if not isinstance(frozen_refs, list) or not frozen_refs:
        snapshot_valid = False
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.BUNDLE,
            "frozen_a_refs",
            "nonempty policy.frozen_a_refs proving frozen A baseline",
            frozen_refs,
            _owner.POLICY_PATH,
        ))
        return {
            "valid": False,
            "snapshot_count": 0,
            "ref_digests": ref_digests,
            "expected_tasks": expected_tasks,
            "expected_candidates": expected_candidates,
        }

    all_refs: list[tuple[str, dict[str, _owner.Any]]] = [("policy.frozen_a_refs", r) for r in frozen_refs]
    if isinstance(origins_doc, dict) and isinstance(origins_doc.get("frozen_legacy_refs"), list):
        for r in origins_doc["frozen_legacy_refs"]:
            all_refs.append(("origins.frozen_legacy_refs", r))

    seen_snapshot_paths: dict[str, str] = {}

    snapshot_valid, loaded_snapshots = _index_bound_frozen_snapshot_refs(
        _owner, ref_digests, expected_tasks, expected_candidates, snapshot_valid, loaded_snapshots,
        diagnostics, all_refs, seen_snapshot_paths, root,
    )

    if loaded_snapshots == 0:
        snapshot_valid = False
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            _owner.codec.Stage.BUNDLE,
            "frozen_a_refs",
            "at least one readable Story 1.5 protection snapshot",
            {"loaded_snapshots": 0},
            _owner.POLICY_PATH,
        ))

    ref_digests.sort(key=lambda row: (row["source"], row["path"]))
    return {
        "valid": snapshot_valid,
        "snapshot_count": loaded_snapshots,
        "ref_digests": ref_digests,
        "expected_tasks": expected_tasks,
        "expected_candidates": expected_candidates,
    }
