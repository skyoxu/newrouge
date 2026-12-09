"""Segmented requests workspace inputs."""

from __future__ import annotations

from pathlib import Path


def _location(_owner, root, workspace):
    root, workspace = Path(root), Path(workspace)
    # Role checks happen before lstat, resolve, mkdir or content access.
    for path in (root, workspace):
        if not path.is_absolute() or ".." in path.parts or path.anchor.startswith("\\\\"):
            _owner._fail("path_role")
        for part in path.parts[1:]:
            if (part.casefold() in _owner._SENSITIVE or part.casefold().startswith(".env")
                    or any(ord(char) < 32 or char in '<>:"|?*' for char in part)):
                _owner._fail("sensitive_or_invalid_path_role")
    try:
        relative = workspace.relative_to(root / "logs" / "ci")
    except ValueError:
        _owner._fail("workspace_not_project_local")
    if not relative.parts:
        _owner._fail("workspace_not_dedicated")
    if not root.is_dir():
        _owner._fail("root_missing")
    for path in reversed((workspace, *workspace.parents)):
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if (_owner.stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400
                or not _owner.stat.S_ISDIR(info.st_mode)):
            _owner._fail("unsafe_directory")
    return root, workspace


def _read_plain(_owner, path):
    before = path.lstat()
    if (not _owner.stat.S_ISREG(before.st_mode) or _owner.stat.S_ISLNK(before.st_mode)
            or getattr(before, "st_file_attributes", 0) & 0x400 or before.st_nlink != 1):
        _owner._fail("unsafe_file")
    raw = path.read_bytes()
    after = path.lstat()
    identity = lambda info: (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
    if identity(before) != identity(after):
        _owner._fail("file_changed_during_read")
    return raw, identity(after)
