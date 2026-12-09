"""Scope shared inputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _diag(_owner, code: codec.ReasonCode, stage: codec.Stage, entity_id: str | None, expected: Any, actual: Any, resume_ref: str | None) -> dict[str, Any]:
    return _owner.codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref).to_dict()


def _safe_read_bytes(_owner, root: Path, rel: str, *, allow_logs: bool) -> bytes:
    """Read a repository-relative file via safe_input + ancestor no_reparse + lexists."""
    target = _owner.inventory.safe_input(root, rel, allow_logs=allow_logs)
    _owner.observability._check_ancestors_no_reparse(root, target)
    if not _owner.os.path.lexists(target):
        raise FileNotFoundError(rel)
    _owner.inventory.no_reparse(target)
    if target.is_dir():
        raise IsADirectoryError(rel)
    return target.read_bytes()


def _classify_read_exc(_owner, exc: Exception) -> codec.ReasonCode:
    if isinstance(exc, UnicodeDecodeError):
        return _owner.codec.ReasonCode.INVALID_UTF8
    if isinstance(exc, ValueError):
        return _owner.codec.ReasonCode.UNSAFE_PATH
    if isinstance(exc, FileNotFoundError):
        return _owner.codec.ReasonCode.FILE_NOT_FOUND
    return _owner.codec.ReasonCode.READ_ERROR


def validate_rel_arg(_owner, value: Any, arg_name: str) -> str:
    """Validate an unpadded nonempty repository-relative path argument and strip leading './'."""
    if type(value) is not str or not value or value != value.strip():
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            _owner.codec.Stage.PATH,
            arg_name,
            f"unpadded nonempty repository-relative {arg_name} path",
            value,
            None,
        ))
    norm = value.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    if not norm:
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            _owner.codec.Stage.PATH,
            arg_name,
            f"unpadded nonempty repository-relative {arg_name} path",
            value,
            None,
        ))
    return norm


def _normalized_digest(_owner, rel: str, raw: bytes) -> tuple[str, Any | None]:
    """Return canonical normalized digest (JSON canonical or LF-normalized UTF-8 text) and optional parsed JSON."""
    if rel.endswith(".json"):
        parsed = _owner.codec.strict_json_loads(raw)
        return _owner.codec.canonical_digest(parsed), parsed
    raw.decode("utf-8-sig", errors="strict")
    lf_bytes = raw.replace(b"\r\n", b"\n")
    return "sha256:" + _owner.hashlib.sha256(lf_bytes).hexdigest(), None
