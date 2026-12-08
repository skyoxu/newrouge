"""Chapter4 binding triplet checks."""

from __future__ import annotations

from typing import Any


def _verify_synced_views(_owner, tid, view_entries, allowed_events):
    for view_path, row in view_entries:
        refs = row.get("contractRefs")
        if refs is None:
            refs = []
        _owner._require(
            isinstance(refs, list),
            "array contractRefs on business view task",
            {"task_id": tid, "file": view_path},
            _owner.codec.ReasonCode.INVALID_TYPE,
            entity_id=str(tid),
            resume_ref=view_path,
            return_stage="4",
        )
        unknown_ev = [str(x) for x in refs if str(x) not in allowed_events]
        _owner._require(
            not unknown_ev,
            "all contractRefs registered in post-sync EventTypes.cs",
            {"task_id": tid, "file": view_path, "unknown_events": unknown_ev},
            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            entity_id=str(tid),
            resume_ref="Game.Core/Contracts/EventTypes.cs",
            return_stage="4",
        )
        if _owner.check_task_contract_refs._is_ui_task(row):
            _owner._require(
                len(refs) > 0,
                "non-empty contractRefs on UI consumer task",
                {"task_id": tid, "file": view_path},
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                entity_id=str(tid),
                resume_ref=view_path,
                return_stage="4",
            )
        if _owner.check_task_contract_refs._is_core_compute_task(row):
            _owner._require(
                len(refs) > 0,
                "non-empty contractRefs on core computation task",
                {"task_id": tid, "file": view_path},
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                entity_id=str(tid),
                resume_ref=view_path,
                return_stage="4",
            )


def _verify_view_ref_consistency(_owner, tid, view_entries, consistency_overrides):
    if len(view_entries) > 1:
        override = consistency_overrides.get(tid)
        if override is not None:
            for view_path, row in view_entries:
                expected = override.get(view_path)
                actual_norm = _owner.check_task_contract_refs._normalize_refs(row.get("contractRefs"))
                _owner._require(
                    expected is not None and actual_norm == expected,
                    expected,
                    {"task_id": tid, "file": view_path, "actual": actual_norm},
                    _owner.codec.ReasonCode.CONFLICT,
                    entity_id=str(tid),
                    resume_ref=view_path,
                    return_stage="4",
                )
        else:
            base_refs = _owner.check_task_contract_refs._normalize_refs(view_entries[0][1].get("contractRefs"))
            for view_path, row in view_entries[1:]:
                cur_refs = _owner.check_task_contract_refs._normalize_refs(row.get("contractRefs"))
                _owner._require(
                    cur_refs == base_refs,
                    base_refs,
                    {"task_id": tid, "file": view_path, "actual": cur_refs},
                    _owner.codec.ReasonCode.CONFLICT,
                    entity_id=str(tid),
                    resume_ref=view_path,
                    return_stage="4",
                )


def _verify_affected_triplet_refs(_owner, root, affected_tids, back_by_tid, gameplay_by_tid, allowed_events):
    consistency_overrides = _owner.check_task_contract_refs._load_consistency_overrides(
        root, _owner.check_task_contract_refs.DEFAULT_CONSISTENCY_WHITELIST
    )
    for tid in sorted(affected_tids):
        view_entries: list[tuple[str, dict[str, Any]]] = []
        if tid in back_by_tid:
            view_entries.append((_owner.TRIPLET["back"], back_by_tid[tid]))
        if tid in gameplay_by_tid:
            view_entries.append((_owner.TRIPLET["gameplay"], gameplay_by_tid[tid]))
        _verify_synced_views(_owner, tid, view_entries, allowed_events)
        _verify_view_ref_consistency(_owner, tid, view_entries, consistency_overrides)
