"""Chapter4 binding public sync prepare."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_chapter4_binding_public_sync_contracts as _public_sync_contracts
import _b_route_chapter4_binding_public_sync_overlays as _public_sync_overlays


def _prepare_public_sync_entries(
    _owner,
    *,
    root: Path,
    public_changes: dict[str, Any] | None,
    saved_public_sync: list[dict[str, Any]] | None,
) -> tuple[list[dict[str, Any]], dict[str, bytes], dict[str, str]]:
    """Validate explicit contract/overlay changes and compute deterministic raw-byte sync entries."""
    event_types_rel = "Game.Core/Contracts/EventTypes.cs"
    existing_event_raw = _owner._read_bytes(root, event_types_rel, optional=True)

    # Load baseline event types map from disk (if present).
    event_types_map: dict[str, str] = {}
    if existing_event_raw is not None:
        for match in _owner.validate_contracts.EVENT_TYPES_CONST_PATTERN.finditer(
            existing_event_raw.decode("utf-8", errors="strict")
        ):
            event_types_map[match.group(1)] = match.group(2)

    if not public_changes:
        return [], {}, event_types_map

    contracts_changes = list(public_changes.get("contracts") or [])
    overlays_changes = list(public_changes.get("overlays") or [])
    if not contracts_changes and not overlays_changes:
        return [], {}, event_types_map

    saved_by_path = {row["path"]: row for row in (saved_public_sync or [])}
    virtual_files: dict[str, bytes] = {}
    sync_entries: list[dict[str, Any]] = []
    collected_event_constants: list[dict[str, str]] = []
    contract_paths_modified: list[str] = []

    # 1. Process EventTypes additions first so contract validation sees updated EventTypes.
    for item in contracts_changes:
        for ev in item.get("event_constants") or []:
            collected_event_constants.append(ev)

    event_types_map = _public_sync_contracts._prepare_event_type_constants(_owner,
        root, event_types_rel, existing_event_raw, saved_by_path, collected_event_constants, virtual_files, sync_entries, contract_paths_modified, event_types_map,
    )

    # 2. Process explicit contract .cs file changes.
    _public_sync_contracts._prepare_contract_files(_owner,
        root, event_types_rel, contracts_changes, saved_by_path, event_types_map, virtual_files, sync_entries, contract_paths_modified,
    )

    # 3. Process explicit Overlay Markdown changes (sha256-guarded incremental merge preserving tables/prose/code).
    _public_sync_overlays._prepare_overlay_files(_owner, root, overlays_changes, saved_by_path, virtual_files, sync_entries)

    # 4. Validate overlay backtick path resolution and contract backlinks against post-sync view.
    _public_sync_overlays._validate_post_sync_overlays(_owner, root, virtual_files, contract_paths_modified)

    sync_entries.sort(key=lambda row: row["path"])
    _owner._validate_public_sync_entries(sync_entries)
    return sync_entries, virtual_files, event_types_map
