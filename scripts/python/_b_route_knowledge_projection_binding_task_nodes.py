"""Knowledge projection binding task nodes."""

from __future__ import annotations

from typing import Any


def _project_taskmaster_nodes(_owner, ctx, add):
    tasks_doc = _owner._load_document(ctx, _owner.TASK_FILES[0])
    task_rows = _owner._task_rows(tasks_doc)
    views: dict[str, set[str]] = {}
    for rel, view in ((_owner.TASK_FILES[1], "back"), (_owner.TASK_FILES[2], "gameplay")):
        for row in _owner._task_rows(_owner._load_document(ctx, rel)):
            tid = _owner._id(row.get("taskmaster_id"))
            if tid is not None:
                views.setdefault(tid, set()).add(view)
    task_index: dict[str, dict[str, Any]] = {}
    for row in task_rows:
        tid = _owner._id(row.get("id"))
        if tid is None:
            continue
        raw_status = str(row.get("status") or "pending").strip().lower() if type(row.get("status")) in (str, type(None)) \
            else "pending"
        node = add(_owner._node("task", tid, title=row.get("title"), taskmaster_status=raw_status,
                         implementation_state=_owner._TASKMASTER_STATUS.get(raw_status, "pending"),
                         views=sorted(views.get(tid, set())), original_locator=_owner.TASK_FILES[0] + f"#id={tid}",
                         local_qualification="not_evaluated", task_readiness_blocking=False,
                         dependencies=_owner._ids(row.get("dependencies"))))
        task_index[tid] = {"node": node, "row": row}
    return task_index


def _project_verified_binding_index(_owner, ctx, chain):
    task_bindings: dict[str, set[str]] = {}
    task_plans: dict[str, set[str]] = {}
    task_scopes: dict[str, set[str]] = {}
    flow_bindings: dict[str, set[str]] = {}
    flow_tasks: dict[str, set[str]] = {}
    requirement_tasks: dict[str, set[str]] = {}
    binding_obligations: list[tuple[dict[str, Any], dict[str, Any], str]] = []
    implementation_objects: list[tuple[dict[str, Any], str]] = []
    stale_plans: set[str] = set()
    for path, info in sorted(chain["bindings"].items()):
        binding = info["binding"]
        stage = str(binding.get("stage") or "")
        plan_id = _owner._id(binding.get("plan_id"))
        subject = {"kind": "binding", "id": path}
        owned = _owner._as_list(binding.get("manifest_refs")) + _owner._as_list(binding.get("other_verification_refs"))
        if not _owner._check_freshness(
            ctx, owned, path, path, subject,
            sealed_logs=_owner._sealed_log_digests(ctx, path, info.get("receipts") or info.get("receipt")),
        ) and plan_id is not None:
            stale_plans.add(plan_id)
        for mapping in _owner._projected_binding_task_mappings(binding):
            tid = _owner._id(mapping.get("task_id")) if isinstance(mapping, dict) else None
            if tid is None:
                continue
            task_bindings.setdefault(tid, set()).add(stage)
            if plan_id is not None:
                task_plans.setdefault(tid, set()).add(plan_id)
            task_scopes.setdefault(tid, set()).add(info["scope_id"])
            for fid in _owner._ids(mapping.get("flow_ids")):
                flow_bindings.setdefault(fid, set()).add(stage)
                flow_tasks.setdefault(fid, set()).add(tid)
            for rid in _owner._ids(mapping.get("requirement_ids")):
                requirement_tasks.setdefault(rid, set()).add(tid)
        for obligation in _owner._as_list(binding.get("obligations")):
            if isinstance(obligation, dict):
                binding_obligations.append((obligation, binding, path))
        for obj in _owner._as_list(binding.get("implementation_objects")):
            if isinstance(obj, dict):
                implementation_objects.append((obj, path))
    return (
        task_bindings, task_plans, task_scopes, flow_bindings, flow_tasks, requirement_tasks,
        binding_obligations, implementation_objects, stale_plans,
    )


def _mark_governed_task_membership(_owner, task_index, task_bindings, task_plans, task_scopes, origin_tasks, edge):
    for tid, entry in task_index.items():
        node = entry["node"]
        bound = _owner._binding_planning_state(task_bindings.get(tid, set()))
        if bound:
            node["planning_state"] = bound
        elif tid in origin_tasks:
            node["planning_state"] = "3c_compiled"
        node["governed"] = bool(bound or tid in origin_tasks)
        node["plan_ids"] = sorted(task_plans.get(tid, set()))
        node["scope_ids"] = sorted(task_scopes.get(tid, set()))
        if bound:
            node["local_qualification"] = "governed_by_chapter6_gate"
        for dep in node.get("dependencies") or []:
            edge(("task", tid), ("task", dep), "depends_on")


def _project_implementation_resources(_owner, ctx, implementation_objects, task_index, add, edge, edges):
    resource_owners: dict[tuple[str, str], set[str]] = {}
    resource_planned: set[tuple[str, str]] = set()
    for obj, path in implementation_objects:
        files = _owner._owned_files(obj.get("target_ref"))
        refs = [item["path"] for item in files]
        contracts, scenes = _owner._resource_refs(refs + [obj.get("expected_type") if type(obj.get("expected_type")) is str else ""])
        if obj.get("kind") == "scene":
            scenes.update(ref for ref in refs if ref.endswith(".tscn"))
        for kind, collection in (("contract", contracts), ("scene", scenes)):
            for ref in collection:
                key = (kind, ref)
                resource_owners.setdefault(key, set()).update(_owner._ids(obj.get("responsible_task_ids")))
                if obj.get("availability") == "planned":
                    resource_planned.add(key)
    for tid, entry in task_index.items():
        contracts, scenes = _owner._resource_refs(entry["row"])
        for kind, collection in (("contract", contracts), ("scene", scenes)):
            for ref in collection:
                resource_owners.setdefault((kind, ref), set()).add(tid)
    for item in list(edges):
        kind, _, ref = item["to"].partition(":")
        if kind in ("contract", "scene"):
            resource_owners.setdefault((kind, ref), set())
    for (kind, ref), owners in sorted(resource_owners.items()):
        exists = ctx.exists_any(ref)
        states = [task_index[t]["node"]["implementation_state"] for t in owners if t in task_index]
        add(_owner._node(kind, ref, path=ref, resource_exists=exists, planned_only=not exists,
                  declared_planned=(kind, ref) in resource_planned, owner_task_ids=sorted(owners),
                  implementation_state=("planned_unimplemented" if not exists else _owner._aggregate_implementation(states)),
                  planning_state="3c_compiled" if (kind, ref) in resource_planned else "legacy_unmapped"))
        for tid in sorted(owners):
            edge(("task", tid), (kind, ref), "implements")
