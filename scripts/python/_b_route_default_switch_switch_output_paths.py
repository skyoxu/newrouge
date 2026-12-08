"""Switch output paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def validate_rehearsal_log_path(_owner, root: Path | str, log_rel: Any, *, require_non_existing: bool) -> tuple[Path, str, Path]:
    """Validate optional --rehearsal-log path strictly under non-reserved logs/**/*.json."""
    target, cleaned, root_path = _owner.observability.validate_reserved_log_write_path(
        root, log_rel, suffix=".json", field="rehearsal_log",
    )
    if _owner.alignment._is_alignment_reserved_report_path(cleaned):
        _owner._fail(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            "non-reserved logs/**/*.json path",
            cleaned,
            resume_ref=cleaned,
            stage=_owner.codec.Stage.PATH,
        )
    _owner.observability._check_ancestors_no_reparse(root_path, target)
    if _owner.os.path.lexists(target):
        _owner.inventory.no_reparse(target)
        if require_non_existing:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                "non-existing rehearsal_log path (no overwrite)",
                cleaned,
                resume_ref=cleaned,
                stage=_owner.codec.Stage.TARGET,
            )
    return target, cleaned, root_path


def validate_switch_report_path(_owner, root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate optional --report path strictly under non-reserved logs/**/*.json without overwrite."""
    return _owner.alignment.validate_alignment_report_path(root, report_rel)


def write_switch_report(_owner, root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Write optional --report strictly under non-reserved logs/**/*.json without overwrite."""
    return _owner.alignment.write_alignment_report(root, report_rel, payload)
