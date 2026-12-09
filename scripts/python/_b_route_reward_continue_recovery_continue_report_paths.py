"""Continue report paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def validate_continue_report_path(_owner, root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    return _owner.reward_core.validate_core_report_path(root, report_rel)


def write_continue_report(_owner, root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    return _owner.reward_core.write_core_report(root, report_rel, payload)
