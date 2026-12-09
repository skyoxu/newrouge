"""Core read guards."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _diag(_owner, code: codec.ReasonCode, stage: codec.Stage, entity_id: Any, expected: Any, actual: Any, resume_ref: str | None) -> dict[str, Any]:
    return _owner.codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref).to_dict()


def _classify_read_exc(_owner, exc: BaseException) -> codec.ReasonCode:
    if isinstance(exc, FileNotFoundError):
        return _owner.codec.ReasonCode.FILE_NOT_FOUND
    if isinstance(exc, UnicodeDecodeError):
        return _owner.codec.ReasonCode.INVALID_UTF8
    if isinstance(exc, ValueError):
        return _owner.codec.ReasonCode.UNSAFE_PATH
    return _owner.codec.ReasonCode.READ_ERROR


def validate_id_arg(_owner, value: Any, name: str) -> str:
    if type(value) is not str or not value.strip() or value != value.strip() or not _owner._ID_RE.fullmatch(value):
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            _owner.codec.Stage.TARGET,
            name,
            f"safe nonempty identifier for --{name.replace('_', '-')}",
            value,
            None,
        ))
    return value


def _safe_path(_owner, root: Path, rel: str, *, allow_logs: bool) -> Path:
    target = _owner.inventory.safe_input(root, rel, allow_logs=allow_logs)
    _owner.observability._check_ancestors_no_reparse(root, target)
    if _owner.os.path.lexists(target):
        _owner.inventory.no_reparse(target)
    return target


def _safe_read_bytes(_owner, root: Path, rel: str, *, allow_logs: bool) -> bytes:
    target = _owner._safe_path(root, rel, allow_logs=allow_logs)
    if not _owner.os.path.lexists(target):
        raise FileNotFoundError(rel)
    if not target.is_file():
        raise OSError(f"not a regular file: {rel}")
    return target.read_bytes()


def _safe_read_text(_owner, root: Path, rel: str, diagnostics: list[dict[str, Any]], *, allow_logs: bool) -> str | None:
    try:
        raw = _owner._safe_read_bytes(root, rel, allow_logs=allow_logs)
    except (OSError, ValueError) as exc:
        diagnostics.append(_owner._diag(
            _owner._classify_read_exc(exc),
            _owner.codec.Stage.PATH,
            rel,
            "readable non-reparse UTF-8 file",
            str(exc)[:200],
            rel,
        ))
        return None
    try:
        return raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_UTF8,
            _owner.codec.Stage.CONTENT,
            rel,
            "valid UTF-8 text",
            str(exc)[:200],
            rel,
        ))
        return None


def _safe_read_json(_owner, root: Path, rel: str, diagnostics: list[dict[str, Any]], *, allow_logs: bool) -> dict[str, Any] | None:
    try:
        raw = _owner._safe_read_bytes(root, rel, allow_logs=allow_logs)
    except (OSError, ValueError) as exc:
        diagnostics.append(_owner._diag(
            _owner._classify_read_exc(exc),
            _owner.codec.Stage.PATH,
            rel,
            "readable non-reparse JSON file",
            str(exc)[:200],
            rel,
        ))
        return None
    try:
        parsed = _owner.codec.strict_json_loads(raw)
    except _owner.codec.CodecError as exc:
        d = exc.diagnostic.to_dict()
        if d.get("entity_id") is None:
            d["entity_id"] = rel
        if d.get("resume_ref") is None:
            d["resume_ref"] = rel
        diagnostics.append(d)
        return None
    if type(parsed) is not dict:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.SCHEMA_MISMATCH,
            _owner.codec.Stage.CONTENT,
            rel,
            "JSON object",
            type(parsed).__name__,
            rel,
        ))
        return None
    return parsed


def _normalized_text_digest(_owner, raw: bytes) -> str:
    raw.decode("utf-8-sig", errors="strict")
    lf_bytes = raw.replace(b"\r\n", b"\n")
    return "sha256:" + _owner.hashlib.sha256(lf_bytes).hexdigest()
