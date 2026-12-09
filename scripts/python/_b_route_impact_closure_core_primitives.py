"""Governed impact closure core primitives."""

from __future__ import annotations

from typing import Any


def _err(_owner, code: codec.ReasonCode, expected: Any, actual: Any, entity: str | None, stage: codec.Stage) -> codec.CodecError:
    return _owner.codec.CodecError(_owner.codec.Diagnostic(code, stage, entity, expected, actual, None))


def _dumps(_owner, payload: Any) -> str:
    return _owner.json.dumps(payload, ensure_ascii=True, allow_nan=False, separators=(",", ":"))


def _canonical_bytes(_owner, value: Any) -> bytes:
    return _owner.json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _elapsed(_owner, started: float) -> float:
    return round(max(0.0, _owner.time.monotonic() - started), 6)
