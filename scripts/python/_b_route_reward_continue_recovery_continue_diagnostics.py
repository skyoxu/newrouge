"""Continue diagnostics."""

from __future__ import annotations

from typing import Any


def _diag(_owner, code: codec.ReasonCode, stage: codec.Stage, entity_id: Any, expected: Any, actual: Any, resume_ref: str | None) -> dict[str, Any]:
    return _owner.codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref).to_dict()
