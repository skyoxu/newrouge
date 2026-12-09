"""Chapter6 recovery product fingerprint."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _product_tree_fingerprint(_owner, root_path: Path) -> dict[str, Any]:
    """Compute a deterministic fingerprint of product & test sources (excluding harness scripts, logs, knowledge, tasks)."""
    entries_by_rel: dict[str, str] = {}
    latest_mtime_ns = 0

    def _record_file(item: Path) -> None:
        nonlocal latest_mtime_ns
        rel = _owner._repo_rel(root_path, item)
        rel_lower = rel.lower()
        if any(rel_lower.startswith(p) for p in _owner._NON_PRODUCT_PREFIXES):
            return
        if any(part.lower() in _owner._EXCLUDED_DIR_PARTS for part in item.parts):
            return
        if item.suffix.lower() == ".pyc":
            return
        try:
            st = item.stat()
            if st.st_mtime_ns > latest_mtime_ns:
                latest_mtime_ns = st.st_mtime_ns
            raw = item.read_bytes()
            entries_by_rel[rel] = f"{rel}:{_owner.hashlib.sha256(raw).hexdigest()}"
        except OSError:
            return

    for dirname in _owner._PRODUCT_ROOT_DIRS:
        base = root_path / dirname
        if not base.is_dir():
            continue
        for item in sorted(base.rglob("*")):
            if not item.is_file():
                continue
            if item.suffix.lower() not in _owner._PRODUCT_FILE_EXTENSIONS:
                continue
            _record_file(item)

    try:
        for item in sorted(root_path.iterdir()):
            if not item.is_file():
                continue
            name_lower = item.name.lower()
            if name_lower == "project.godot" or item.suffix.lower() in {".csproj", ".sln"}:
                _record_file(item)
    except OSError:
        pass

    ordered = [entries_by_rel[k] for k in sorted(entries_by_rel)]
    digest = "sha256:" + _owner.hashlib.sha256("\n".join(ordered).encode("utf-8")).hexdigest()
    return {
        "digest": digest,
        "file_count": len(ordered),
        "latest_mtime_ns": latest_mtime_ns,
    }
