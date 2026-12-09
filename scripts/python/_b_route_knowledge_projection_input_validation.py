"""Knowledge projection input validation."""

from __future__ import annotations

from typing import Any


def normalize_evidence_level(_owner, value: Any) -> str:
    if type(value) is not str:
        return "unverified"
    return _owner._EVIDENCE_ALIASES.get(value.strip().lower(), "unverified")


def _sha256(_owner, data: bytes) -> str:
    return "sha256:" + _owner.hashlib.sha256(data).hexdigest()


def _diag(
    _owner, code: codec.ReasonCode, stage: codec.Stage | None, entity: Any, expected: Any,
    actual: Any, resume_ref: str | None,
) -> dict[str, Any]:
    return _owner.codec.Diagnostic(code, stage, None if entity is None else str(entity), expected, actual,
                            resume_ref).to_dict()


def _invalid_argument(_owner, expected: Any, actual: Any, stage: codec.Stage, code: codec.ReasonCode) -> codec.CodecError:
    return _owner.codec.CodecError(_owner.codec.Diagnostic(code, stage, None, expected, actual, None))


def validate_mode(_owner, mode: Any) -> str:
    if type(mode) is not str or not mode.strip() or mode not in _owner.VALID_MODES:
        raise _owner._invalid_argument("mode in " + "|".join(_owner.VALID_MODES),
                                mode if type(mode) is str else type(mode).__name__)
    return mode


def validate_filter(_owner, name: str, value: Any) -> str | None:
    if value is None:
        return None
    if type(value) is not str or not _owner._FILTER_RE.fullmatch(value):
        raise _owner._invalid_argument(f"{name} matching {_owner._FILTER_RE.pattern}",
                                value if type(value) is str else type(value).__name__)
    return value


def _id(_owner, value: Any) -> str | None:
    """Portable identifier; bool/None/containers are rejected instead of being stringified."""
    if isinstance(value, bool) or value is None:
        return None
    if type(value) is int:
        return str(value)
    if type(value) is str and value.strip():
        return value
    return None
