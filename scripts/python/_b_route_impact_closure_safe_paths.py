"""Governed impact closure safe paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _validate_root(_owner, root: Any) -> Path:
    if not isinstance(root, (str, Path)) or not str(root).strip():
        raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "nonempty repository root", type(root).__name__,
                   stage=_owner.codec.Stage.PATH)
    try:
        resolved = Path(root).resolve(strict=True)
    except OSError as exc:
        raise _owner._err(_owner.codec.ReasonCode.PATH_UNPROVABLE, "existing repository root directory", str(exc),
                   stage=_owner.codec.Stage.PATH) from exc
    if not resolved.is_dir():
        raise _owner._err(_owner.codec.ReasonCode.PATH_UNPROVABLE, "repository root directory", "not a directory",
                   stage=_owner.codec.Stage.PATH)
    try:
        for ancestor in reversed((resolved, *resolved.parents)):
            _owner.inventory.no_reparse(ancestor)
    except ValueError as exc:
        raise _owner._err(_owner.codec.ReasonCode.UNSAFE_PATH, "root without reparse ancestors", str(exc),
                   stage=_owner.codec.Stage.PATH) from exc
    return resolved


def _normalize_rel(_owner, value: Any, *, allow_logs: bool) -> str:
    path = _owner.codec.validate_reference_path(value)
    path = path.removeprefix("./")
    try:
        _owner.inventory.canonical_path(path, allow_logs=allow_logs)
    except ValueError as exc:
        raise _owner._err(_owner.codec.ReasonCode.UNSAFE_PATH, "canonical repository-relative POSIX path", str(exc),
                   stage=_owner.codec.Stage.PATH) from exc
    return path


def _safe_target(_owner, root: Path, rel: str, *, allow_logs: bool) -> Path:
    try:
        return _owner.inventory.safe_input(root, rel, allow_logs=allow_logs)
    except ValueError as exc:
        raise _owner._err(_owner.codec.ReasonCode.UNSAFE_PATH, "safe repository path without aliases or reparse points",
                   str(exc), entity=rel, stage=_owner.codec.Stage.PATH) from exc


def validate_output_path(_owner, root: Path, value: Any, *, suffix: str) -> tuple[Path, str]:
    """Validate an optional report/events path: canonical, under logs/, no reparse ancestors."""
    if type(value) is not str or not value.strip():
        raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, f"nonempty logs/**/*{suffix} path", value,
                   stage=_owner.codec.Stage.PATH)
    rel = _owner._normalize_rel(value, allow_logs=True)
    if not rel.startswith("logs/") or not rel.endswith(suffix) or rel == "logs/" + suffix:
        raise _owner._err(_owner.codec.ReasonCode.UNSAFE_PATH, f"repository-relative logs/**/*{suffix} path", rel,
                   stage=_owner.codec.Stage.PATH)
    target = _owner._safe_target(root, rel, allow_logs=True)
    return target, rel


def _read_bytes(_owner, root: Path, rel: str, *, allow_logs: bool) -> bytes | None:
    target = _owner._safe_target(root, rel, allow_logs=allow_logs)
    if not target.exists():
        return None
    if not target.is_file():
        raise _owner._err(_owner.codec.ReasonCode.READ_ERROR, "regular file", "not a file", entity=rel, stage=_owner.codec.Stage.PATH)
    try:
        return target.read_bytes()
    except OSError as exc:
        raise _owner._err(_owner.codec.ReasonCode.READ_ERROR, "readable file", str(exc), entity=rel, stage=_owner.codec.Stage.PATH) from exc


def _read_json(_owner, root: Path, rel: str, *, allow_logs: bool) -> tuple[Any, bytes] | None:
    raw = _owner._read_bytes(root, rel, allow_logs=allow_logs)
    if raw is None:
        return None
    return _owner.codec.strict_json_loads(raw), raw


def _file_exists(_owner, root: Path, rel: str, *, allow_logs: bool) -> bool:
    """Leaf and ancestor reparse-safe existence check (never a raw Path.is_file bypass)."""
    try:
        rel = _owner._normalize_rel(rel, allow_logs=allow_logs)
        target = _owner._safe_target(root, rel, allow_logs=allow_logs)
        _owner.inventory.no_reparse(target)
    except (_owner.codec.CodecError, ValueError):
        return False
    try:
        return target.is_file()
    except OSError:
        return False


def _safe_listdir(_owner, root: Path, rel: str, *, allow_logs: bool) -> tuple[list[str], list[str], bool]:
    """Return (files, dirs, safe) for one directory level without following reparse points."""
    try:
        target = _owner._safe_target(root, rel, allow_logs=allow_logs)
        if not target.exists():
            return [], [], True
        _owner.inventory.no_reparse(target)
        if not target.is_dir():
            return [], [], True
        files, dirs, safe = [], [], True
        with _owner.os.scandir(target) as entries:
            for entry in entries:
                if entry.is_symlink() or getattr(_owner.os.path, "isjunction", lambda _p: False)(entry.path):
                    safe = False
                elif entry.is_file(follow_symlinks=False):
                    files.append(entry.name)
                elif entry.is_dir(follow_symlinks=False):
                    dirs.append(entry.name)
        return sorted(files), sorted(dirs), safe
    except (_owner.codec.CodecError, ValueError, OSError):
        return [], [], False
