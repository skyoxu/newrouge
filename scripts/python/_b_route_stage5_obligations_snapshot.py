"""Stage5 obligations snapshot."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _validate_manifest_decoupled(
    _owner, *, root: Path, manifest_rel: str, manifest_raw: bytes,
    master_tasks: dict[int, dict[str, Any]], entity_id: str,
    virtual_files: dict[str, bytes] | None,
) -> tuple[dict[str, Any], str]:
    obs = _owner.preflight.Observations(root)
    return _owner.input_set._validate_mvg_manifest_decoupled(
        root=root,
        manifest_rel=manifest_rel,
        manifest_raw=manifest_raw,
        observations=obs,
        master_tasks=master_tasks,
        entity_id=entity_id,
        candidate_overlay=virtual_files,
    )
