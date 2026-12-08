"""Knowledge projection git authority."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _git_identity(_owner, root: Path) -> dict[str, Any]:
    has_git = (root / ".git").exists()
    if not has_git:
        return {"has_git": False, "head_commit": None, "current_branch": None, "main_commit": None,
                "status_readable": True, "changed_paths": [], "head_matches_main": False}
    head = (_owner._git(root, "rev-parse", "--verify", "HEAD") or "").strip() or None
    branch = (_owner._git(root, "rev-parse", "--abbrev-ref", "HEAD") or "").strip() or None
    main = (_owner._git(root, "rev-parse", "--verify", "--quiet", "refs/heads/main") or "").strip() or None
    status = _owner._git(root, "status", "--porcelain=v1", "-z", "-uall")
    changed: list[str] = []
    if status is not None:
        parts = status.split("\0")
        index = 0
        while index < len(parts):
            entry = parts[index]
            index += 1
            if len(entry) < 4:
                continue
            code, path = entry[:2], entry[3:]
            changed.append(path)
            if "R" in code or "C" in code:
                index += 1
    return {
        "has_git": True,
        "head_commit": head,
        "current_branch": branch,
        "main_commit": main,
        "status_readable": status is not None,
        "changed_paths": sorted(set(changed)),
        "head_matches_main": bool(head and main and head == main),
    }


def _exclusion_rules(_owner, raw: bytes | None) -> list[dict[str, Any]]:
    if raw is None:
        return []
    try:
        doc = _owner.codec.strict_json_loads(raw)
    except _owner.codec.CodecError:
        return []
    rules = doc.get("rules") if isinstance(doc, dict) else None
    return [rule for rule in _owner._as_list(rules) if isinstance(rule, dict) and rule.get("disposition") == "excluded"]


def _excluded(_owner, path: str, rules: list[dict[str, Any]]) -> bool:
    for rule in rules:
        prefix = rule.get("path_prefix")
        pattern = rule.get("path_pattern")
        if type(prefix) is str and prefix and (path == prefix or path.startswith(prefix.rstrip("/") + "/")):
            return True
        if type(pattern) is str and pattern and _owner.fnmatch.fnmatchcase(path, pattern):
            return True
    return False
