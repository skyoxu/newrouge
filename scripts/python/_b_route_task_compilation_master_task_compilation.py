"""Task compilation master task compilation."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _compile_master_tasks(_owner, triplet, updated_views, touched_tids, allocated):
    master_doc = _owner.deepcopy(triplet["docs"]["master"])
    tag_tasks = master_doc["master"]["tasks"]
    existing_master_idx = {row["id"]: idx for idx, row in enumerate(tag_tasks)}

    rows_by_numeric: dict[int, list[dict[str, Any]]] = {}
    id_map: dict[str, int] = {}
    for view_name in ("back", "gameplay"):
        for row in updated_views[view_name]:
            tid = row["taskmaster_id"]
            id_map[row["id"]] = tid
            rows_by_numeric.setdefault(tid, []).append(row)

    for tid in sorted(touched_tids):
        src = _owner.build_taskmaster_tasks.merge_numeric_view_group(rows_by_numeric[tid], tid)
        title = src.get("title") or str(tid)
        description = src.get("description") or ""
        details_parts: list[str] = []
        if src.get("story_id"):
            details_parts.append(f"Story: {src['story_id']}")
        for key, label in (
            ("adr_refs", "ADR Refs"),
            ("chapter_refs", "Chapters"),
            ("overlay_refs", "Overlays"),
            ("test_refs", "Test Refs"),
            ("acceptance", "Acceptance"),
            ("test_strategy", "Test Strategy"),
            ("labels", "Labels"),
            ("owner", "Owner"),
            ("layer", "Layer"),
        ):
            val = src.get(key)
            if not val:
                continue
            text = "; ".join(str(v) for v in val) if isinstance(val, list) else str(val)
            details_parts.append(f"{label}: {text}")
        details = "\n".join(details_parts) if details_parts else ""
        ts = src.get("test_strategy")
        if isinstance(ts, list):
            test_strategy_str = "\n".join(str(x) for x in ts)
        elif isinstance(ts, str):
            test_strategy_str = ts
        else:
            test_strategy_str = ""
        dep_ids = _resolve_compiled_dependencies(_owner, src, rows_by_numeric, id_map, allocated, tid)
        generated_fields: dict[str, Any] = {
            "id": tid,
            "title": title,
            "description": description,
            "status": _owner.build_taskmaster_tasks.map_status(src.get("status")),
            "priority": _owner.build_taskmaster_tasks.map_priority(src.get("priority")),
            "dependencies": dep_ids,
        }
        if details:
            generated_fields["details"] = details
        if test_strategy_str:
            generated_fields["testStrategy"] = test_strategy_str

        if tid in existing_master_idx:
            idx = existing_master_idx[tid]
            tag_tasks[idx] = _owner.build_taskmaster_tasks.merge_master_fields(tag_tasks[idx], generated_fields)
        else:
            existing_master_idx[tid] = len(tag_tasks)
            tag_tasks.append(generated_fields)
    return master_doc


def _resolve_compiled_dependencies(_owner, src, rows_by_numeric, id_map, allocated, tid):
    dep_ids: list[int] = []
    for dep in _owner.build_taskmaster_tasks.get_dependencies(src):
        if type(dep) is int:
            _owner._require(
                dep in rows_by_numeric,
                "existing dependency taskmaster_id",
                dep,
                _owner.codec.ReasonCode.CONFLICT,
            )
            num_dep = dep
        elif type(dep) is str and dep in id_map:
            num_dep = id_map[dep]
        elif type(dep) is str and dep in allocated:
            num_dep = allocated[dep]["taskmaster_id"]
        elif type(dep) is str and dep.isascii() and dep.isdecimal() and int(dep) in rows_by_numeric:
            num_dep = int(dep)
        else:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                "resolvable dependency taskmaster_id, business_id, or candidate_key",
                dep,
            )
        if num_dep != tid and num_dep not in dep_ids:
            dep_ids.append(num_dep)
    return dep_ids


def _refresh_compiled_review_tiers(_owner, master_doc, updated_views, touched_tids):
    master_by_id = {
        r["id"]: r
        for r in master_doc["master"]["tasks"]
        if isinstance(r, dict) and isinstance(r.get("id"), int)
    }
    back_by_id = {
        r["taskmaster_id"]: r
        for r in updated_views["back"]
        if isinstance(r, dict) and isinstance(r.get("taskmaster_id"), int)
    }
    gameplay_by_id = {
        r["taskmaster_id"]: r
        for r in updated_views["gameplay"]
        if isinstance(r, dict) and isinstance(r.get("taskmaster_id"), int)
    }
    delivery_profile = _owner.os.getenv("DELIVERY_PROFILE", "fast-ship")
    for tid in sorted(touched_tids):
        t_obj = _owner.build_triplet(
            task_id=tid,
            master_by_id=master_by_id,
            back_by_id=back_by_id,
            gameplay_by_id=gameplay_by_id,
            tasks_json_path=Path(".taskmaster/tasks/tasks.json"),
            tasks_back_path=Path(".taskmaster/tasks/tasks_back.json"),
            tasks_gameplay_path=Path(".taskmaster/tasks/tasks_gameplay.json"),
        )
        tier = str(
            _owner.suggest_llm_review_tier_writeback(
                delivery_profile=delivery_profile,
                triplet=t_obj,
                mode="conservative",
            )["tier"]
        )
        for view_name in ("back", "gameplay"):
            for row in updated_views[view_name]:
                if isinstance(row, dict) and row.get("taskmaster_id") == tid:
                    row["semantic_review_tier"] = tier
