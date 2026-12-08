"""Knowledge projection reader primitives."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _as_list(_owner, value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _ids(_owner, value: Any) -> list[str]:
    return [item for item in (_owner._id(v) for v in _owner._as_list(value)) if item is not None]


def _git(_owner, root: Path, *args: str) -> str | None:
    try:
        proc = _owner.subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=60)
    except (OSError, _owner.subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout


def _clean_rel(_owner, value: Any) -> str | None:
    if type(value) is not str or not value:
        return None
    return value.removeprefix("./") if value.startswith("./") else value
