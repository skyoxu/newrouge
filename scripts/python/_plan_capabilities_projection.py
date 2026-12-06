#!/usr/bin/env python3
"""Formal Capability payload, task ref projection, topology edges, and readiness rebind helpers."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any


def _formal_payload(
    cap: Any, candidate: dict[str, Any], alignment: dict[str, Any], source_revision: str,
) -> tuple[dict[str, Any], dict[str, str]]:
    mapping = {
        str(row.get("candidate_id")): str(row.get("stable_id"))
        for row in alignment.get("decisions", [])
        if row.get("candidate_id") and row.get("stable_id") and row.get("action") != "retire"
    }
    rows = []
    for item in candidate.get("capabilities", []):
        temp = str(item.get("capability_id") or "")
        stable = mapping.get(temp)
        if not stable:
            raise ValueError(f"candidate Capability lacks resolved stable identity: {temp}")
        rows.append({
            "capability_id": stable,
            "title": str(item.get("title") or ""),
            "description": str(item.get("description") or ""),
            "requirement_ids": sorted({str(value) for value in item.get("requirement_ids", [])}),
            "boundary_rationale": str(item.get("boundary_rationale") or ""),
            "source_block_ids": sorted({str(value) for value in item.get("source_block_ids", [])}),
        })
    return {
        "schema_version": "newrouge.capabilities.v1",
        "generated_at_utc": cap.now(),
        "source_revision": source_revision,
        "capabilities": rows,
    }, mapping


def _task_capability_refs(
    task_rows: list[dict[str, Any]], cap_by_req: dict[str, set[str]],
) -> tuple[list[dict[str, Any]], set[str]]:
    changed: set[str] = set()
    out = deepcopy(task_rows)
    for row in out:
        if not isinstance(row, dict):
            continue
        refs = [str(value) for value in row.get("semantic_refs", row.get("requirement_ids", []))]
        next_refs = sorted({cid for rid in refs for cid in cap_by_req.get(rid, set())})
        current = sorted({str(value) for value in row.get("capability_refs", [])})
        if current != next_refs:
            row["capability_refs"] = next_refs
            task_id = row.get("taskmaster_id")
            if task_id is not None:
                changed.add(str(task_id))
    return out, changed


def _build_topology_edges(
    cap: Any, root: Path, formal: dict[str, Any], back: list[dict[str, Any]], gameplay: list[dict[str, Any]],
) -> tuple[Path, dict[str, Any]]:
    edges_path = root / cap.FORMAL_EDGES
    edges_doc = cap.load_json(edges_path, {})
    kept = [
        row for row in edges_doc.get("edges", [])
        if isinstance(row, dict)
        and row.get("source_type") != "capability"
        and row.get("target_type") != "capability"
    ]
    for item in formal["capabilities"]:
        for rid in item["requirement_ids"]:
            kept.append({
                "source_type": "requirement",
                "source_id": rid,
                "target_type": "capability",
                "target_id": item["capability_id"],
                "relation": "grouped_by",
            })
    task_caps: dict[str, set[str]] = {}
    for rows in (back, gameplay):
        for row in rows:
            if not isinstance(row, dict) or row.get("taskmaster_id") is None:
                continue
            tid = str(row["taskmaster_id"])
            task_caps.setdefault(tid, set()).update(str(value) for value in row.get("capability_refs", []))
    for tid, refs in sorted(task_caps.items()):
        for cid in sorted(refs):
            kept.append({
                "source_type": "capability",
                "source_id": cid,
                "target_type": "task",
                "target_id": tid,
                "relation": "implemented_by",
            })
    return edges_path, {
        "schema_version": "newrouge.topology-edges.v1",
        "generated_at_utc": cap.now(),
        "source_revision": formal["source_revision"],
        "edges": kept,
    }


def _augment_rebind_authority_scope(
    root: Path, authority_scope: dict[str, Any], reconciliation: dict[str, Any],
) -> dict[str, Any]:
    from chapter5_semantic_reconciliation import augment_authority_scope_from_acceptance_links
    stored_scope = reconciliation.get("authority_scope", {})
    stored_refs = []
    if isinstance(stored_scope, dict):
        for kind in ("contracts", "adrs"):
            for item in stored_scope.get(kind, []):
                if isinstance(item, dict) and str(item.get("ref") or "").strip():
                    stored_refs.append(str(item.get("ref")))
    if not stored_refs:
        return authority_scope
    return augment_authority_scope_from_acceptance_links(
        root,
        authority_scope,
        {"acceptance_links": [{"authority_refs": sorted(set(stored_refs))}]},
    )


def _compare_capability_rebind_fingerprints(
    cap: Any, old: dict[str, Any], new: dict[str, Any],
) -> tuple[bool, Any, Any]:
    old_payload = deepcopy(old.get("payload") or {})
    new_payload = deepcopy(new.get("payload") or {})
    old_surface = deepcopy(old_payload.get("task_semantic_surface") or {})
    new_surface = deepcopy(new_payload.get("task_semantic_surface") or {})
    old_caps = old_surface.pop("capability_refs", [])
    new_caps = new_surface.pop("capability_refs", [])
    old_payload["task_semantic_surface"] = old_surface
    new_payload["task_semantic_surface"] = new_surface
    return cap.canonical_sha(old_payload) == cap.canonical_sha(new_payload), old_caps, new_caps


def _rebind_readiness(
    cap: Any, root: Path, task_id: str, run_id: str,
    *, task_rows: list[dict[str, Any]] | None = None,
    pending_targets: dict[Path, Any] | None = None,
) -> dict[str, Any]:
    from chapter5_semantic_reconciliation import (
        DEFAULT_CH3_SEMANTICS, DEFAULT_EXTRACTION_SNAPSHOT, DEFAULT_SOURCE_LEDGER,
        DEFAULT_SOURCE_MANIFEST, _canonical_sha, _load_json, _load_task_rows, _task_bundle,
        build_chapter5_input_fingerprint, build_task_authority_scope,
        readiness_path_for_task, reconciliation_path_for_task,
    )
    readiness_path = readiness_path_for_task(root, task_id)
    reconciliation_path = reconciliation_path_for_task(root, task_id)
    if not readiness_path.is_file() or not reconciliation_path.is_file():
        return {"task_id": task_id, "status": "missing"}
    reconciliation = _load_json(reconciliation_path, {})
    readiness = _load_json(readiness_path, {})
    old = reconciliation.get("input_fingerprint")
    if not isinstance(old, dict):
        return {"task_id": task_id, "status": "blocked", "reason": "missing_old_fingerprint"}
    task = _task_bundle(task_rows if task_rows is not None else _load_task_rows(root), task_id)
    authority_scope, errors = build_task_authority_scope(root, task)
    if errors:
        return {"task_id": task_id, "status": "blocked", "reason": "authority_scope_invalid"}
    authority_scope = _augment_rebind_authority_scope(root, authority_scope, reconciliation)
    snapshot = _load_json(root / DEFAULT_EXTRACTION_SNAPSHOT, {})
    new = build_chapter5_input_fingerprint(
        root, manifest_path=root / DEFAULT_SOURCE_MANIFEST, ledger_path=root / DEFAULT_SOURCE_LEDGER,
        snapshot=snapshot, semantics_path=root / DEFAULT_CH3_SEMANTICS, task=task,
        authority_scope=authority_scope,
        authority_reconciliation=(
            reconciliation.get("authority_reconciliation", [])
            if isinstance(reconciliation.get("authority_reconciliation"), list) else []
        ),
    )
    unchanged, old_caps, new_caps = _compare_capability_rebind_fingerprints(cap, old, new)
    if not unchanged:
        return {"task_id": task_id, "status": "blocked", "reason": "fingerprint_changed_beyond_capability_refs"}
    rebind_info = {
        "run_id": run_id, "previous_capability_refs": old_caps,
        "current_capability_refs": new_caps, "rebound_at_utc": cap.now(),
    }
    reconciliation["input_fingerprint"] = new
    reconciliation["capability_rebind"] = rebind_info
    readiness["input_fingerprint"] = new
    readiness["reconciliation_sha256"] = "sha256:" + _canonical_sha(reconciliation)
    readiness["capability_rebind"] = rebind_info
    if pending_targets is None:
        cap.atomic_json(reconciliation_path, reconciliation)
        cap.atomic_json(readiness_path, readiness)
    else:
        pending_targets[reconciliation_path] = reconciliation
        pending_targets[readiness_path] = readiness
    return {"task_id": task_id, "status": "rebound", "capability_refs": new_caps}
