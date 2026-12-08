"""Binding safe paths and diagnostics."""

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


def _safe_read_json(_owner, root: Path, rel: str, diagnostics: list[dict[str, Any]], *, allow_logs: bool, optional: bool) -> tuple[Any, str | None, bytes | None]:
    try:
        raw = _owner._safe_read_bytes(root, rel, allow_logs=allow_logs)
    except FileNotFoundError:
        if optional:
            return None, None, None
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            _owner.codec.Stage.PATH,
            rel,
            "existing repository JSON file",
            "missing",
            rel,
        ))
        return None, None, None
    except (OSError, ValueError) as exc:
        diagnostics.append(_owner._diag(
            _owner._classify_read_exc(exc),
            _owner.codec.Stage.PATH,
            rel,
            "readable non-reparse repository JSON file",
            str(exc)[:200],
            rel,
        ))
        return None, None, None
    try:
        doc = _owner.codec.strict_json_loads(raw)
    except _owner.codec.CodecError as exc:
        d = exc.diagnostic.to_dict()
        if d.get("entity_id") is None:
            d["entity_id"] = rel
        if d.get("resume_ref") is None:
            d["resume_ref"] = rel
        diagnostics.append(d)
        return None, _owner.codec.raw_digest(raw), raw
    return doc, _owner.codec.raw_digest(raw), raw


def _encode_json_bytes(_owner, value: Any) -> bytes:
    return (_owner.json.dumps(value, ensure_ascii=True, allow_nan=False, indent=2) + "\n").encode("utf-8")


def _write_temp_file(_owner, base: Path, rel: str, data: bytes) -> Path:
    dest = base.joinpath(*rel.split("/"))
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest
