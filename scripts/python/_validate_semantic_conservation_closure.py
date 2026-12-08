"""Check semantic sink coverage and construct existing graph edges."""

from __future__ import annotations

from typing import Any


def closure_checks(m, semantics: dict[str, Any], candidates: dict[str, Any] | None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    requirements = {
        str(row.get("requirement_id")): row
        for row in semantics.get("requirements", [])
        if isinstance(row, dict) and row.get("requirement_id")
    }
    task_sinks = {}
    invalid_task_refs = []
    complexity_violations = []
    edges = []
    edge_keys = set()

    def add_edge(source_type: str, source_id: str, target_type: str, target_id: str, relation: str, **extra: Any) -> None:
        key = (source_type, source_id, target_type, target_id, relation)
        if key in edge_keys:
            return
        edge_keys.add(key)
        edges.append({
            "source_type": source_type,
            "source_id": source_id,
            "target_type": target_type,
            "target_id": target_id,
            "relation": relation,
            **extra,
        })


    _collect_candidate_edges(candidates, requirements, task_sinks, invalid_task_refs, complexity_violations, add_edge)
    orphan = []
    coverage = []
    for rid, requirement in requirements.items():
        if str(requirement.get("status", "active")).casefold() != "active":
            continue
        if requirement.get("delivery_relevant") is not True:
            continue
        non_task_sinks = [
            sink for sink in requirement.get("non_task_sinks", [])
            if isinstance(sink, dict)
            and str(sink.get("type") or "") in m.NON_TASK_SINK_TYPES
            and str(sink.get("id") or "").strip()
        ]
        task_ids = sorted(set(task_sinks.get(rid, [])))
        has_sink = bool(task_ids or non_task_sinks)
        row = {
            "requirement_id": rid,
            "task_ids": task_ids,
            "non_task_sinks": non_task_sinks,
            "coverage_status": "covered" if has_sink else "orphan",
        }
        coverage.append(row)
        if not has_sink:
            orphan.append(row)

    return {
        "delivery_requirement_count": len(coverage),
        "orphan_delivery_requirements": orphan,
        "invalid_task_semantic_refs": invalid_task_refs,
        "complexity_violations": complexity_violations,
        "task_coverage": coverage,
    }, edges


def _collect_candidate_edges(candidates, requirements, task_sinks, invalid_task_refs, complexity_violations, add_edge):
    candidate_rows = [
        row for row in (candidates or {}).get("candidates", []) if isinstance(row, dict)
    ]
    for task in candidate_rows:
        if str(task.get("status", task.get("taskmaster_status", ""))).casefold() == "cancelled":
            continue
        task_id = str(task.get("taskmaster_id") or task.get("id") or "")
        try:
            score = int(task.get("complexity_score") or 0)
        except (TypeError, ValueError):
            score = 99
        if score > 7:
            complexity_violations.append({"task_id": task_id, "complexity_score": score})
        refs = task.get("semantic_refs", task.get("requirement_ids", []))
        if not isinstance(refs, list):
            invalid_task_refs.append({"task_id": task_id, "reason": "invalid_ref_shape"})
            continue
        for value in refs:
            rid = str(value)
            requirement = requirements.get(rid)
            if requirement is None:
                invalid_task_refs.append({"task_id": task_id, "requirement_id": rid, "reason": "unknown"})
                continue
            if str(requirement.get("status", "active")).casefold() in {"removed", "superseded"}:
                invalid_task_refs.append({"task_id": task_id, "requirement_id": rid, "reason": "stale"})
                continue
            task_sinks.setdefault(rid, []).append(task_id)
            add_edge(
                "requirement", rid, "task", task_id, "implemented_by",
                contribution=str(task.get("contribution") or "implementation"),
            )
        for capability_id in task.get("capability_refs", []):
            add_edge("capability", str(capability_id), "task", task_id, "implemented_by")
