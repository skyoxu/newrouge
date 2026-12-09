"""Governed impact closure catalog ingestion."""

from __future__ import annotations

from pathlib import Path
import _b_route_impact_closure_catalog_impact_records as _catalog_impact_records


def _pending_journals(_owner, root: Path) -> list[str]:
    """Top-level pending B-route/legacy planning journals and markers (never a recursive rglob)."""
    found: list[str] = []

    def check(rel: str, *, require_status: bool) -> None:
        try:
            loaded = _owner._read_json(root, rel, allow_logs=True)
        except _owner.codec.CodecError:
            found.append(rel)
            return
        if loaded is None:
            return
        doc = loaded[0]
        if type(doc) is not dict:
            found.append(rel)
            return
        state = doc.get("status", doc.get("state", doc.get("phase")))
        if state is None:
            if require_status:
                found.append(rel)
            return
        if str(state).strip().lower() not in _owner.TERMINAL_JOURNAL_STATES:
            found.append(rel)

    def _is_terminal_json(rel: str) -> bool:
        try:
            loaded = _owner._read_json(root, rel, allow_logs=True)
        except _owner.codec.CodecError:
            return False
        if loaded is None or type(loaded[0]) is not dict:
            return False
        doc = loaded[0]
        st = doc.get("phase", doc.get("status", doc.get("state")))
        return st is not None and str(st).strip().lower() in _owner.TERMINAL_JOURNAL_STATES

    def listing(rel: str) -> tuple[list[str], list[str]]:
        files, dirs, safe = _owner._safe_listdir(root, rel, allow_logs=True)
        if not safe:
            found.append(rel)
        return files, dirs

    files, _dirs = listing(_owner.OPERATIONS_STORE)
    for name in files:
        if name.endswith(".json"):
            check(f"{_owner.OPERATIONS_STORE}/{name}", require_status=False)
    _files, op_dirs = listing(f"{_owner.OPERATIONS_STORE}/operations")
    for directory in op_dirs:
        base_op = f"{_owner.OPERATIONS_STORE}/operations/{directory}"
        files, _sub = listing(base_op)
        has_pending_marker = any(name.endswith(".pending.json") for name in files)
        if has_pending_marker:
            for name in files:
                if name.endswith(".pending.json"):
                    found.append(f"{base_op}/{name}")
        settled_by_commit = (
            not has_pending_marker
            and "commit.json" in files
            and _is_terminal_json(f"{base_op}/commit.json")
            and ("public-sync-journal.json" not in files or _is_terminal_json(f"{base_op}/public-sync-journal.json"))
        )
        for name in files:
            if name == "operation.json" and settled_by_commit:
                continue
            if name.endswith(".json") and not name.endswith(".pending.json"):
                check(f"{base_op}/{name}", require_status=False)
    for marker in _owner.PENDING_MARKERS:
        if _owner._file_exists(root, marker) or _owner.os.path.lexists(root.joinpath(*marker.split("/"))):
            found.append(marker)
    for base in _owner.LEGACY_PLANNING_DIRS:
        _files, dirs = listing(base)
        for directory in dirs:
            check(f"{base}/{directory}/apply-journal.json", require_status=True)
    return sorted(set(found))


def _ref_sort_key(_owner, ref: dict) -> tuple:
    revision = ref.get("revision") if type(ref.get("revision")) is int else 0
    return (revision, str(ref.get("path")))


def _load_catalog(_owner, graph: _Graph, root: Path) -> dict | None:
    try:
        loaded = _owner._read_json(root, _owner.CATALOG_PATH)
    except _owner.codec.CodecError:
        graph.gap(f"catalog:{_owner.CATALOG_PATH}", "catalog_unreadable", "3B", _owner.CATALOG_PATH, "governance", trigger="always")
        return None
    if loaded is None:
        graph.gap(f"catalog:{_owner.CATALOG_PATH}", "catalog_missing", "3B", _owner.CATALOG_PATH, "governance", trigger="always")
        return None
    catalog = loaded[0]
    if type(catalog) is not dict or catalog.get("schema_version") != _owner.CATALOG_SCHEMA:
        graph.gap(f"catalog:{_owner.CATALOG_PATH}", "catalog_unreadable", "3B", _owner.CATALOG_PATH, "governance", trigger="always")
        return None
    return catalog


def _build(_owner, root: Path, manifest_paths: list[str], plan_ids: list[str] | None) -> _Graph:
    graph = _owner._Graph()
    catalog_plans = _catalog_impact_records._index_impact_catalog(_owner, graph, root)

    selected = sorted(catalog_plans)
    if plan_ids:
        for pid in plan_ids:
            if pid not in catalog_plans:
                graph.gap(f"plan:{pid}", "unknown_plan_filter", "3B", _owner.CATALOG_PATH, "governance", trigger="always")
        selected = [pid for pid in selected if pid in set(plan_ids)]

    manifest_set: set[str] = set(manifest_paths)
    _catalog_impact_records._load_impact_catalog_records(_owner, graph, root, catalog_plans, selected, manifest_set)
    _catalog_impact_records._load_impact_manifests(_owner, graph, root, manifest_set)

    for rel in _owner._pending_journals(root):
        graph.gap(f"journal:{rel}", "pending_journal", "3B", rel, "governance", trigger="always")
    _owner._process_triplet(graph, root)
    _owner._process_origins(graph, root)
    _owner._finalize(graph)
    return graph
