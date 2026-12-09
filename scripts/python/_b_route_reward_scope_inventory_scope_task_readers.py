"""Scope task readers."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _extract_master_tasks(_owner, parsed_json: dict[str, Any]) -> list[dict[str, Any]]:
    master_doc = parsed_json.get(".taskmaster/tasks/tasks.json")
    if not isinstance(master_doc, dict):
        return []
    master = master_doc.get("master")
    if not isinstance(master, dict):
        return []
    tasks = master.get("tasks")
    return [t for t in tasks if isinstance(t, dict)] if isinstance(tasks, list) else []


def _extract_view_by_tid(_owner, doc: Any) -> dict[int, dict[str, Any]]:
    if not isinstance(doc, list):
        return {}
    out: dict[int, dict[str, _owner.Any]] = {}
    for row in doc:
        if isinstance(row, dict) and type(row.get("taskmaster_id")) is int:
            out[int(row["taskmaster_id"])] = row
    return out


def _text_mentions_change_delta(_owner, text: str) -> list[str]:
    low = text.casefold()
    return [m for m in _owner._CHANGE_DELTA_MARKERS if m in low]


def _collect_json_files_two_level(_owner, root: Path, base_rel: str, *, allow_logs: bool, diagnostics: list[dict[str, Any]], expected_desc: str) -> list[tuple[str, bool]]:
    """Bounded 1-level and 2-level JSON discovery with no_reparse BEFORE every stat call."""
    out: list[tuple[str, bool]] = []
    base_dir = root / base_rel
    if not _owner.os.path.lexists(base_dir):
        return out
    try:
        _owner.inventory.safe_input(root, base_rel, allow_logs=allow_logs)
        _owner.observability._check_ancestors_no_reparse(root, base_dir)
        _owner.inventory.no_reparse(base_dir)
        if not base_dir.is_dir():
            return out
        for entry in sorted(base_dir.iterdir(), key=lambda p: p.name)[:200]:
            _owner.inventory.no_reparse(entry)
            if entry.is_file() and entry.suffix.lower() == ".json":
                out.append((f"{base_rel}/{entry.name}", allow_logs))
            elif entry.is_dir():
                for sub in sorted(entry.iterdir(), key=lambda p: p.name)[:200]:
                    _owner.inventory.no_reparse(sub)
                    if sub.is_file() and sub.suffix.lower() == ".json":
                        out.append((f"{base_rel}/{entry.name}/{sub.name}", allow_logs))
    except (ValueError, OSError) as exc:
        diagnostics.append(_owner._diag(
            _owner._classify_read_exc(exc),
            _owner.codec.Stage.PATH,
            base_rel,
            expected_desc,
            str(exc)[:200],
            base_rel,
        ))
    return out
