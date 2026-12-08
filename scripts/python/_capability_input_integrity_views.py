"""Verify and chunk complete Capability task-view evidence."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _task_view_requirement_refs(m, row: dict[str, Any]) -> set[str]:
    refs: set[str] = set()
    for key in ("requirement_ids", "semantic_refs", "requirement_refs", "requirement_ref"):
        values = row.get(key, [])
        if isinstance(values, str):
            values = [values]
        if not isinstance(values, list) or any(not isinstance(value, (str, int)) for value in values):
            raise ValueError(f"capability_input_integrity_invalid_task_requirement_refs:{key}")
        refs.update(str(value).strip() for value in values if str(value).strip())
    return refs


def _task_view_is_active(m, row: dict[str, Any], master_statuses: dict[str, str] | None) -> bool:
    """Only active task views are model-generation evidence.

    Retired/cancelled views remain available for audit history, but their old
    semantic references must never be projected into a new Capability input.
    """
    identity = row.get("taskmaster_id", row.get("id"))
    if master_statuses is not None and str(identity) not in master_statuses:
        return False
    master_status = master_statuses.get(str(identity)) if master_statuses is not None else None
    status = str(master_status if master_status is not None else row.get("status", "active")).strip().casefold()
    return status not in {"cancelled", "retired", "superseded"}


def _load_master_task_statuses(m, workspace: Path) -> dict[str, str] | None:
    """Load the master task status map when the prepared bundle contains it."""
    path = workspace / "analysis-input" / "task-master.json"
    if not path.is_file():
        return None
    payload = m.load_json(path, {})
    rows = m.task_master_rows(payload)
    if not isinstance(rows, list):
        raise ValueError("capability_input_integrity_invalid_task_master")
    result: dict[str, str] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("capability_input_integrity_invalid_task_master_row")
        identity = m.task_master_identity(row)
        if identity is None:
            continue
        key = str(identity)
        if key in result:
            raise ValueError("capability_input_integrity_duplicate_task_master_id:" + key)
        result[key] = m.task_master_status(row)
    return result


def task_view_batch_rows(m, workspace: Path, batch_index: dict[str, Any]) -> tuple[list[dict[str, list[dict[str, Any]]]], dict[str, Any]]:
    """Pack complete task-view rows into the Requirement batches they support."""
    rows = batch_index.get("batches")
    if not isinstance(rows, list) or not rows:
        raise ValueError("capability_input_integrity_batch_count_mismatch")
    requirements_by_batch = [
        {str(value) for value in row.get("requirement_ids", [])}
        for row in rows
    ]
    selected: list[dict[str, list[dict[str, Any]]]] = [dict() for _ in rows]
    coverage: dict[str, Any] = {"views": {}, "batch_row_counts": [0] * len(rows)}
    view_dir = workspace / "analysis-input" / "task-views"
    if not view_dir.is_dir():
        return [dict() for _ in rows], coverage
    prepared = m.load_json(workspace / "analysis-input/analysis-index.json", {})
    expected_view_files = {str(name) for name in prepared.get("files", {})
                           if str(name).startswith("task-views/")}
    discovered_paths = list(view_dir.rglob("*.json"))
    if any(path.parent != view_dir for path in discovered_paths):
        raise ValueError("capability_input_integrity_nested_task_view_unsupported")
    discovered = {"task-views/" + path.name for path in discovered_paths}
    if discovered != expected_view_files:
        raise ValueError("capability_input_integrity_task_view_inventory_mismatch")
    identities: set[str] = set()
    master_statuses = m._load_master_task_statuses(workspace)
    for path in sorted(view_dir.rglob("*.json"), key=lambda value: value.as_posix()):

        rel, payload = _read_task_view(m, path, view_dir, workspace)
        assignments = _assign_view_rows(
            m, path, view_dir, rel, payload, identities, master_statuses, requirements_by_batch, selected, coverage,
        )
        _register_view_coverage(m, path, view_dir, rel, payload, master_statuses, assignments, coverage)
    return selected, coverage


def task_view_batch_sections(m, workspace: Path, batch_index: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    """Serialize complete task-view rows for their assigned model batches."""
    selected, coverage = m.task_view_batch_rows(workspace, batch_index)
    sections: list[str] = []
    for view_rows in selected:
        if not view_rows:
            sections.append("")
            continue
        fragments = [
            "===== COMPLETE TASK-VIEW ROWS FOR THIS REQUIREMENT BATCH =====",
            "Rows are complete authoritative objects. Preserve every field and value; "
            "a row may repeat when it references multiple Requirement batches.",
        ]
        for rel in sorted(view_rows):
            fragments.extend([
                f"===== FILE: {rel} (batch-scoped complete rows) =====",
                m.json.dumps(view_rows[rel], ensure_ascii=False, separators=(",", ":")),
                f"===== END FILE: {rel} (batch-scoped complete rows) =====",
            ])
        sections.append("\n".join(fragments))
    return sections, coverage


def task_view_payload_chunks(m, workspace: Path, *, char_budget: int) -> list[dict[str, list[dict[str, Any]]]]:
    """Split complete task-view rows into size-bounded, independently addressable chunks."""
    if char_budget < 1000:
        raise ValueError("Capability task-view chunk char budget must be at least 1000")
    analysis = workspace / "analysis-input"
    batch_index = m.load_json(analysis / "model-batches/batch-index.json", {})
    # Reuse the strict identity/reference checks before repartitioning rows.
    m.task_view_batch_rows(workspace, batch_index)
    master_statuses = m._load_master_task_statuses(workspace)
    view_dir = analysis / "task-views"
    rows: list[tuple[str, dict[str, Any]]] = []
    for path in sorted(view_dir.glob("*.json"), key=lambda value: value.name):
        payload = m.codec.strict_json_loads(path.read_text(encoding="utf-8"))
        rel = f"task-views/{path.name}"
        rows.extend((rel, item) for item in payload
                    if m._task_view_is_active(item, master_statuses))
    from _capability_task_evidence import workspace_encoding
    grouped = workspace_encoding(workspace) == "lossless-v1"
    if grouped:
        # Keep views of one master task together. Each row retains its original
        # file/array position in the expansion map; coverage uses original IDs.
        groups: dict[str, list[tuple[str, dict[str, Any]]]] = {}
        for rel, row in rows:
            groups.setdefault(str(row.get("taskmaster_id", row.get("id"))), []).append((rel, row))
        units = list(groups.values())
    else:
        units = [[item] for item in rows]
    chunks: list[dict[str, list[dict[str, Any]]]] = []
    current: dict[str, list[dict[str, Any]]] = {}
    current_chars = 0
    seen: set[str] = set()
    for unit in units:
        unit_chars = sum(len(m.json.dumps(row, ensure_ascii=False, separators=(",", ":"))) for _, row in unit)
        if current and current_chars + unit_chars > char_budget:
            chunks.append(current)
            current, current_chars = {}, 0
        for rel, row in unit:
            identity = f"{rel}#{row.get('taskmaster_id', row.get('id', ''))}"
            if identity in seen:
                raise ValueError("capability_input_integrity_duplicate_task_view_id:" + identity)
            seen.add(identity)
            current.setdefault(rel, []).append(row)
        current_chars += unit_chars
    if current:
        chunks.append(current)
    positions = {(rel, str(row.get("taskmaster_id", row.get("id")))): ordinal for ordinal, (rel, row) in enumerate(rows)}
    for chunk in chunks:
        for rel, items in chunk.items():
            items.sort(key=lambda row: positions[(rel, str(row.get("taskmaster_id", row.get("id"))))])
    expected = {
        f"{rel}#{row.get('taskmaster_id', row.get('id', ''))}"
        for rel, row in rows
    }
    if seen != expected:
        raise ValueError("capability_input_integrity_task_view_chunk_coverage_mismatch")
    return chunks


def _read_task_view(m, path, view_dir, workspace):
    if path.is_symlink() or not path.resolve().is_relative_to(view_dir.resolve()):
        raise ValueError(f"capability_input_integrity_unsafe_task_view:{path.name}")
    rel = path.resolve().relative_to(workspace.resolve()).as_posix()
    try:
        payload = m.codec.strict_json_loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, m.codec.CodecError) as exc:
        raise ValueError(f"capability_input_integrity_invalid_task_view:{rel}") from exc
    if not isinstance(payload, list):
        raise ValueError(f"capability_input_integrity_invalid_task_view_rows:{rel}")
    return rel, payload



def _assign_view_rows(
    m, path, view_dir, rel, payload, identities, master_statuses, requirements_by_batch, selected, coverage,
):
    assignments: list[list[int]] = []
    for row_index, item in enumerate(payload):
        if not isinstance(item, dict):
            raise ValueError(f"capability_input_integrity_invalid_task_view_row:{rel}:{row_index}")
        identity = item.get("taskmaster_id", item.get("id"))
        if (isinstance(identity, bool) or not isinstance(identity, (str, int))
                or not str(identity).strip()):
            raise ValueError(f"capability_input_integrity_task_view_id_missing:{rel}:{row_index}")
        identity_key = f"{path.relative_to(view_dir).as_posix()}#{identity}"
        if identity_key in identities:
            raise ValueError(f"capability_input_integrity_duplicate_task_view_id:{identity_key}")
        identities.add(identity_key)
        if not m._task_view_is_active(item, master_statuses):
            continue
        refs = m._task_view_requirement_refs(item)
        unknown_refs = refs.difference(set().union(*requirements_by_batch))
        if unknown_refs:
            raise ValueError(
                f"capability_input_integrity_unknown_task_requirement_ref:{rel}:{row_index}:"
                f"{','.join(sorted(unknown_refs))}"
            )
        matches = [index for index, allowed in enumerate(requirements_by_batch)
                   if refs.intersection(allowed)] or [0]
        assignments.append(matches)
        for index in matches:
            selected[index].setdefault(rel, []).append(item)
            coverage["batch_row_counts"][index] += 1
    return assignments



def _register_view_coverage(m, path, view_dir, rel, payload, master_statuses, assignments, coverage):
    orphaned_count = (
        sum(1 for item in payload
            if master_statuses is not None
            and str(item.get("taskmaster_id", item.get("id"))) not in master_statuses)
    )
    cancelled_count = sum(
        1 for item in payload
        if master_statuses is not None
        and str(item.get("taskmaster_id", item.get("id"))) in master_statuses
        and str(master_statuses[str(item.get("taskmaster_id", item.get("id")))])
        .strip().casefold() == "cancelled"
    ) if master_statuses is not None else sum(
        1 for item in payload if str(item.get("status", "active")).strip().casefold() == "cancelled"
    )
    coverage["views"][rel] = {
        "row_count": len(payload),
        "active_row_count": sum(1 for item in payload if m._task_view_is_active(item, master_statuses)),
        "excluded_inactive_row_count": sum(1 for item in payload if not m._task_view_is_active(item, master_statuses)),
        "excluded_cancelled_row_count": cancelled_count,
        "excluded_orphaned_row_count": orphaned_count,
        "sha256": m.file_sha(path),
        "row_keys": [f"{path.relative_to(view_dir).as_posix()}#{item.get('taskmaster_id', item.get('id'))}"
                     for item in payload if m._task_view_is_active(item, master_statuses)],
        "assigned_batch_indexes": assignments,
    }
    from _capability_task_evidence import validate_partition
    excluded = []
    for ordinal, item in enumerate(payload):
        if m._task_view_is_active(item, master_statuses):
            continue
        key = str(item.get("taskmaster_id", item.get("id")))
        status = master_statuses.get(key, "orphaned") if master_statuses is not None else item.get("status", "active")
        excluded.append({"id": f"{path.name}#{key}", "status": status,
            "exclusion_reason": "orphaned_view" if status == "orphaned" else "inactive_master_task",
            "json_pointer": "/" + str(ordinal), "sha256": m.canonical_sha(item)})
    validate_partition([f"{path.name}#{item.get('taskmaster_id', item.get('id'))}" for item in payload],
                       coverage["views"][rel]["row_keys"], [row["id"] for row in excluded])
    coverage["views"][rel]["excluded_rows"] = excluded
