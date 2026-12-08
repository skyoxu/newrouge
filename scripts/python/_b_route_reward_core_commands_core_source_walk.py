"""Core source walk."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _strip_cs_comments(_owner, text: str) -> str:
    no_block = _owner._BLOCK_COMMENT_RE.sub("", text)
    return "\n".join(line.split("//", 1)[0] for line in no_block.splitlines())


def _walk_cs_files_no_reparse(_owner, root: Path, rel_dir: str, diagnostics: list[dict[str, Any]]) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []
    try:
        base_dir = _owner._safe_path(root, rel_dir, allow_logs=False)
    except (OSError, ValueError) as exc:
        diagnostics.append(_owner._diag(
            _owner._classify_read_exc(exc),
            _owner.codec.Stage.PATH,
            rel_dir,
            "safe non-reparse directory",
            str(exc)[:200],
            rel_dir,
        ))
        return results
    if not base_dir.is_dir():
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            _owner.codec.Stage.PATH,
            rel_dir,
            "existing directory",
            "missing",
            rel_dir,
        ))
        return results

    for dirpath, dirnames, filenames in _owner.os.walk(base_dir, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in {"bin", "obj", ".git"})
        current_dir = _owner.Path(dirpath)
        try:
            _owner.inventory.no_reparse(current_dir)
        except ValueError as exc:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.UNSAFE_PATH,
                _owner.codec.Stage.PATH,
                current_dir.relative_to(root).as_posix(),
                "directory without reparse point",
                str(exc)[:200],
                rel_dir,
            ))
            dirnames[:] = []
            continue
        for fname in sorted(filenames):
            if not fname.endswith(".cs"):
                continue
            fpath = current_dir / fname
            rel_posix = fpath.relative_to(root).as_posix()
            text = _owner._safe_read_text(root, rel_posix, diagnostics, allow_logs=False)
            if text is not None:
                results.append((rel_posix, text))
    return results


def _snapshot_knowledge_pointers(_owner, root: Path) -> dict[str, str | None]:
    snap: dict[str, str | None] = {}
    for rel in _owner.KNOWLEDGE_POINTER_CANDIDATES:
        try:
            raw = _owner._safe_read_bytes(root, rel, allow_logs=False)
            snap[rel] = _owner.codec.raw_digest(raw)
        except (OSError, ValueError):
            snap[rel] = None
    return snap
