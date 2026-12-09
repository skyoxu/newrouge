"""Chapter6 recovery pending journal scan."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_chapter6_recovery_external_journal_inventory as _external_journal_inventory
import _b_route_chapter6_recovery_legacy_pending_inventory as _legacy_pending_inventory
import _b_route_chapter6_recovery_operation_journal_inventory as _operation_journal_inventory


def _inspect_pending_and_post_edits(
    _owner, root_path: Path, tid: int, *,
    scope_ids: list[str] | tuple[str, ...] | set[str] | None,
) -> dict[str, Any]:
    """Read-only inspection of pending markers, legacy apply journals, and B-route operations."""
    entity_id = str(tid)
    scope_set = {str(s) for s in scope_ids if str(s).strip()} if scope_ids is not None else None
    pending_ops: list[dict[str, Any]] = []

    legacy_routes, blocked = _legacy_pending_inventory._read_legacy_pending_routes(_owner, root_path, entity_id)
    if blocked is not None:
        return blocked
    if legacy_routes:
        blocked = _legacy_pending_inventory._check_legacy_recovery_journal_targets(_owner, root_path, entity_id, legacy_routes)
        if blocked is not None:
            return blocked
        return _legacy_pending_inventory._block_pending_legacy_route(_owner, legacy_routes, entity_id)
    blocked = _operation_journal_inventory._inspect_published_pending_operations(_owner, root_path, tid, scope_set, entity_id, pending_ops)
    if blocked is not None:
        return blocked
    blocked = _external_journal_inventory._scan_external_pending_journals(_owner, root_path, tid, scope_set, entity_id)
    if blocked is not None:
        return blocked

    return {
        "ok": True,
        "blocked": False,
        "reason_code": None,
        "reason": None,
        "return_stage": None,
        "resume_ref": None,
        "post_edit_preserved": True,
        "legacy_routes": [],
        "pending_operations": [],
        "diagnostics": [],
    }
