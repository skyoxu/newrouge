"""Manifest planning scope, bounded text, contract/flow summaries, and flow scope builder."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _manifest_planning_scope(manifest: dict[str, Any] | None,
                             task_views: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """Return the immutable planning boundary declared by an existing manifest.

    A supplied manifest is an explicit cumulative target, not a hint to plan
    every Requirement in the repository.  Keep the boundary small and derived
    only from the manifest itself so model output cannot widen a pilot into a
    full-project plan.
    """
    if not isinstance(manifest, dict):
        return None
    coverage = manifest.get("coverage") if isinstance(manifest.get("coverage"), dict) else {}
    flows = [row for row in manifest.get("flows", []) if isinstance(row, dict)]
    tests = [row for row in manifest.get("tests", []) if isinstance(row, dict)]
    flow_ids = {str(row.get("id")) for row in flows if str(row.get("id") or "").strip()}
    required_flow_ids = {str(value) for value in coverage.get("required_flow_ids", [])
                         if str(value).strip()}
    if required_flow_ids:
        flow_ids = required_flow_ids
    requirement_ids = {str(value) for row in flows for value in row.get("requirement_ids", [])
                        if str(value).strip()}
    capability_refs = {str(value) for row in flows for value in row.get("capability_refs", [])
                       if str(value).strip()}
    task_ids = {int(value) for row in flows for value in row.get("task_ids", [])
                if type(value) is int}
    test_ids = {str(value) for row in flows for value in row.get("test_ids", [])
                if str(value).strip()}
    test_ids.update(str(row.get("id")) for row in tests if str(row.get("id") or "").strip())
    source_paths = {str(value).replace("\\", "/") for row in flows
                    for value in row.get("source_paths", []) if str(value).strip()}
    contract_refs = {str(handoff.get("contract_ref")).split("#", 1)[0].replace("\\", "/")
                     for row in flows for handoff in (row.get("handoffs", []) or [])
                     if isinstance(handoff, dict) and str(handoff.get("contract_ref") or "").strip()}
    test_paths = {str(row.get("path")).split("#", 1)[0].replace("\\", "/")
                  for row in tests if str(row.get("path") or "").strip()}
    # Older manifests may not carry semantic/capability fields on each flow.
    # Only those legacy manifests may resolve fields from task views.  Once a
    # manifest declares explicit membership, it is the frozen MVG boundary;
    # evidence-owner task views must not widen it with governance-only rows.
    for flow in flows:
        missing_requirements = "requirement_ids" not in flow
        missing_capabilities = "capability_refs" not in flow
        if not missing_requirements and not missing_capabilities:
            continue
        legacy_task_ids = {value for value in flow.get("task_ids", []) if type(value) is int}
        for row in task_views or []:
            if not isinstance(row, dict):
                continue
            try:
                task_id = int(row.get("taskmaster_id"))
            except (TypeError, ValueError):
                continue
            if task_id not in legacy_task_ids:
                continue
            requirement_values = (row.get("semantic_refs")
                                  if isinstance(row.get("semantic_refs"), list)
                                  else row.get("requirement_ids"))
            if missing_requirements:
                requirement_ids.update(str(value) for value in (requirement_values or []) if str(value).strip())
            capability_values = row.get("capability_refs")
            if missing_capabilities:
                capability_refs.update(str(value) for value in (capability_values or []) if str(value).strip())
    return {
        "scope_id": str(coverage.get("scope_id") or manifest.get("mvg_id") or "").strip(),
        "mode": str(coverage.get("mode") or "").strip(),
        "flow_ids": sorted(flow_ids),
        "requirement_ids": sorted(requirement_ids),
        "capability_refs": sorted(capability_refs),
        "task_ids": sorted(task_ids),
        "test_ids": sorted(test_ids),
        "source_paths": sorted(source_paths),
        "contract_refs": sorted(contract_refs),
        "test_paths": sorted(test_paths),
        "excluded_claims": list(coverage.get("excluded_claims") or []),
        "allow_planned_verification": True,
    }


def _bounded_text(value: Any, limit: int = 480) -> str:
    text = str(value or "").strip()
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."


def _contract_candidates(contract_refs: set[str], paths: list[str], *, limit: int = 3,
                         required_paths: list[str] | None = None) -> list[str]:
    """Reduce contract evidence to paths plausibly owned by this task slice."""
    required = {str(path).split('#', 1)[0].replace('\\', '/') for path in (required_paths or [])}
    missing = required - set(paths)
    if missing:
        raise ValueError('incumbent_contract_unprepared:' + ','.join(sorted(missing)))
    selected: list[str] = []
    for ref in sorted(contract_refs):
        tokens = {token.lower() for token in str(ref).replace(".", " ").replace("_", " ").split()
                  if len(token) > 2 and token.lower() not in {"core", "event"}}
        matches = []
        for path in paths:
            stem = Path(path).stem.replace("-", " ").replace("_", " ")
            stem_tokens = {
                token.lower() for token in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", stem)
            }
            if tokens.intersection(stem_tokens):
                matches.append(path)
        selected.extend(matches[:limit])
    if selected:
        return sorted(required | set(sorted(set(selected))[:limit]))
    if required:
        return sorted(required)
    # Task views often carry event/contract identifiers rather than file
    # paths. Keep a bounded real-path fallback so the model can choose an
    # actual prepared contract instead of inventing a GAP pseudo-path.
    return sorted(set(paths))[:limit]


def _flow_summaries(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{key: row.get(key) for key in (
        "id", "outcome", "requirement_ids", "capability_refs", "task_ids", "test_ids",
        "handoffs", "source_paths")}
            for row in rows if isinstance(row, dict)]


def _capability_membership(capabilities: dict[str, Any]) -> tuple[list[str], dict[str, dict[str, Any]], dict[str, list[str]]]:
    order: list[str] = []
    rows: dict[str, dict[str, Any]] = {}
    members: dict[str, list[str]] = {}
    for row in capabilities.get("capabilities", []):
        if not isinstance(row, dict):
            continue
        capability_id = str(row.get("capability_id") or "").strip()
        if not capability_id:
            continue
        order.append(capability_id)
        rows[capability_id] = row
        for requirement_id in pm._list_field(row, "requirement_ids"):
            rid = str(requirement_id).strip()
            if rid:
                members.setdefault(rid, []).append(capability_id)
    return order, rows, members


def build_flow_scopes(semantics: dict[str, Any], capabilities: dict[str, Any],
                      task_views: list[dict[str, Any]], task_ids: list[int],
                      *, batch_size: int = 24,
                      allowed_requirement_ids: set[str] | None = None) -> list[dict[str, Any]]:
    """Partition flow evidence by reviewed Capability membership.

    Capability membership in the prepared Capability file is authoritative for
    this partition. This also handles legacy Requirement capability labels that
    differ from the current Capability IDs without making the model guess.
    """
    cap_order, cap_rows, cap_members = pm._capability_membership(capabilities)
    task_id_set = {int(value) for value in task_ids}
    task_by_requirement: dict[str, set[int]] = {}
    for row in task_views:
        if not isinstance(row, dict):
            continue
        try:
            task_id = int(row.get("taskmaster_id"))
        except (TypeError, ValueError):
            continue
        if task_id not in task_id_set:
            continue
        requirement_values = (row.get("semantic_refs")
                              if isinstance(row.get("semantic_refs"), list)
                              else pm._list_field(row, "requirement_ids"))
        for requirement_id in requirement_values:
            task_by_requirement.setdefault(str(requirement_id), set()).add(task_id)

    grouped: dict[str, list[dict[str, Any]]] = {}
    for requirement in pm._active_delivery_requirements(semantics):
        rid = str(requirement["requirement_id"])
        if allowed_requirement_ids is not None and rid not in allowed_requirement_ids:
            continue
        capability_refs = cap_members.get(rid, [])
        if not capability_refs:
            raise ValueError(f"Requirement {rid} has no membership in the selected Capability version")
        anchor = capability_refs[0]
        grouped.setdefault(anchor, []).append({
            "requirement_id": rid,
            "statement": str(requirement.get("statement") or "").strip(),
            "priority": requirement.get("priority"),
            "owner_hint": requirement.get("owner_hint"),
            "capability_refs": capability_refs,
            "task_ids": sorted(task_by_requirement.get(rid, set())),
        })

    order_index = {value: index for index, value in enumerate(cap_order)}
    anchors = sorted(grouped, key=lambda value: (order_index.get(value, len(order_index)), value))
    scopes: list[dict[str, Any]] = []
    for anchor in anchors:
        rows = grouped[anchor]
        for chunk_index in range(0, len(rows), max(1, batch_size)):
            chunk = rows[chunk_index:chunk_index + max(1, batch_size)]
            scope_id = f"{anchor.lower().replace('_', '-')}-{chunk_index // max(1, batch_size) + 1:02d}"
            capability_ids = sorted({capability_id for row in chunk
                                     for capability_id in row["capability_refs"]})
            scopes.append({
                "scope_id": scope_id,
                "requirements": [{**row, "statement": pm._bounded_text(row.get("statement"))}
                                 for row in chunk],
                "requirement_ids": [row["requirement_id"] for row in chunk],
                "task_ids": sorted({task_id for row in chunk for task_id in row["task_ids"]}),
                "capabilities": [{key: cap_rows[capability_id].get(key) for key in (
                    "capability_id", "title", "description", "requirement_ids", "boundary_rationale")}
                                  for capability_id in capability_ids if capability_id in cap_rows],
            })
    return scopes

EXPORTS = ('_manifest_planning_scope', '_bounded_text', '_contract_candidates', '_flow_summaries', '_capability_membership', 'build_flow_scopes',)
