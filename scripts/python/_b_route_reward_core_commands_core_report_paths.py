"""Core report paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _validate_logs_input_path(_owner, root: Path, rel: Any, name: str) -> str:
    if type(rel) is not str or not rel.strip() or rel != rel.strip():
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            _owner.codec.Stage.PATH,
            name,
            "nonempty repository-relative logs/**/*.json path",
            rel,
            None,
        ))
    norm = rel.replace("\\", "/")
    if not (norm.startswith("logs/") and norm.endswith(".json")):
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            _owner.codec.Stage.PATH,
            name,
            "repository-relative logs/**/*.json path",
            rel,
            None,
        ))
    target = _owner._safe_path(root, norm, allow_logs=True)
    if not target.is_file():
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            _owner.codec.Stage.PATH,
            norm,
            "existing dotnet summary JSON under logs/**",
            "missing",
            norm,
        ))
    return norm


def validate_core_report_path(_owner, root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate non-reserved logs/**/*.json report path with ancestor no_reparse and no overwrite."""
    return _owner.alignment.validate_alignment_report_path(root, report_rel)


def write_core_report(_owner, root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Atomically write an exclusive JSON report under non-reserved logs/**/*.json."""
    return _owner.alignment.write_alignment_report(root, report_rel, payload)
