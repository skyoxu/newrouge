"""Knowledge projection workspace file reads."""

from __future__ import annotations

from pathlib import Path


def _workspace_resolve_path(_owner, self, rel) -> Path | None:
    rel = _owner._clean_rel(rel)
    if rel is None:
        return None
    allow_logs = rel.split("/", 1)[0] == "logs"
    try:
        _owner.inventory.canonical_path(rel, allow_logs=allow_logs)
    except ValueError:
        return None
    try:
        return _owner.inventory.safe_input(self.root, rel, allow_logs=allow_logs)
    except (ValueError, OSError) as exc:
        self.unsafe.setdefault(rel, str(exc)[:200])
        return None


def _workspace_read_bytes(_owner, self, rel) -> bytes | None:
    path = self._path(rel)
    if path is None or not path.is_file():
        return None
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if self.record:
        self.digests[_owner._clean_rel(rel)] = _owner._sha256(data)
    return data


def _workspace_list_children(_owner, self, directory, limit) -> tuple[list[str], list[str]]:
    base = self._path(directory)
    if base is None or not base.is_dir():
        return [], []
    files: list[str] = []
    dirs: list[str] = []
    try:
        entries = sorted(base.iterdir(), key=lambda p: p.name)
    except OSError:
        return [], []
    for path in entries:
        rel = directory.rstrip("/") + "/" + path.name
        if not self._entry_safe(rel, path):
            continue
        if path.is_dir():
            dirs.append(path.name)
        elif path.is_file():
            files.append(path.name)
        if len(files) + len(dirs) >= limit:
            break
    return files, dirs


def _workspace_match_files(_owner, self, directory, pattern, limit, newest_first) -> list[str]:
    base = self._path(directory)
    if base is None or not base.is_dir():
        return []
    if "**" in pattern:
        raise ValueError("recursive glob patterns are not allowed")
    candidates = sorted(base.glob(pattern), key=lambda p: p.relative_to(base).as_posix(),
                        reverse=newest_first)
    result = []
    for path in candidates:
        rel = directory.rstrip("/") + "/" + path.relative_to(base).as_posix()
        current = path
        safe = True
        while current != base:
            if not self._entry_safe(rel, current):
                safe = False
                break
            current = current.parent
        if safe and path.is_file():
            result.append(rel)
        if len(result) >= limit:
            break
    return result
