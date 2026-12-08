"""Entrypoint parity page route."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _resolve_defect_routing_for_page(
    _owner,
    root_path: Path,
    tid: int,
    *,
    run_dir: Path | None,
    recovery_result: dict[str, Any] | None,
) -> dict[str, Any] | None:
    effective_run_dir = run_dir
    if effective_run_dir is None and isinstance(recovery_result, dict):
        latest_durable = str((recovery_result.get("durable_signals") or {}).get("latest_durable_run_dir") or "").strip()
        if latest_durable:
            try:
                cand = _owner.inventory.safe_input(root_path, _owner._norm_rel(latest_durable), allow_logs=True)
                if cand.is_dir():
                    effective_run_dir = cand
            except (_owner.codec.CodecError, ValueError, OSError):
                effective_run_dir = None
    try:
        return _owner.defect_routing.build_chapter6_handoff_summary(
            root_path,
            tid,
            run_dir=effective_run_dir,
            recovery_result=recovery_result,
        )
    except Exception:
        return None
