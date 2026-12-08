"""Observability value normalization."""

from __future__ import annotations

from typing import Any


def _validate_filter(_owner, name: str, value: Any) -> str | None:
    if value is None:
        return None
    if type(value) is not str or not value.strip() or value != value.strip():
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.CONTENT, name,
                     "nonempty unpadded filter string",
                     value if type(value) is str else type(value).__name__)
    if not _owner._ID_FILTER_RE.fullmatch(value):
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.CONTENT, name,
                     "canonical filter identifier", value)
    return value


def _sha256_bytes(_owner, data: bytes) -> str:
    return "sha256:" + _owner.hashlib.sha256(data).hexdigest()


def _parse_iso_seconds(_owner, value: Any) -> float | None:
    if type(value) is not str or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return _owner.datetime.fromisoformat(text).timestamp()
    except ValueError:
        return None


def _finite_nonneg_float(_owner, value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    f = float(value)
    if not _owner.math.isfinite(f) or f < 0.0:
        return None
    return round(f, 4)


def _positive_or_zero_int(_owner, value: Any) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def _first_nonneg_int(_owner, *values: Any) -> int | None:
    for val in values:
        parsed = _owner._positive_or_zero_int(val)
        if parsed is not None:
            return parsed
    return None


def _first_nonneg_float(_owner, *values: Any) -> float | None:
    for val in values:
        parsed = _owner._finite_nonneg_float(val)
        if parsed is not None:
            return parsed
    return None


def _normalize_attempt(_owner, value: Any, default: int | str) -> int | str:
    if isinstance(value, bool) or value is None:
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip():
        return value.strip()
    return default


def _normalize_request_identity(_owner, value: Any) -> str | None:
    """Canonicalize a dict/str request_identity without ever calling str(dict)."""
    if value is None:
        return None
    if isinstance(value, dict):
        sha = value.get("request_sha256")
        if isinstance(sha, str) and sha.strip():
            return sha.strip()
        try:
            return _owner.codec.canonical_digest(value)
        except (TypeError, ValueError):
            return None
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _locator(_owner, rel_path: str, sha: str | None) -> dict[str, Any]:
    return {"path": rel_path, "sha256": sha}
