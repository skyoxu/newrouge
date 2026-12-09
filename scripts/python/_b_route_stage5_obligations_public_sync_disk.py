"""Stage5 obligations public sync disk."""

from __future__ import annotations

from pathlib import Path


def _atomic_write_raw(_owner, root: Path, relative: str, raw: bytes, *, recheck) -> None:
    with _owner.op_scope.writer_boundary(root, recheck=recheck):
        _owner.commit._replace(root, relative, raw)
