"""Scope runner authenticity inputs."""

from __future__ import annotations


def _read_transitive_gdunit_sources(_owner, test_path, snapshot_root):
    texts: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    queue = [test_path]
    while queue:
        rel = queue.pop(0)
        if rel in seen:
            continue
        seen.add(rel)
        try:
            fp = _owner.safe_path(snapshot_root, rel)
        except ValueError:
            continue
        if not fp.is_file():
            continue
        raw = fp.read_text(encoding="utf-8", errors="replace")
        no_comments = _owner._strip_comments(raw, is_cs=False, mask_strings=False)
        masked = _owner._strip_comments(raw, is_cs=False, mask_strings=True)
        texts.append((rel, no_comments, masked))
        for helper_pat in (_owner._GD_PRELOAD_RE, _owner._GD_EXTENDS_RE):
            for m in helper_pat.finditer(no_comments):
                helper_rel = m.group(1)
                if helper_rel.startswith("addons/") or helper_rel.startswith("Tests.Godot/addons/"):
                    continue
                if helper_rel.startswith("Tests.Godot/") and helper_rel not in seen:
                    queue.append(helper_rel)
                elif not helper_rel.startswith("Game.") and (snapshot_root / "Tests.Godot" / helper_rel).is_file():
                    cand = "Tests.Godot/" + helper_rel
                    if cand not in seen:
                        queue.append(cand)
    return texts
