"""Knowledge projection projection report."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def identity_summary(_owner, root: Path, task_id: str | None) -> dict[str, Any]:
    """Cheap additive Knowledge identity; full projection only when B-route records exist."""
    root = Path(root).resolve()
    catalog = (root / _owner.CATALOG_PATH).is_file()
    summary: dict[str, Any] = {
        "b_route_projection_available": catalog,
        "catalog_present": catalog,
        "endpoint": "/api/knowledge/b-route-projection",
        "cli": "py -3 scripts/python/dev_cli.py b-route-knowledge-projection",
        "read_only": True,
        "implicit_global_refresh_performed": False,
    }
    if not catalog:
        summary["status"] = "legacy_unmapped"
        return summary
    projection = _owner.build_b_route_knowledge_projection(
        root, mode="workspace_preview", task_id=task_id if task_id and _owner._FILTER_RE.fullmatch(str(task_id)) else None,
        compute_impact=False)
    summary.update(status=projection["status"], ok=projection["ok"],
                   provenance={key: projection["provenance"].get(key) for key in (
                       "mode", "authority_ref", "branch", "head_commit", "is_main_fact",
                       "trusted_ref_eligible", "snapshot_digest")},
                   planning_completeness=projection["planning_completeness"],
                   diagnostics=len(projection["diagnostics"]), summary=projection["summary"])
    if task_id is not None:
        node = next((n for n in projection["layers"]["tasks"] if n["id"] == str(task_id)), None)
        summary["task"] = node
    return summary


def _unsafe_report(_owner, expected: Any, actual: Any) -> codec.CodecError:
    return _owner._invalid_argument(expected, actual, _owner.codec.Stage.PATH, _owner.codec.ReasonCode.UNSAFE_PATH)


def write_projection_report(_owner, root: Path, report_rel: str, payload: dict[str, Any]) -> Path:
    """Write an optional report strictly under logs/** without touching publication pointers or live state."""
    root = Path(root).resolve()
    if type(report_rel) is not str or not report_rel.startswith("logs/") or not report_rel.endswith(".json"):
        raise _owner._invalid_argument("repository-relative logs/**/*.json report path", report_rel)
    if report_rel in _owner.PROTECTED_POINTERS:
        raise _owner._invalid_argument("report path distinct from Knowledge publication pointers", report_rel)
    if any(report_rel == prefix or report_rel.startswith(prefix + "/") for prefix in _owner.RESERVED_REPORT_PREFIXES):
        raise _owner._invalid_argument("report path outside operational state directories", report_rel)
    try:
        _owner.inventory.canonical_path(report_rel, allow_logs=True)
    except ValueError as exc:
        raise _owner._invalid_argument("canonical logs/** report path", str(exc)[:200]) from exc
    try:
        path = _owner.inventory.safe_input(root, report_rel, allow_logs=True)
        tmp = path.with_name(path.name + ".tmp")
        _owner.inventory.no_reparse(tmp)
    except ValueError as exc:
        raise _owner._unsafe_report("report path and .tmp sibling without symlink or reparse point", str(exc)[:200]) from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        current = path.parent
        while current != root and root in current.parents:
            _owner.inventory.no_reparse(current)
            current = current.parent
    except ValueError as exc:
        raise _owner._unsafe_report("report parent without symlink or reparse point", str(exc)[:200]) from exc
    data = _owner.json.dumps(payload, ensure_ascii=True, allow_nan=False, indent=2, sort_keys=False) + "\n"
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(data)
    _owner.os.replace(tmp, path)
    return path
