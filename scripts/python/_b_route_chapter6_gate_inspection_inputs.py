"""Chapter6 gate inspection inputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _preview_json(_owner, path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        loaded = _owner.codec.strict_json_loads(path.read_bytes())
        return loaded if type(loaded) is dict else None
    except (_owner.codec.CodecError, OSError):
        return None


def _detect_task_na_labels(_owner, root: Path, tid: int | None) -> list[str]:
    triplet_docs: dict[str, Any] = {}
    for name, rel in _owner.task_resolver.TRIPLET.items():
        p = root / rel
        if not p.is_file():
            return []
        try:
            triplet_docs[name] = _owner.codec.strict_json_loads(p.read_text(encoding="utf-8"))
        except Exception:
            return []
    try:
        _global_b, per_task = _owner.task_resolver._scan_triplet_traces(triplet_docs)
    except Exception:
        return []
    if tid is not None:
        return list(per_task.get(tid, ([], []))[1])
    found: list[str] = []
    for _t, (_b, na) in sorted(per_task.items(), key=lambda kv: str(kv[0])):
        found.extend(na)
    return sorted(set(found))


def _has_legacy_pending_journals(_owner, root: Path) -> bool:
    try:
        routes = _owner.op_scope.legacy_recovery_routes(root)
        return bool(routes)
    except (_owner.codec.CodecError, OSError, ValueError):
        return True
