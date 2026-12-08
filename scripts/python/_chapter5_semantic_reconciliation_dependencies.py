"""Reconcile dependency decisions and validate the final task graph."""

from __future__ import annotations

from typing import Any


def _check_dependencies(m, task_rows, task, task_id, decisions, findings):
    dependency_decisions = decisions.get("dependency_decisions", [])
    if not isinstance(dependency_decisions, list):
        dependency_decisions = []
    scoped_ids, global_ids, master_to_view, master_ids, identity_errors = m._task_dependency_maps(task_rows)
    selected_views = [str(item.get("view") or "") for item in task_rows if item.get("task_id") == str(task_id)]

    def decision_dependency_id(value: Any) -> str:
        raw = m._canonical_task_id(value)
        if raw in master_ids:
            return raw
        matches = {
            resolved
            for view in selected_views
            for resolved in [
                m._resolve_dependency_id(
                    raw,
                    source_view=view,
                    scoped=scoped_ids,
                    global_unique=global_ids,
                    master_ids=master_ids,
                )
            ]
            if resolved
        }
        return next(iter(matches)) if len(matches) == 1 else ""

    dep_by_id = {
        decision_dependency_id(row.get("dependency_id")): row
        for row in dependency_decisions
        if isinstance(row, dict) and decision_dependency_id(row.get("dependency_id"))
    }

    dependency_corrections = _resolve_dependency_corrections(m, task, dep_by_id, dependency_decisions, decision_dependency_id)
    final_dependencies = set(task["depends_on"])
    for row in dependency_corrections:
        dep = decision_dependency_id(row.get("dependency_id")) or m._canonical_task_id(row.get("dependency_id"))
        if not dep:
            continue
        if row.get("action") == "remove":
            final_dependencies.discard(dep)
        elif row.get("action") in {"keep", "add"}:
            final_dependencies.add(dep)

    _verify_dependency_graph(m, task_rows, task, task_id, final_dependencies, scoped_ids,
                             global_ids, master_ids, identity_errors, findings)
    return dependency_corrections, final_dependencies


def _resolve_dependency_corrections(m, task, dep_by_id, dependency_decisions, decision_dependency_id):
    dependency_corrections: list[dict[str, Any]] = []
    for dep in task["depends_on"]:
        decision = dep_by_id.get(dep)
        if not isinstance(decision, dict):
            dependency_corrections.append({
                "dependency_id": dep,
                "action": "needs_human_decision",
                "reason": "existing dependency lacks Chapter 5 semantic evidence",
                "evidence": [],
            })
            continue
        action = str(decision.get("action") or "").strip()
        reason = str(decision.get("dependency_reason") or decision.get("reason") or "").strip()
        evidence = [str(x) for x in decision.get("dependency_evidence", decision.get("evidence", [])) if str(x).strip()]
        relation = str(decision.get("relation") or "").strip()
        effective_action = "keep" if action == "add" else action
        valid = effective_action in {"keep", "remove"} and bool(reason)
        if effective_action == "keep":
            valid = valid and relation in m.ALLOWED_DEPENDENCY_RELATIONS and bool(evidence)
        dependency_corrections.append({
            "dependency_id": dep,
            "action": effective_action if valid else "needs_human_decision",
            "relation": relation,
            "dependency_reason": reason,
            "dependency_evidence": evidence,
        })
    for decision in dependency_decisions:
        if not isinstance(decision, dict) or str(decision.get("action") or "") != "add":
            continue
        dep = decision_dependency_id(decision.get("dependency_id"))
        if dep in task["depends_on"]:
            continue
        relation = str(decision.get("relation") or "").strip()
        reason = str(decision.get("dependency_reason") or decision.get("reason") or "").strip()
        evidence = [str(x) for x in decision.get("dependency_evidence", decision.get("evidence", [])) if str(x).strip()]
        dependency_corrections.append({
            "dependency_id": dep,
            "action": "add" if dep and relation in m.ALLOWED_DEPENDENCY_RELATIONS and reason and evidence else "needs_human_decision",
            "relation": relation,
            "dependency_reason": reason,
            "dependency_evidence": evidence,
        })
    return dependency_corrections



def _verify_dependency_graph(m, task_rows, task, task_id, final_dependencies, scoped_ids, global_ids,
                             master_ids, identity_errors, findings):
    numeric_task = int(task_id) if str(task_id).isdigit() else None
    for dep in sorted(final_dependencies):
        if numeric_task is not None and dep.isdigit() and int(dep) > numeric_task:
            findings.append({
                "finding_type": "dependency",
                "status": "invalid_dependency",
                "dependency_id": dep,
                "reason": "forward dependency is not allowed after Chapter 5 stabilization",
            })

    graph: dict[str, set[str]] = {}
    unresolved_graph_dependencies: list[dict[str, str]] = []
    for item in task_rows:
        row = item["row"]
        source = str(item["task_id"])
        graph.setdefault(source, set())
        for raw_dependency in row.get("depends_on", []):
            resolved = m._resolve_dependency_id(
                raw_dependency,
                source_view=str(item.get("view") or ""),
                scoped=scoped_ids,
                global_unique=global_ids,
                master_ids=master_ids,
            )
            if resolved:
                graph[source].add(resolved)
            else:
                unresolved_graph_dependencies.append({
                    "task_id": source,
                    "dependency_id": str(raw_dependency),
                })
    graph[str(task_id)] = set(final_dependencies)
    for row in unresolved_graph_dependencies:
        findings.append({
            "finding_type": "dependency",
            "status": "invalid_dependency",
            **row,
            "reason": "dependency id cannot be resolved to a unique Taskmaster id",
        })
    for value in task.get("dependency_identity_errors", []) + identity_errors:
        findings.append({
            "finding_type": "dependency",
            "status": "invalid_dependency",
            "reason": value,
        })

    def reaches(start: str, target: str, visiting: set[str]) -> bool:
        if start == target:
            return True
        if start in visiting:
            return False
        visiting.add(start)
        return any(reaches(dep, target, visiting) for dep in graph.get(start, set()))

    if any(reaches(dep, str(task_id), set()) for dep in final_dependencies):
        findings.append({
            "finding_type": "dependency",
            "status": "invalid_dependency",
            "reason": "dependency cycle detected after Chapter 5 stabilization",
        })
