"""Completion verdict revision."""

from __future__ import annotations

from pathlib import Path


def _git_head_and_dirty(_owner, root: Path) -> tuple[str, bool]:
    try:
        head = _owner.subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True, text=True, check=True, timeout=15,
        ).stdout.strip()
        dirty_out = _owner.subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=normal"],
            capture_output=True, text=True, check=True, timeout=15,
        ).stdout.strip()
    except (OSError, _owner.subprocess.SubprocessError) as exc:
        raise _owner._err(
            _owner.codec.ReasonCode.READ_ERROR,
            _owner.codec.Stage.CONTENT,
            ".git",
            "readable git HEAD commit and workspace status",
            str(exc),
            None,
        ) from exc
    if not head:
        raise _owner._err(
            _owner.codec.ReasonCode.READ_ERROR,
            _owner.codec.Stage.CONTENT,
            ".git",
            "nonempty git HEAD commit hash",
            head,
            None,
        )
    return head, bool(dirty_out)
