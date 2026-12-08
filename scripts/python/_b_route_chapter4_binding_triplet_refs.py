"""Chapter4 binding triplet refs."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_chapter4_binding_triplet_checks as _triplet_checks


def _validate_added_refs(_owner, root, entry, tid, allowed_events, vfiles):
    add_contracts = list(entry.get("add_contract_refs", []))
    for ev in add_contracts:
        _owner._require(
            ev in allowed_events,
            "EventTypes.cs registered event constant for contractRefs",
            ev,
            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            entity_id=str(tid),
            resume_ref="Game.Core/Contracts/EventTypes.cs",
            return_stage="4",
        )
    add_overlays = list(entry.get("add_overlay_refs", []))
    for ov in add_overlays:
        ov_rel = _owner.codec.validate_reference_path(ov)
        _owner._require(
            _owner._OVERLAY_PATH_RE.fullmatch(ov_rel) is not None,
            "docs/architecture/overlays/<PRD-ID>/08/<page>.md for add_overlay_refs",
            ov_rel,
            _owner.codec.ReasonCode.INVALID_REFERENCE,
            entity_id=str(tid),
            resume_ref=ov_rel,
            return_stage="4",
        )
        exists_ov = (ov_rel in vfiles) or (_owner._read_bytes(root, ov_rel, optional=True) is not None)
        _owner._require(
            exists_ov,
            f"existing overlay file {ov_rel} in post-sync tree",
            ov_rel,
            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            entity_id=str(tid),
            resume_ref=ov_rel,
            return_stage="4",
        )
    add_evidence = list(entry.get("add_evidence_refs", []))
    add_acceptance = list(entry.get("add_acceptance", []))
    replace_acceptance = entry.get("replace_acceptance")

    for item in add_acceptance:
        _owner._require(
            type(item) is str and "Refs:" in item,
            "acceptance entry containing 'Refs:'",
            item,
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=str(tid),
            resume_ref=_owner.TRIPLET["back"],
            return_stage="4",
        )
    return add_contracts, add_overlays, add_evidence, add_acceptance, replace_acceptance


def _sync_view_row(
    _owner,
    row,
    tid,
    add_contracts,
    add_overlays,
    add_evidence,
    add_acceptance,
    replace_acceptance,
    binding_path,
):
    existing_acc = list(row.get("acceptance", []))
    if replace_acceptance is not None:
        # Anti-weakening: every existing acceptance entry must remain intact and all entries need Refs:.
        for item in replace_acceptance:
            _owner._require(
                type(item) is str and "Refs:" in item,
                "acceptance entry containing 'Refs:'",
                item,
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                entity_id=str(tid),
                return_stage="4",
            )
        missing_existing = [old for old in existing_acc if old not in replace_acceptance]
        _owner._require(
            not missing_existing,
            "no acceptance weakening (all existing acceptance entries retained)",
            {"task_id": tid, "dropped_acceptance": missing_existing},
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=str(tid),
            return_stage="4",
        )
        merged_acc = list(dict.fromkeys([*replace_acceptance, *add_acceptance]))
        row["acceptance"] = merged_acc
    elif add_acceptance:
        row["acceptance"] = list(dict.fromkeys([*existing_acc, *add_acceptance]))

    if add_contracts:
        row["contractRefs"] = sorted(set(row.get("contractRefs", [])) | set(add_contracts))
    if add_overlays:
        row["overlay_refs"] = list(dict.fromkeys([*row.get("overlay_refs", []), *add_overlays]))
    row["evidence_refs"] = list(
        dict.fromkeys([*row.get("evidence_refs", []), *add_evidence, binding_path])
    )


def _sync_master_refs(_owner, m_row, add_contracts, add_overlays):
    if add_overlays and not str(m_row.get("overlay") or "").strip():
        m_row["overlay"] = add_overlays[0]
    if add_contracts or add_overlays:
        details_lines = str(m_row.get("details") or "").splitlines()
        if add_overlays:
            marker = "Overlays: " + "; ".join(add_overlays)
            if marker not in details_lines:
                details_lines.append(marker)
        if add_contracts:
            marker = "ContractRefs: " + "; ".join(sorted(set(add_contracts)))
            if marker not in details_lines:
                details_lines.append(marker)
        m_row["details"] = "\n".join(line for line in details_lines if line)


def _apply_triplet_ref_sync(
    _owner,
    *,
    root: Path,
    triplet: dict[str, Any],
    sync_entries: list[dict[str, Any]],
    allowed_task_ids: set[int],
    allowed_events: set[str],
    binding_path: str,
    virtual_files: dict[str, bytes] | None,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Sync contractRefs/overlay_refs/evidence_refs/additive acceptance while strictly forbidding weakening."""
    master_doc = _owner.deepcopy(triplet["docs"]["master"])
    back_rows = _owner.deepcopy(triplet["docs"]["back"])
    gameplay_rows = _owner.deepcopy(triplet["docs"]["gameplay"])
    master_by_id = {row["id"]: row for row in master_doc["master"]["tasks"]}
    back_by_tid = {row["taskmaster_id"]: row for row in back_rows}
    gameplay_by_tid = {row["taskmaster_id"]: row for row in gameplay_rows}
    vfiles = virtual_files or {}
    affected_tids: set[int] = set()

    for entry in sync_entries:
        tid = entry["task_id"]
        _owner._require(
            tid in allowed_task_ids,
            "conserved 3C/4 task_id for triplet_ref_sync",
            tid,
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            entity_id=str(tid),
            resume_ref=_owner.TRIPLET["master"],
            return_stage="3C",
        )
        affected_tids.add(tid)
        add_contracts, add_overlays, add_evidence, add_acceptance, replace_acceptance = _validate_added_refs(_owner,
            root, entry, tid, allowed_events, vfiles,
        )

        views_touched = [r for r in (back_by_tid.get(tid), gameplay_by_tid.get(tid)) if r is not None]
        _owner._require(
            bool(views_touched),
            "at least one view row for synced task_id",
            tid,
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            entity_id=str(tid),
            return_stage="3C",
        )
        for row in views_touched:
            _sync_view_row(_owner,
                row, tid, add_contracts, add_overlays, add_evidence, add_acceptance, replace_acceptance, binding_path,
            )

        # Keep master task details synchronized without touching status/subtasks/id or clobbering shared overlay.
        m_row = master_by_id[tid]
        _sync_master_refs(_owner, m_row, add_contracts, add_overlays)

    # Validate affected task_ids with check_task_contract_refs rules against post-sync EventTypes & views.
    _triplet_checks._verify_affected_triplet_refs(_owner, root, affected_tids, back_by_tid, gameplay_by_tid, allowed_events)

    _owner.records.TaskJoinContext(master=master_doc, back=back_rows, gameplay=gameplay_rows).indexes()
    return master_doc, back_rows, gameplay_rows
