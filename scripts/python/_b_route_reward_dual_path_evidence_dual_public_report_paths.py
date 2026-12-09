"""Dual public report paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def validate_dual_path_report_path(_owner, root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate non-reserved logs/**/*.json report path with ancestor no_reparse and no overwrite."""
    return _owner.alignment.validate_alignment_report_path(root, report_rel)


def write_dual_path_report(_owner, root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Atomically write an exclusive JSON report under non-reserved logs/**/*.json."""
    return _owner.alignment.write_alignment_report(root, report_rel, payload)
