"""Evidence reuse transitive test sources."""

from __future__ import annotations

from pathlib import Path


def _collect_gd_transitive_files(_owner, execution_root: Path, start_rel: str) -> set[str]:
    """Collect a .gd test file and its transitive preload/load/ext_resource dependencies."""
    found: set[str] = set()
    queue: list[str] = [start_rel]
    while queue:
        rel = queue.pop(0)
        if not rel or rel in found:
            continue
        try:
            fp = _owner.safe_path(execution_root, rel)
        except ValueError:
            continue
        if not fp.is_file() or fp.is_symlink():
            continue
        _owner.inventory.no_reparse(fp)
        found.add(rel)
        low = rel.lower()
        if not (low.endswith(".gd") or low.endswith(".tscn") or low.endswith(".tres")):
            continue
        text = fp.read_text(encoding="utf-8", errors="replace")
        for pat in (_owner._RES_REF_RE, _owner._EXT_RES_RE, _owner._GD_EXTENDS_RE):
            for match in pat.finditer(text):
                dep = match.group(1)
                if dep.startswith("Tests.Godot/") or dep.startswith("Game."):
                    if dep not in found:
                        queue.append(dep)
                elif (execution_root / "Tests.Godot" / dep).is_file():
                    cand = "Tests.Godot/" + dep
                    if cand not in found:
                        queue.append(cand)
                elif (execution_root / dep).is_file():
                    if dep not in found:
                        queue.append(dep)
    return found
