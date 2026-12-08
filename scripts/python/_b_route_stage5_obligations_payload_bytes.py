"""Stage5 obligations payload bytes."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _compact_json(_owner, value: Any) -> str:
    _owner.codec.validate_json_value(value)
    return _owner.json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _encode_b64(_owner, raw: bytes | None) -> str | None:
    return None if raw is None else _owner.base64.b64encode(raw).decode("ascii")


def _decode_b64(_owner, value: Any) -> bytes | None:
    if value is None:
        return None
    try:
        return _owner.base64.b64decode(value, validate=True)
    except (ValueError, TypeError):
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_JSON,
            "valid base64 raw bytes",
            "invalid base64",
            stage=_owner.codec.Stage.DECODE,
            return_stage="5",
        )


def _read_bytes(_owner, root: Path, relative: str, *, optional: bool) -> bytes | None:
    path = _owner.journal._operation_path(root, relative)
    if optional and not path.exists():
        return None
    return _owner.codec.read_reference_bytes(root, relative)


def _is_substantive_text(_owner, value: Any) -> bool:
    if type(value) is not str:
        return False
    stripped = value.strip()
    if not stripped:
        return False
    return _owner._NA_VALUE_RE.fullmatch(stripped) is None
