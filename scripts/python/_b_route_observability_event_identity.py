"""Observability event identity."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def canonical_event_id(_owner, event_payload: dict[str, Any]) -> str:
    """Compute canonical event_id identically to _b_route_evidence_reuse.append_deduplicated_event."""
    explicit_id = event_payload.get("event_id")
    if isinstance(explicit_id, str) and explicit_id.strip():
        return explicit_id.strip()
    canonical_body = {k: v for k, v in event_payload.items() if k not in _owner._VOLATILE_EVENT_FIELDS}
    return _owner.codec.canonical_digest(canonical_body)


def _rel_posix(_owner, root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        try:
            return path.resolve().relative_to(root).as_posix()
        except ValueError:
            return path.name
