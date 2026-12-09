"""Chapter6 recovery diagnostics."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _diag(
    _owner, code: codec.ReasonCode, *, stage: codec.Stage, entity_id: str | None, expected: Any,
    actual: Any, resume_ref: str | None,
) -> dict[str, Any]:
    return _owner.codec.Diagnostic(
        code,
        stage,
        entity_id,
        expected,
        actual,
        resume_ref,
    ).to_dict()


def _safe_read_json(_owner, path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        loaded = _owner.codec.strict_json_loads(path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else None
    except (OSError, ValueError, _owner.codec.CodecError):
        return None
