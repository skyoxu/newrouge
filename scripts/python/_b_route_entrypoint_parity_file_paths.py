"""Entrypoint parity file paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _norm_rel(_owner, raw: str) -> str:
    s = str(raw or "").strip().replace("\\", "/")
    while s.startswith("./"):
        s = s.removeprefix("./")
    while "//" in s:
        s = s.replace("//", "/")
    return s


def _normalize_prefixed_digest(_owner, raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    s = raw.strip().lower()
    if s.startswith("sha256:"):
        s = s[7:]
    if len(s) == 64 and all(c in "0123456789abcdef" for c in s):
        return f"sha256:{s}"
    return None


def _safe_read_json(_owner, path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        loaded = _owner.codec.strict_json_loads(path.read_bytes())
        return loaded if isinstance(loaded, dict) else None
    except (OSError, ValueError, _owner.codec.CodecError):
        return None


def _file_sha256_or_none(_owner, path: Path) -> str | None:
    if not path.exists():
        return None
    try:
        _owner.inventory.no_reparse(path)
        if not path.is_file():
            return None
        return "sha256:" + _owner.hashlib.sha256(path.read_bytes()).hexdigest()
    except (OSError, _owner.codec.CodecError):
        return "unreadable"


def _git_main_ref_or_none(_owner, root_path: Path) -> str | None:
    if not (root_path / ".git").exists():
        return None
    try:
        proc = _owner.subprocess.run(
            ["git", "-C", str(root_path), "rev-parse", "--verify", "refs/heads/main"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=10,
        )
        return proc.stdout.strip() if proc.returncode == 0 else None
    except (OSError, _owner.subprocess.SubprocessError):
        return None


def _snapshot_publication_pointers(_owner, root_path: Path) -> dict[str, str | None]:
    snap: dict[str, str | None] = {}
    for rel in _owner.PUBLICATION_POINTER_PATHS:
        snap[rel] = _owner._file_sha256_or_none(root_path / rel)
    snap["refs/heads/main"] = _owner._git_main_ref_or_none(root_path)
    return snap


def _diff_publication_pointers(
    _owner,
    root_path: Path,
    before: dict[str, str | None],
) -> tuple[bool, list[str], dict[str, str | None]]:
    after = _owner._snapshot_publication_pointers(root_path)
    mutated = [key for key in sorted(before) if before.get(key) != after.get(key)]
    return len(mutated) == 0, mutated, after
