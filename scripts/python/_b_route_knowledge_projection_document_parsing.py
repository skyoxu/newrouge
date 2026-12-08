"""Knowledge projection document parsing."""

from __future__ import annotations

from typing import Any


def _strict_parse(
    _owner, ctx: _Context, raw: bytes | None, rel: str, *, blocking: bool, status: str,
    subject: dict[str, Any] | None,
) -> Any:
    """Strict JSON (UTF-8, no duplicate keys, no NaN/Infinity); failures emit a diagnostic."""
    if raw is None:
        return None
    try:
        return _owner.codec.strict_json_loads(raw)
    except _owner.codec.CodecError as err:
        diag = err.diagnostic
        ctx.issue(status, diag.reason_code, diag.stage or _owner.codec.Stage.DECODE, rel, diag.expected,
                  diag.actual, rel, blocking=blocking, subject=subject)
        return _owner._CORRUPT


def _load_document(_owner, ctx: _Context, rel: str, *, blocking: bool, subject: dict[str, Any] | None) -> Any:
    return _owner._strict_parse(ctx, ctx.read_any(rel), rel, blocking=blocking, subject=subject)
