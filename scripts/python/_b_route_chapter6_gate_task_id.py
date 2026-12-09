"""Chapter6 gate task id."""

from __future__ import annotations

from typing import Any


def parse_strict_task_id(_owner, raw: Any) -> int:
    """Validate strictly ASCII positive integer task_id (rejects non-ASCII digits like superscript 1)."""
    if type(raw) is int and not isinstance(raw, bool):
        if raw >= 1:
            return _owner.codec.validate_task_id(raw)
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            stage=_owner.codec.Stage.CONTENT,
            expected="ASCII positive integer task_id",
            actual=raw,
        )
    if type(raw) is str:
        if _owner.STRICT_TASK_ID_RE.fullmatch(raw) is not None:
            return _owner.codec.validate_task_id(int(raw))
    _owner._fail(
        _owner.codec.ReasonCode.INVALID_ARGUMENT,
        stage=_owner.codec.Stage.CONTENT,
        expected="ASCII positive integer task_id matching ^[1-9][0-9]*$",
        actual=raw,
    )
    raise AssertionError("unreachable")
