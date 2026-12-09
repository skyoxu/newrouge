"""Input set project task inputs."""

from __future__ import annotations

from typing import Any


def _read_task_definition_views(_owner, observations):
    import _b_route_fast_cache as fast_cache
    triplet_raw = {name: observations.read(rel) for name, rel in _owner.resolver.TRIPLET.items()}
    docs, master_tasks, views, task_join = fast_cache.cached_triplet_join(
        triplet_raw["master"], triplet_raw["back"], triplet_raw["gameplay"], readonly=True
    )

    back_by_tid: dict[int, list[dict[str, Any]]] = {}
    for row in docs["back"]:
        back_by_tid.setdefault(row["taskmaster_id"], []).append(row)
    gameplay_by_tid: dict[int, list[dict[str, Any]]] = {}
    for row in docs["gameplay"]:
        gameplay_by_tid.setdefault(row["taskmaster_id"], []).append(row)
    return triplet_raw, master_tasks, views, task_join, back_by_tid, gameplay_by_tid


def _observe_task_dependency_eligibility(_owner, task_id, master_tasks, back_by_tid, gameplay_by_tid, views, result):
    direct_deps, transitive_deps = _owner._compute_dependency_closure(
        task_id,
        master_tasks=master_tasks,
        back_by_tid=back_by_tid,
        gameplay_by_tid=gameplay_by_tid,
        views=views,
    )

    # Build live dependency eligibility OUTSIDE input_set_digest (never copied into authority).
    master_row = master_tasks[task_id]
    _owner.protection._task_state(master_row, master=True)
    for dep_tid in transitive_deps:
        _owner.protection._task_state(master_tasks[dep_tid], master=True)
    result["dependency_eligibility"] = {
        "status_authority": _owner.resolver.TRIPLET["master"],
        "self_task_id": task_id,
        "self_live_status": master_row["status"],
        "self_done_required": False,
        "direct_dependency_ids": direct_deps,
        "transitive_dependency_ids": transitive_deps,
        "dependencies": [
            {
                "task_id": dep_tid,
                "direct": dep_tid in direct_deps,
                "live_status": master_tasks[dep_tid]["status"],
                "done": master_tasks[dep_tid]["status"] == "done",
            }
            for dep_tid in transitive_deps
        ],
        "all_dependencies_done": all(
            master_tasks[dep_tid]["status"] == "done" for dep_tid in transitive_deps
        ),
        "non_done_dependency_ids": [
            dep_tid for dep_tid in transitive_deps if master_tasks[dep_tid]["status"] != "done"
        ],
        "unmet_dependencies_allowed": True,
    }
    return direct_deps, transitive_deps, master_row


def _record_task_input_projections(
    _owner,
    task_id,
    master_tasks,
    back_by_tid,
    gameplay_by_tid,
    triplet_raw,
    direct_deps,
    transitive_deps,
    items,
):
    self_proj = _owner._task_projection_bundle(
        task_id,
        master_tasks=master_tasks,
        back_by_tid=back_by_tid,
        gameplay_by_tid=gameplay_by_tid,
    )
    items[("task_definition", f"task:{task_id}:master")] = _owner._make_item(
        category="task_definition",
        locator=f"task:{task_id}:master",
        raw_digest=_owner.codec.raw_digest(triplet_raw["master"]),
        normalization_mode="task_definition_projection",
        codec_version=_owner.codec.PROJECTION_CODEC,
        normalized_digest=_owner.codec.canonical_digest(self_proj["master"]),
        return_stage="3C",
        details={"path": _owner.resolver.TRIPLET["master"], "task_id": task_id},
    )
    for view_name, view_rows in (("back", back_by_tid.get(task_id, [])), ("gameplay", gameplay_by_tid.get(task_id, []))):
        for vrow in sorted(view_rows, key=lambda r: r["id"]):
            proj_v = _owner.protection.task_definition_projection(vrow)
            items[("task_definition", f"task:{task_id}:{view_name}:{vrow['id']}")] = _owner._make_item(
                category="task_definition",
                locator=f"task:{task_id}:{view_name}:{vrow['id']}",
                raw_digest=_owner.codec.raw_digest(triplet_raw[view_name]),
                normalization_mode="task_definition_projection",
                codec_version=_owner.codec.PROJECTION_CODEC,
                normalized_digest=_owner.codec.canonical_digest(proj_v),
                return_stage="3C",
                details={"path": _owner.resolver.TRIPLET[view_name], "task_id": task_id, "business_id": vrow["id"]},
            )

    # 5. Record transitive dependency Task projections.
    for dep_tid in transitive_deps:
        dep_proj = _owner._task_projection_bundle(
            dep_tid,
            master_tasks=master_tasks,
            back_by_tid=back_by_tid,
            gameplay_by_tid=gameplay_by_tid,
        )
        dep_norm = _owner.codec.canonical_digest(dep_proj)
        items[("dependency_task", f"dependency:task:{dep_tid}")] = _owner._make_item(
            category="dependency_task",
            locator=f"dependency:task:{dep_tid}",
            raw_digest=_owner.codec.raw_digest(_owner._json_raw_bytes(dep_proj)),
            normalization_mode="task_definition_projection",
            codec_version=_owner.codec.PROJECTION_CODEC,
            normalized_digest=dep_norm,
            return_stage="3C",
            details={"task_id": dep_tid, "direct": dep_tid in direct_deps},
        )
