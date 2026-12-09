"""Observability io guards."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _is_safe_fs_segment(_owner, value: str | None) -> bool:
    """Only plain single-segment names ([A-Za-z0-9._-]+ without '..') may join onto a Path."""
    return (
        type(value) is str
        and bool(value)
        and value not in (".", "..")
        and ".." not in value
        and bool(_owner._FS_SEGMENT_RE.fullmatch(value))
    )


def _validate_root(_owner, root: Any) -> Path:
    if not isinstance(root, (str, Path)) or not str(root).strip():
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.PATH, None,
                     "nonempty repository root directory path", type(root).__name__)
    raw = Path(root)
    try:
        for ancestor in reversed((raw.absolute(), *raw.absolute().parents)):
            _owner.inventory.no_reparse(ancestor)
    except ValueError as exc:
        raise _owner._error(_owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, str(root),
                     "repository root without symlink or reparse point", str(exc)[:200]) from exc
    resolved = raw.resolve()
    if not resolved.is_dir():
        raise _owner._error(_owner.codec.ReasonCode.FILE_NOT_FOUND, _owner.codec.Stage.PATH, str(root),
                     "existing repository root directory", str(root))
    return resolved


def _check_ancestors_no_reparse(_owner, root: Path, target: Path) -> None:
    """Check every existing component from root to target (inclusive) for symlink/reparse points."""
    try:
        rel_parts = target.relative_to(root).parts
    except ValueError as exc:
        raise ValueError(f"Path outside repository root: {target}") from exc
    cur = root
    _owner.inventory.no_reparse(cur)
    for part in rel_parts:
        cur = cur / part
        if not _owner.os.path.lexists(cur):
            break
        _owner.inventory.no_reparse(cur)


def _safe_rel_path(_owner, root: Path, value: Any, *, field: str, allow_logs: bool) -> tuple[Path, str]:
    """Validate repo-relative path via safe_input + no_reparse BEFORE .resolve()."""
    if type(value) is not str or not value.strip() or value != value.strip():
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.PATH, field,
                     "nonempty unpadded repository-relative POSIX path",
                     value if type(value) is str else type(value).__name__)
    cleaned = value.removeprefix("./") if value.startswith("./") else value
    try:
        _owner.inventory.canonical_path(cleaned, allow_logs=allow_logs)
        target = _owner.inventory.safe_input(root, cleaned, allow_logs=allow_logs)
        _owner.inventory.no_reparse(target)
    except ValueError as exc:
        raise _owner._error(_owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, field,
                     "canonical repository-relative path without symlink or reparse point",
                     str(exc)[:200], cleaned) from exc
    return target, cleaned


def _is_reserved_producer_log_path(_owner, cleaned: str) -> bool:
    if cleaned in _owner.projection.PROTECTED_POINTERS:
        return True
    if any(cleaned == prefix or cleaned.startswith(prefix + "/") for prefix in _owner.RESERVED_PRODUCER_PREFIXES):
        return True
    parts = cleaned.split("/")
    if len(parts) >= 4 and parts[0] == "logs" and parts[1] == "ci" and _owner._DATE_DIR_RE.fullmatch(parts[2]):
        sub = parts[3]
        if sub in _owner._DATED_RESERVED_EXACT or any(sub.startswith(p) for p in _owner._DATED_RESERVED_PREFIXES):
            return True
    return False


def validate_reserved_log_write_path(
    _owner,
    root: Path | str,
    rel_path: Any,
    *,
    suffix: str,
    field: str,
) -> tuple[Path, str, Path]:
    """Validate a canonical non-reserved logs/**/*<suffix> write path with ancestor no_reparse BEFORE .resolve()."""
    root_path = _owner._validate_root(root)
    if type(rel_path) is not str or not rel_path.strip() or rel_path != rel_path.strip():
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.PATH, field,
                     f"nonempty unpadded repository-relative non-reserved logs/**/*{suffix} path",
                     rel_path if type(rel_path) is str else type(rel_path).__name__)
    cleaned = rel_path.removeprefix("./") if rel_path.startswith("./") else rel_path
    if not cleaned.startswith("logs/") or not cleaned.lower().endswith(suffix.lower()):
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.PATH, field,
                     f"repository-relative logs/**/*{suffix} path", rel_path)
    if _owner._is_reserved_producer_log_path(cleaned):
        raise _owner._error(_owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, field,
                     "path outside reserved operational and producer log directories", cleaned, cleaned)
    try:
        _owner.inventory.canonical_path(cleaned, allow_logs=True)
        target = _owner.inventory.safe_input(root_path, cleaned, allow_logs=True)
        _owner.inventory.no_reparse(target)
        _owner.inventory.no_reparse(target.with_name(target.name + ".tmp"))
        if suffix.lower() == ".jsonl":
            _owner.inventory.no_reparse(target.with_name(target.name + ".lock"))
        if _owner.os.path.lexists(target) and target.is_dir():
            raise ValueError(f"{field} cannot be a directory")
    except ValueError as exc:
        raise _owner._error(_owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, field,
                     f"canonical logs/**/*{suffix} without symlink or reparse point",
                     str(exc)[:200], cleaned) from exc
    return target, cleaned, root_path
