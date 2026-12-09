"""Entrypoint parity pending artifacts."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _scan_legacy_pending_markers(_owner, root_path, unresolved, scope_set, plan_set, task_id):
    for rel_dir in (
        "logs/ci/b-route-operations",
        "logs/ci/b-route-chapter4-binding",
        "logs/ci/b-route-stage5-obligations",
    ):
        base = root_path / rel_dir
        if not base.is_dir():
            continue
        for sub in sorted(base.iterdir()):
            if not sub.is_dir() or sub.name in {"operations", "locks"}:
                continue
            for fname in ("apply-journal.json", "public-sync-journal.json", "operation.json"):
                jfile = sub / fname
                if not jfile.exists():
                    continue
                jdoc = _owner._safe_read_json(jfile)
                rel = jfile.relative_to(root_path).as_posix()
                if jdoc is None:
                    unresolved.append({"kind": "corrupt_journal", "path": rel, "state": "corrupt"})
                    continue
                state = str(jdoc.get("state") or jdoc.get("status") or "").strip().lower()
                if state in _owner._INCOMPLETE_JOURNAL_STATES:
                    if _owner._artifact_matches_task_or_scopes(jdoc, scope_set=scope_set, plan_set=plan_set, task_id=task_id):
                        unresolved.append({"kind": "incomplete_journal", "path": rel, "state": state})


def _artifact_matches_task_or_scopes(
    _owner,
    doc: dict[str, Any],
    *,
    scope_set: set[str],
    plan_set: set[str],
    task_id: int,
) -> bool:
    """Structured scope_ids / plan_id / task_id matching (never substring str(task_id) in JSON blob)."""
    doc_tids = _owner.ch6_recovery._extract_doc_task_ids(doc)
    doc_scopes: set[str] = set()
    doc_plans: set[str] = set()
    for src in (doc, doc.get("frozen") if isinstance(doc.get("frozen"), dict) else None):
        if not isinstance(src, dict):
            continue
        for k in ("scope_ids", "scopes"):
            vals = src.get(k)
            if isinstance(vals, list):
                doc_scopes.update(str(v).strip() for v in vals if isinstance(v, str) and str(v).strip())
        pid = src.get("plan_id")
        if isinstance(pid, str) and pid.strip():
            doc_plans.add(pid.strip())
            doc_scopes.update(_owner.op_scope.resource_scopes(plan_ids=[pid.strip()]))
        pids = src.get("plan_ids")
        if isinstance(pids, list):
            for p in pids:
                if isinstance(p, str) and p.strip():
                    doc_plans.add(p.strip())
                    doc_scopes.update(_owner.op_scope.resource_scopes(plan_ids=[p.strip()]))
        prefs = src.get("plan_refs")
        if isinstance(prefs, list):
            for pref in prefs:
                if isinstance(pref, dict) and isinstance(pref.get("entity_id"), str) and pref["entity_id"].strip():
                    ep = pref["entity_id"].strip()
                    doc_plans.add(ep)
                    doc_scopes.update(_owner.op_scope.resource_scopes(plan_ids=[ep]))
    for dtid in doc_tids:
        doc_scopes.update(_owner.op_scope.resource_scopes(task_ids=[dtid]))

    if task_id in doc_tids:
        return True
    if doc_plans and (doc_plans & plan_set):
        return True
    if doc_scopes and (doc_scopes & scope_set):
        return True
    # Conservative only when the artifact declares zero structured task/plan/scope metadata at all.
    if not doc_tids and not doc_plans and not doc_scopes:
        return True
    return False


def _scan_unresolved_relevant_pending_artifacts(
    _owner,
    root_path: Path,
    *,
    scope_ids: list[str],
    plan_ids: list[str],
    task_id: int,
) -> list[dict[str, Any]]:
    """Detect unresolved pending/in_progress journals or candidates even if ephemeral marker files are deleted."""
    unresolved: list[dict[str, Any]] = []
    scope_set = {str(s).strip() for s in scope_ids if str(s).strip()} | set(_owner.op_scope.resource_scopes(task_ids=[task_id]))
    plan_set = {str(p).strip() for p in plan_ids if str(p).strip()}

    # 1. CAP_PENDING & top-level legacy apply-journal.json routes (NEVER recursive rglob on planning dirs!).
    try:
        for lroute in _owner.op_scope.legacy_recovery_routes(root_path):
            jrel = str(lroute.get("journal_path") or lroute.get("resume_ref") or _owner.op_scope.CAP_PENDING)
            unresolved.append({"kind": "legacy_pending_journal", "path": jrel, "state": "pending"})
    except (_owner.codec.CodecError, OSError, ValueError):
        unresolved.append({"kind": "corrupt_legacy_pending", "path": _owner.op_scope.CAP_PENDING, "state": "corrupt"})

    # 2. Hashed B-route operation store (operations/<sha256>/*)
    ops_dir = root_path / _owner.op_scope.STORE / "operations"
    if ops_dir.is_dir():
        try:
            graph = _owner.journal.operation_state_graph(root_path)
            terminals = graph.get("terminals") or {}
            resolved_by = graph.get("resolved_by") or {}
            for op in graph.get("operations") or []:
                op_id = op.get("operation_id")
                if op_id in terminals or op_id in resolved_by:
                    continue
                if _owner._artifact_matches_task_or_scopes(op, scope_set=scope_set, plan_set=plan_set, task_id=task_id):
                    unresolved.append(
                        {
                            "kind": "hashed_pending_operation",
                            "path": _owner.journal._operation_ref(op_id),
                            "state": "pending",
                        }
                    )
        except (_owner.codec.CodecError, OSError, ValueError):
            unresolved.append({"kind": "corrupt_operation_store", "path": _owner.op_scope.STORE, "state": "corrupt"})

    # 3. Explicit top-level B-route journals (*/*.json excluding operations/ and locks/)
    _scan_legacy_pending_markers(_owner, root_path, unresolved, scope_set, plan_set, task_id)

    # 4. Scan docs/planning/b-route/candidates for unapplied pending candidates matching relevant plans/scopes
    cand_dir = root_path / "docs/planning/b-route/candidates"
    if cand_dir.is_dir():
        for cfile in sorted(cand_dir.rglob("*.json")):
            cdoc = _owner._safe_read_json(cfile)
            rel = cfile.relative_to(root_path).as_posix()
            if cdoc is None:
                unresolved.append({"kind": "corrupt_candidate", "path": rel, "state": "corrupt"})
                continue
            cstate = str(cdoc.get("status") or cdoc.get("state") or "pending").strip().lower()
            if cstate not in _owner._COMPLETED_JOURNAL_STATES and cstate not in {"superseded", "rejected", "retired"}:
                if _owner._artifact_matches_task_or_scopes(cdoc, scope_set=scope_set, plan_set=plan_set, task_id=task_id):
                    unresolved.append({"kind": "unresolved_candidate", "path": rel, "state": cstate})

    return unresolved
