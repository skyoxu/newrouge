"""Planning page observed page inputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _validate_root(_owner, root: Any) -> Path:
    if not isinstance(root, (str, Path)) or not str(root).strip():
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.PATH, None,
                     "repository root directory", type(root).__name__)
    raw = Path(root)
    try:
        for ancestor in reversed((raw.absolute(), *raw.absolute().parents)):
            _owner.inventory.no_reparse(ancestor)
    except ValueError as exc:
        raise _owner._error(_owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, None,
                     "repository root without reparse ancestors", str(exc)[:200]) from exc
    resolved = raw.resolve()
    if not resolved.is_dir():
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.PATH, None,
                     "existing repository root directory", str(resolved))
    return resolved


def _safe_path(_owner, root: Path, rel: str) -> Path | None:
    """Return a repository path only when every component is a non-reparse canonical path."""
    try:
        return _owner.inventory.safe_input(root, rel, allow_logs=True)
    except ValueError:
        return None


def _read_json(_owner, root: Path, rel: str) -> tuple[Any, dict[str, Any] | None]:
    """Strictly read one repository JSON file; return (value, diagnostic)."""
    path = _owner._safe_path(root, rel)
    if path is None:
        return None, _owner._diag(_owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, rel,
                           "canonical non-reparse repository path", rel, rel)
    if not path.is_file():
        return None, None
    try:
        return _owner.codec.strict_json_loads(path.read_bytes()), None
    except _owner.codec.CodecError as err:
        diag = err.diagnostic
        return None, _owner.codec.Diagnostic(diag.reason_code, diag.stage or _owner.codec.Stage.DECODE, rel, diag.expected,
                                      diag.actual, rel).to_dict()
    except OSError as exc:
        return None, _owner._diag(_owner.codec.ReasonCode.READ_ERROR, _owner.codec.Stage.CONTENT, rel, "readable JSON file",
                           str(exc)[:200], rel)


def _children(_owner, root: Path, rel: str, *, limit: int) -> tuple[list[str], list[str]]:
    base = _owner._safe_path(root, rel)
    files: list[str] = []
    dirs: list[str] = []
    if base is None or not base.is_dir():
        return files, dirs
    try:
        entries = sorted(_owner.os.scandir(base), key=lambda entry: entry.name)
    except OSError:
        return files, dirs
    for entry in entries[: limit * 4]:
        try:
            _owner.inventory.no_reparse(Path(entry.path))
        except ValueError:
            continue
        if entry.is_dir(follow_symlinks=False):
            dirs.append(entry.name)
        elif entry.is_file(follow_symlinks=False):
            files.append(entry.name)
    return files[:limit], dirs[:limit]


def _sha_file(_owner, path: Path) -> str | None:
    if not _owner.os.path.lexists(path):
        return None
    try:
        _owner.inventory.no_reparse(path)
        if not path.is_file():
            return "non_regular"
        return "sha256:" + _owner.hashlib.sha256(path.read_bytes()).hexdigest()
    except (OSError, ValueError):
        return "unreadable"


def _main_ref(_owner, root: Path) -> str | None:
    if not (root / ".git").exists():
        return None
    try:
        proc = _owner.subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "-q", "refs/heads/main"],
                              capture_output=True, text=True, encoding="utf-8", timeout=20)
    except (OSError, _owner.subprocess.SubprocessError):
        return None
    return proc.stdout.strip() if proc.returncode == 0 else None


def snapshot_pointers(_owner, root: Path) -> dict[str, str | None]:
    snap = {rel: _owner._sha_file(root.joinpath(*rel.split("/"))) for rel in _owner.POINTER_PATHS}
    snap["refs/heads/main"] = _owner._main_ref(root)
    return snap
