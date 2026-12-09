"""Scope runner runner git."""

from __future__ import annotations

from pathlib import Path


def _git_output(_owner, root: Path, *args: str) -> str:
    return _owner.subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        timeout=30,
    ).stdout.decode("utf-8").strip()


def _changed_paths_for_recommendation(_owner, root: Path, base: str, revision: str, *, workspace: bool) -> tuple[list[str], str]:
    try:
        paths: set[str] = set()
        if base:
            resolved = _owner._git_output(root, "rev-parse", "--verify", base + "^{commit}")
            paths.update(_owner._git_output(root, "diff", "--name-only", "--no-renames", "-z", resolved, revision).split("\0"))
        if workspace:
            paths.update(_owner._git_output(root, "diff", "--name-only", "--no-renames", "-z", revision).split("\0"))
            paths.update(_owner._git_output(root, "ls-files", "--others", "--exclude-standard", "-z").split("\0"))
        clean = sorted(paths - {""})
        return clean, "" if clean else "No changed paths; absence is not proof of no impact"
    except (_owner.subprocess.SubprocessError, OSError) as exc:
        return [], "Git change range unavailable: " + str(exc)
