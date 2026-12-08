"""Binding cli and pointers."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _invoke_cli_json(_owner, fn: Any, argv: list[str]) -> tuple[int, dict[str, Any] | None]:
    buf = _owner.io.StringIO()
    with _owner.contextlib.redirect_stdout(buf):
        rc = fn(argv)
    raw_out = buf.getvalue().strip()
    if not raw_out:
        return rc, None
    try:
        parsed = _owner.codec.strict_json_loads(raw_out.encode("utf-8"))
        if type(parsed) is dict:
            return rc, parsed
    except _owner.codec.CodecError:
        pass
    return rc, None


def _snapshot_knowledge_pointers(_owner, root: Path) -> dict[str, str | None]:
    snap: dict[str, str | None] = {}
    for rel in _owner.KNOWLEDGE_POINTER_CANDIDATES:
        try:
            raw = _owner._safe_read_bytes(root, rel, allow_logs=False)
            snap[rel] = _owner.codec.raw_digest(raw)
        except (OSError, ValueError):
            snap[rel] = None
    return snap
