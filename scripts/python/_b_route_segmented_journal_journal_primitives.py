"""Segmented journal journal primitives."""

from __future__ import annotations

from pathlib import Path


def require(_owner, value, reason):
    if not value:
        raise _owner.JournalBlocked("segmented_journal_blocked:" + reason)


def _core(_owner):
    import _b_route_segmented_workflow as core
    return core


def _same(_owner, left, right):
    return _owner.codec.canonical_digest(left) == _owner.codec.canonical_digest(right)


def _integer(_owner, value):
    return type(value) is int and value >= 0


def _number(_owner, value):
    return type(value) in (int, float) and _owner.math.isfinite(value) and value >= 0


def _now(_owner):
    return _owner.datetime.now(_owner.timezone.utc).isoformat()


def _json_bytes(_owner, value):
    return (_owner.json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _safe(_owner, root, path):
    path = Path(path)
    _owner.require(path.is_absolute() and path.resolve().is_relative_to(root), "path_outside_original_project")
    relative = path.relative_to(root).as_posix()
    _owner.require(not any(p.casefold() in {".codex", ".aws", ".ssh", "sessions", "credentials", "archived_sessions"}
                    or p.casefold().startswith(".env") for p in Path(relative).parts), "sensitive_path_role")
    checked = _owner.sources.checked_path(root, relative)
    if checked.exists():
        info = checked.lstat()
        _owner.require(not _owner.stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 0x400,
                "reparse_topology")
        _owner.require(_owner.stat.S_ISDIR(info.st_mode) or _owner.stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "special_or_hardlinked_file")
    return checked


def _read(_owner, root, path):
    path = _owner._safe(root, path)
    _owner.require(path.is_file(), "missing_regular_file:" + str(path.relative_to(root)))
    return _owner.codec.strict_json_loads(path.read_bytes())


def _relative(_owner, root, path):
    return _owner._safe(root, path).relative_to(root).as_posix()


def _original_writer(_owner, root, target, payload):
    target = _owner._safe(root, target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.name in {"claim.json", "complete-claim.json", "birth-claim.json", "completion.json"}:
        with target.open("xb") as stream:
            stream.write(_owner._json_bytes(payload))
            stream.flush()
            _owner.os.fsync(stream.fileno())
    else:
        _owner.atomic_json(target, payload)
