"""Chapter6 gate pending operations."""

from __future__ import annotations

from pathlib import Path


def _has_pending_b_route_operations(_owner, root: Path) -> bool:
    ops_dir = root / _owner.op_scope.STORE / "operations"
    if ops_dir.is_dir():
        try:
            graph = _owner.journal.operation_state_graph(root)
        except (_owner.codec.CodecError, OSError, ValueError):
            return True
        terminals = graph.get("terminals") or {}
        resolved_by = graph.get("resolved_by") or {}
        for op in graph.get("operations") or []:
            op_id = op.get("operation_id")
            if op_id not in terminals and op_id not in resolved_by:
                return True
    for rel_dir in (
        "logs/ci/b-route-operations",
        "logs/ci/b-route-chapter4-binding",
        "logs/ci/b-route-stage5-obligations",
    ):
        base = root / rel_dir
        if not _owner.os.path.lexists(base):
            continue
        try:
            _owner.inventory.no_reparse(base)
            if not base.is_dir():
                continue
            for sub in base.iterdir():
                if sub.name in {"operations", "locks"}:
                    continue
                _owner.inventory.no_reparse(sub)
                if not sub.is_dir():
                    continue
                for fname in ("apply-journal.json", "public-sync-journal.json", "operation.json"):
                    jfile = sub / fname
                    if not _owner.os.path.lexists(jfile):
                        continue
                    _owner.inventory.no_reparse(jfile)
                    if not jfile.is_file():
                        return True
                    doc = _owner.codec.strict_json_loads(jfile.read_bytes())
                    if not isinstance(doc, dict):
                        return True
                    st = str(doc.get("state") or doc.get("status") or "").strip().lower()
                    if st in {
                        "pending",
                        "in_progress",
                        "in-progress",
                        "prepared",
                        "reserved",
                        "applying",
                        "applied",
                        "verifying",
                        "verified",
                        "publishing",
                        "interrupted",
                        "partial",
                    }:
                        return True
        except (_owner.codec.CodecError, OSError, ValueError):
            return True
    return False
