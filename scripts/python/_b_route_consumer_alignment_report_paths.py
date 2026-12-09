"""Report paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _is_alignment_reserved_report_path(_owner, cleaned: str) -> bool:
    if any(cleaned == prefix or cleaned.startswith(prefix + "/") for prefix in _owner.ALIGNMENT_RESERVED_REPORT_PREFIXES):
        return True
    parts = cleaned.split("/")
    if len(parts) >= 4 and parts[0] == "logs" and parts[1] == "ci" and _owner._DATE_DIR_RE.fullmatch(parts[2]):
        sub = parts[3]
        if sub in _owner._ALIGNMENT_DATED_RESERVED_NAMES:
            return True
        if any(sub.startswith(p) for p in _owner.observability._DATED_RESERVED_PREFIXES):
            return True
    return False


def validate_alignment_report_path(_owner, root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Pre-validate --report path: non-reserved logs/**/*.json, no reparse, and no overwrite."""
    target, cleaned, root_path = _owner.observability.validate_reserved_log_write_path(
        root, report_rel, suffix=".json", field="report",
    )
    if _owner._is_alignment_reserved_report_path(cleaned):
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            _owner.codec.Stage.PATH,
            "report",
            "path outside reserved operational and producer log directories",
            cleaned,
            cleaned,
        ))
    if _owner.os.path.lexists(target):
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.TARGET,
            "report",
            "non-existing report path (no overwrite)",
            cleaned,
            cleaned,
        ))
    return target, cleaned, root_path
