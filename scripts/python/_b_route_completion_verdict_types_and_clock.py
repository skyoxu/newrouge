"""Completion verdict types and clock."""

from __future__ import annotations

from typing import Any


def _raw_hex(_owner, digest: str) -> str:
    return digest.removeprefix("sha256:")


def _strict_int(
    _owner, val: Any, *, field: str, entity_id: str | None, resume_ref: str | None,
    default: int | None,
) -> int:
    if val is None and default is not None:
        return default
    if type(val) is not int:
        raise _owner._err(
            _owner.codec.ReasonCode.INVALID_TYPE,
            _owner.codec.Stage.CONTENT,
            entity_id,
            f"strict integer for {field}",
            f"{type(val).__name__}:{val!r}",
            resume_ref,
        )
    return val


def _now(_owner) -> str:
    return _owner.datetime.now(_owner.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _elapsed(_owner, started: float) -> float:
    return round(max(0.0, _owner.time.monotonic() - started), 6)
