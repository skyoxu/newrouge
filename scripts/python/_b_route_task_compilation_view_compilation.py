"""Task compilation view compilation."""

from __future__ import annotations

from typing import Any


def _validate_compiled_acceptance_entries(_owner, entries: Any) -> list[str]:
    _owner._require(
        isinstance(entries, list) and bool(entries),
        "nonempty acceptance list with Refs:",
        entries,
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
    )
    for item in entries:
        _owner._require(
            type(item) is str and "Refs:" in item,
            "acceptance string entry containing 'Refs:'",
            item,
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
        )
    return list(dict.fromkeys(entries))


def _merged_compilation_fields(_owner, current, delta, plan_ref, binding_path):
    merged_reqs = sorted(set(current.get("requirement_ids", [])) | set(delta.get("requirement_ids", [])))
    merged_sem = sorted(set(current.get("semantic_refs", [])) | set(merged_reqs))
    merged_src = list(dict.fromkeys([
        *current.get("source_refs", []),
        *delta.get("source_refs", []),
        plan_ref["path"],
    ]))
    merged_labels = sorted(set(current.get("labels", [])) | {"b-route", "3c-compiled"})
    merged_ev = list(dict.fromkeys([*current.get("evidence_refs", []), binding_path]))
    patch: dict[str, Any] = {
        "requirement_ids": merged_reqs,
        "semantic_refs": merged_sem,
        "source_refs": merged_src,
        "labels": merged_labels,
        "evidence_refs": merged_ev,
        "semantic_review_tier": current.get("semantic_review_tier") or "targeted",
    }
    return patch


def _reuse_compiled_view_task(_owner, delta, existing_by_tid, touched_tids, candidates, plan_id, plan_ref, binding_path):
    tid = delta["task_id"]
    touched_tids.add(tid)
    current = existing_by_tid[tid]
    patch = _merged_compilation_fields(_owner, current, delta, plan_ref, binding_path)
    current_acc = list(current.get("acceptance", []))
    if not any(isinstance(acc, str) and "Refs:" in acc for acc in current_acc):
        patch["acceptance"] = [
            *current_acc,
            f"Preserve {current['id']} under plan {plan_id}. Refs: {plan_ref['path']}",
        ]
    candidates.append({
        "id": current["id"],
        "change_action": "update",
        "field_updates": patch,
    })


def _update_compiled_view_task(
    _owner, delta, allocated, existing_by_tid, touched_tids, candidates, plan_ref, binding_path,
    protected_proposed_fields,
):
    tid = delta["task_id"]
    touched_tids.add(tid)
    current = existing_by_tid[tid]
    patch = _merged_compilation_fields(_owner, current, delta, plan_ref, binding_path)
    proposed_fields = delta.get("proposed_fields")
    if isinstance(proposed_fields, dict):
        for key, val in proposed_fields.items():
            _owner._require(
                key not in protected_proposed_fields,
                "proposed_fields must not overwrite protected Task identity/status/history/refs",
                key,
                _owner.codec.ReasonCode.CONFLICT,
            )
            if key == "acceptance":
                validated_val = _validate_compiled_acceptance_entries(_owner, val)
                patch["acceptance"] = list(dict.fromkeys([*current.get("acceptance", []), *validated_val]))
            elif key in ("depends_on", "dependencies") and isinstance(val, list):
                patch[key] = [
                    allocated[d]["business_id"] if isinstance(d, str) and d in allocated else _owner.deepcopy(d)
                    for d in val
                ]
            else:
                patch[key] = _owner.deepcopy(val)
    if "acceptance" in patch:
        patch["acceptance"] = _validate_compiled_acceptance_entries(_owner, patch["acceptance"])
    candidates.append({
        "id": current["id"],
        "change_action": "update",
        "field_updates": patch,
    })


def _create_compiled_view_task(
    _owner, delta, allocated, created_meta, touched_tids, candidates, plan_id, plan_ref,
    binding_path, view_name, protected_proposed_fields,
):
    alloc = allocated[delta["candidate_key"]]
    bid = alloc["business_id"]
    tid = alloc["taskmaster_id"]
    created_meta[bid] = tid
    touched_tids.add(tid)
    labels = [
        "3c-compiled" if lbl == "3c-preview" else lbl
        for lbl in delta.get("labels", [])
    ]
    if "3c-compiled" not in labels:
        labels.append("3c-compiled")
    source_refs = list(dict.fromkeys([
        *delta.get("source_refs", []),
        plan_ref["path"],
    ]))
    acceptance = list(delta.get("acceptance", []))
    if not acceptance:
        acceptance = [f"Deliver {bid} under plan {plan_id}. Refs: {plan_ref['path']}"]
    cand_row: dict[str, Any] = {
        "id": bid,
        "change_action": "create",
        "story_id": f"B-ROUTE-{plan_id}",
        "title": delta["title"],
        "description": delta.get("description") or delta["title"],
        "status": "pending",
        "priority": delta.get("priority") or "P2",
        "layer": delta.get("layer") or ("core" if view_name == "gameplay" else "adapter"),
        "owner": delta.get("owner") or ("gameplay" if view_name == "gameplay" else "architecture"),
        "labels": sorted(set(labels)),
        "source_refs": source_refs,
        "requirement_ids": sorted(set(delta.get("requirement_ids", []))),
        "semantic_refs": sorted(set(delta.get("semantic_refs", delta.get("requirement_ids", [])))),
        "acceptance": acceptance,
        "test_strategy": list(delta.get("test_strategy", [])),
        "evidence_refs": [binding_path],
    }
    proposed_fields = delta.get("proposed_fields")
    if isinstance(proposed_fields, dict):
        for key, val in proposed_fields.items():
            _owner._require(
                key not in protected_proposed_fields,
                "proposed_fields must not overwrite protected Task identity/status/history/refs",
                key,
                _owner.codec.ReasonCode.CONFLICT,
            )
            if key == "acceptance":
                _owner._require(
                    isinstance(val, list),
                    "acceptance list in proposed_fields",
                    val,
                    _owner.codec.ReasonCode.SEMANTIC_ERROR,
                )
                cand_row["acceptance"] = list(dict.fromkeys([*cand_row["acceptance"], *val]))
            elif key in ("depends_on", "dependencies") and isinstance(val, list):
                cand_row[key] = [
                    allocated[d]["business_id"] if isinstance(d, str) and d in allocated else _owner.deepcopy(d)
                    for d in val
                ]
            else:
                cand_row[key] = _owner.deepcopy(val)
    cand_row["acceptance"] = _validate_compiled_acceptance_entries(_owner, cand_row["acceptance"])
    candidates.append(cand_row)


def _compile_business_task_views(_owner, triplet, view_deltas, allocated, plan_id, plan_ref, binding_path):
    updated_views: dict[str, list[dict[str, Any]]] = {}
    touched_tids: set[int] = set()

    for view_name in ("back", "gameplay"):
        existing_rows = _owner.deepcopy(triplet["docs"][view_name])
        existing_by_tid = {row["taskmaster_id"]: row for row in existing_rows}
        candidates: list[dict[str, Any]] = []
        created_meta: dict[str, int] = {}

        protected_proposed_fields = frozenset({
            "id",
            "taskmaster_id",
            "status",
            "subtasks",
            "evidence_refs",
            "history",
            "source_refs",
            "requirement_ids",
            "semantic_refs",
            "semantic_review_tier",
            "taskmaster_exported",
        })

        for delta in view_deltas.get(view_name, []):
            action = delta["action"]
            if action == "reuse":
                _reuse_compiled_view_task(_owner,
                    delta, existing_by_tid, touched_tids, candidates, plan_id, plan_ref, binding_path,
                )
                continue
            if action == "retire":
                # Preserve mature task row, ID, status, and history in Taskmaster views;
                # retirement removes this plan's binding/origin ownership only.
                candidates.append({
                    "id": delta["business_id"],
                    "change_action": "reuse",
                })
                continue
            if delta.get("task_id") is None:
                _create_compiled_view_task(_owner,
                    delta, allocated, created_meta, touched_tids, candidates, plan_id, plan_ref, binding_path, view_name, protected_proposed_fields,
                )
            else:
                _update_compiled_view_task(_owner,
                    delta, allocated, existing_by_tid, touched_tids, candidates, plan_ref, binding_path, protected_proposed_fields,
                )

        updated_rows, _ops, conflicts = _owner.compile_task_triplet.build_change_plan(
            existing_rows, candidates, view_name
        )
        _owner._require(
            not conflicts,
            "conflict-free compile_task_triplet change plan",
            conflicts,
            _owner.codec.ReasonCode.CONFLICT,
        )
        for row in updated_rows:
            bid = row["id"]
            if bid in created_meta:
                row["taskmaster_id"] = created_meta[bid]
                row["taskmaster_exported"] = True
                row["semantic_review_tier"] = row.get("semantic_review_tier") or "targeted"
        updated_views[view_name] = updated_rows
    return updated_views, touched_tids
