"""Evidence reuse artifact inventory."""

from __future__ import annotations

from pathlib import Path


def _walk_safe_files(_owner, root: Path, *, ignore_workspace_dirs: bool) -> list[tuple[str, Path]]:
    """Walk files under root without crossing reparse points; returns sorted (posix_rel, Path)."""
    root_res = root.resolve()
    _owner.inventory.no_reparse(root_res)
    results: list[tuple[str, Path]] = []
    if not root_res.is_dir():
        return results
    for dirpath, dirnames, filenames in _owner.os.walk(root_res, followlinks=False):
        cur_dir = Path(dirpath)
        _owner.inventory.no_reparse(cur_dir)
        rel_dir = cur_dir.relative_to(root_res).as_posix()
        if rel_dir == ".":
            rel_dir = ""
        kept_dirs: list[str] = []
        for dname in sorted(dirnames):
            child_rel = f"{rel_dir}/{dname}" if rel_dir else dname
            child_path = cur_dir / dname
            if _owner._is_allowed_tests_godot_junction(root_res, child_rel, child_path):
                # Allowed internal junction Tests.Godot/Game.Godot -> <execution_root>/Game.Godot.
                # Skip recursing here because Game.Godot/ is already walked directly.
                continue
            if child_path.is_symlink():
                raise ValueError(f"Symlink/reparse directory not allowed in snapshot: {child_rel}")
            _owner.inventory.no_reparse(child_path)
            if ignore_workspace_dirs and _owner._is_workspace_ignored(child_rel + "/placeholder"):
                continue
            kept_dirs.append(dname)
        dirnames[:] = kept_dirs
        for fname in sorted(filenames):
            child_rel = f"{rel_dir}/{fname}" if rel_dir else fname
            child_path = cur_dir / fname
            if child_path.is_symlink():
                raise ValueError(f"Symlink/reparse file not allowed in snapshot: {child_rel}")
            _owner.inventory.no_reparse(child_path)
            if ignore_workspace_dirs and _owner._is_workspace_ignored(child_rel):
                continue
            if _owner._is_benign_engine_metadata(child_rel):
                continue
            results.append((child_rel, child_path))
    results.sort(key=lambda item: item[0])
    return results


def _collect_artifact_files(
    _owner, base_dir: Path, root: Path, *, extensions: frozenset[str] | None,
    marker_names: frozenset[str] | None,
) -> dict[str, str]:
    """Hash verified build/prewarm artifact files under base_dir."""
    out: dict[str, str] = {}
    if not base_dir.is_dir():
        return out
    root_res = root.resolve()
    _owner._check_ancestors_no_reparse(base_dir, stop_at=root_res)
    for dirpath, dirnames, filenames in _owner.os.walk(base_dir, followlinks=False):
        cur = Path(dirpath)
        _owner.inventory.no_reparse(cur)
        dirnames[:] = sorted(d for d in dirnames if not (cur / d).is_symlink())
        for fname in sorted(filenames):
            fp = cur / fname
            if fp.is_symlink():
                continue
            _owner.inventory.no_reparse(fp)
            if not fp.is_file():
                continue
            low_name = fname.lower()
            suffix = fp.suffix.lower()
            if extensions is not None:
                if suffix not in extensions and (marker_names is None or low_name not in marker_names):
                    continue
            rel = fp.resolve().relative_to(root_res).as_posix()
            out[rel] = _owner._sha256_file(fp)
    return dict(sorted(out.items()))
