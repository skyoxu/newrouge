"""Generate and export legacy task views through the existing scope checks."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def build_taskmaster_tasks(m, args: argparse.Namespace) -> None:
    scope = m.load_scope(m.ROOT)
    frozen_ids = m.validate_master(m.ROOT, scope) if scope is not None else None
    # 1) 解析任务文件列表（源 SSoT）
    if not args.tasks_files:
        print("Error: --tasks-file is required (one or more).")
        raise SystemExit(1)

    task_files: List[Path] = []
    for p_str in args.tasks_files:
        p = Path(p_str)
        if not p.is_absolute():
            p = m.ROOT / p
        task_files.append(p)

    all_tasks = m.build_all_tasks(task_files)
    if not all_tasks:
        print("No tasks loaded from task files; aborting.")
        return

    # 2) 解析根任务 ID 集合
    root_ids: Set[str] = set()
    if args.ids:
        root_ids.update(args.ids)
    if args.ids_file:
        ids_path = Path(args.ids_file)
        if not ids_path.is_absolute():
            ids_path = m.ROOT / ids_path
        try:
            id_data = m.codec.strict_json_loads(ids_path.read_text(encoding="utf-8"))
            if isinstance(id_data, list):
                for x in id_data:
                    if isinstance(x, str) and x:
                        root_ids.add(x)
        except Exception as exc:  # noqa: BLE001
            print(f"Warning: failed to read ids-file {ids_path}: {exc}")
    if not root_ids:
        if args.allow_legacy_t2_default:
            root_ids = set(m.T2_ROOT_IDS)
        else:
            print("Error: explicit --ids or --ids-file is required for incremental export.")
            raise SystemExit(1)

    # 3) 计算依赖闭包
    t2_ids = m.compute_closure(all_tasks, root_ids)
    if not t2_ids:
        print("Closure is empty; nothing to export.")
        return


    sorted_ids = _ordered_export_ids(m, all_tasks, t2_ids, frozen_ids)
    root_obj, tag_tasks, used_ids = _load_export_target(m, args)
    id_map, export_units = _allocate_export_ids(m, sorted_ids, all_tasks, used_ids, frozen_ids)
    _update_rows(m, export_units, tag_tasks, id_map, frozen_ids)
    _finalize_export(m, args, root_obj, task_files, id_map, frozen_ids)


def _ordered_export_ids(m, all_tasks, t2_ids, frozen_ids):
    # Topologically sort T2 ids so that:
    # - Dependencies appear before dependents.
    # - NG-*/backbone tasks自然排在前面，GM-*/玩法任务排在其后。
    visited: Dict[str, bool] = {}
    ordered: List[str] = []

    def visit(tid: str) -> None:
        if tid in visited:
            return
        visited[tid] = True
        t = all_tasks.get(tid)
        if t:
            for dep in sorted(m.get_dependencies(t)):
                if dep in t2_ids:
                    visit(dep)
        ordered.append(tid)

    for tid in sorted(t2_ids):
        visit(tid)

    if frozen_ids is not None:
        # Dependency closure may include historical view-only rows. They are
        # not authorized to allocate new numeric Taskmaster identities.
        sorted_ids = [
            tid for tid in ordered
            if isinstance(all_tasks.get(tid, {}).get("taskmaster_id"), int)
            and all_tasks[tid]["taskmaster_id"] in frozen_ids
        ]
    else:
        sorted_ids = ordered
    return sorted_ids



def _load_export_target(m, args):
    # 4) 载入现有 Task Master tasks.json（若存在），并准备目标 Tag
    root_obj: Dict[str, Dict]
    if m.TASKMASTER_TASKS_FILE.exists():
        try:
            root_obj = m.codec.strict_json_loads(m.TASKMASTER_TASKS_FILE.read_text(encoding="utf-8"))
            if not isinstance(root_obj, dict):
                raise ValueError("existing tasks.json is not an object")
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"cannot load existing tasks.json: {exc}") from exc
    else:
        root_obj = {}

    tag = args.tag or "master"
    tag_obj = root_obj.get(tag)
    if not isinstance(tag_obj, dict):
        tag_obj = {}
        root_obj[tag] = tag_obj
    tag_tasks = tag_obj.get("tasks")
    if not isinstance(tag_tasks, list):
        tag_tasks = []
        tag_obj["tasks"] = tag_tasks

    # Collect already used numeric ids across all tags to avoid collisions.
    used_ids: Set[int] = set()
    for v in root_obj.values():
        if not isinstance(v, dict):
            continue
        tasks_list = v.get("tasks")
        if not isinstance(tasks_list, list):
            continue
        for t in tasks_list:
            tid_val = t.get("id")
            if isinstance(tid_val, int):
                used_ids.add(tid_val)
    return root_obj, tag_tasks, used_ids



def _allocate_export_ids(m, sorted_ids, all_tasks, used_ids, frozen_ids):
    # 5) 为字符串 ID 分配稳定的数字 ID（优先复用 taskmaster_id）
    id_map: Dict[str, int] = {}
    next_id = (max(used_ids) if used_ids else 0) + 1

    for tid in sorted_ids:
        src = all_tasks.get(tid)
        if not src:
            continue
        existing = src.get("taskmaster_id")
        num: int | None = None
        if isinstance(existing, int) and existing > 0:
            num = existing
            if num not in used_ids:
                used_ids.add(num)
        if num is None:
            # 分配新的全局唯一数字 ID
            while next_id in used_ids:
                next_id += 1
            num = next_id
            used_ids.add(num)
            next_id += 1
        id_map[tid] = num

    print("Tasks to export (string id -> numeric id):")
    for tid in sorted_ids:
        num = id_map.get(tid)
        print(f"  {tid} -> {num}")

    if frozen_ids is not None:
        unexpected = sorted(set(id_map.values()) - frozen_ids)
        if unexpected:
            raise ValueError(f"Frozen Chapter 3 scope rejects task IDs: {unexpected}")

    rows_by_numeric: Dict[int, List[Dict[str, Any]]] = {}
    tids_by_numeric: Dict[int, List[str]] = {}
    for tid in sorted_ids:
        src = all_tasks.get(tid)
        num = id_map.get(tid)
        if not src or num is None:
            continue
        rows_by_numeric.setdefault(num, []).append(src)
        tids_by_numeric.setdefault(num, []).append(tid)
    export_units: List[tuple[str, Dict[str, Any], int]] = []
    emitted_numeric: Set[int] = set()
    for tid in sorted_ids:
        num = id_map.get(tid)
        if num is None or num in emitted_numeric:
            continue
        emitted_numeric.add(num)
        merged_source = m.merge_numeric_view_group(rows_by_numeric[num], num)
        export_units.append((tid, merged_source, num))
    return id_map, export_units



def _update_rows(m, export_units, tag_tasks, id_map, frozen_ids):
    # 6) 构建/更新目标 Tag 下的 Task Master 任务列表
    existing_by_id: Dict[int, int] = {
        t["id"]: idx
        for idx, t in enumerate(tag_tasks)
        if isinstance(t, dict) and isinstance(t.get("id"), int)
    }

    for tid, src, num_id in export_units:
        generated_fields = _generated_fields(m, tid, src, num_id, id_map)
        existing_idx = existing_by_id.get(num_id)
        if existing_idx is not None:
            existing_task = tag_tasks[existing_idx]
            if not isinstance(existing_task, dict):
                raise ValueError(f"existing Taskmaster task {num_id} is not an object")
            if frozen_ids is not None:
                # Reconciliation links existing views to existing master IDs.
                # The master remains authoritative for all planning and lifecycle fields.
                continue
            # The view owns the mapped fields above. Master-native fields such as
            # subtasks and future extensions survive unless an explicit mapped field changes.
            tag_tasks[existing_idx] = m.merge_master_fields(existing_task, generated_fields)
        else:
            if frozen_ids is not None:
                raise ValueError(f"Frozen Chapter 3 scope rejects new master task {num_id}")
            existing_by_id[num_id] = len(tag_tasks)
            tag_tasks.append(generated_fields)


def _generated_fields(m, tid, src, num_id, id_map):
    title = src.get("title") or tid
    description = src.get("description") or ""

    # Build details as a markdown-like blob with meta info.
    details_parts: List[str] = []
    story_id = src.get("story_id")
    if story_id:
        details_parts.append(f"Story: {story_id}")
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
        if isinstance(val, list):
            text = "; ".join(str(v) for v in val)
        else:
            text = str(val)
        details_parts.append(f"{label}: {text}")
    details = "\n".join(details_parts) if details_parts else ""

    # Map test_strategy (list) to single string testStrategy if present.
    ts = src.get("test_strategy")
    if isinstance(ts, list):
        test_strategy_str = "\n".join(str(x) for x in ts)
    elif isinstance(ts, str):
        test_strategy_str = ts
    else:
        test_strategy_str = ""

    # Map dependencies to numeric ids (only within closure subset).
    dep_ids: List[int] = []
    for dep in m.get_dependencies(src):
        num_dep = id_map.get(dep)
        if num_dep is not None and num_dep != num_id and num_dep not in dep_ids:
            dep_ids.append(num_dep)

    generated_fields: Dict[str, Any] = {
        "id": num_id,
        "title": title,
        "description": description,
        "status": m.map_status(src.get("status")),
        "priority": m.map_priority(src.get("priority")),
        "dependencies": dep_ids,
    }
    if details:
        generated_fields["details"] = details
    if test_strategy_str:
        generated_fields["testStrategy"] = test_strategy_str
    return generated_fields



def _finalize_export(m, args, root_obj, task_files, id_map, frozen_ids):
    # Prepare every view before writing any of the three files.
    def mark_exported(file_path: Path) -> Any:
        if not file_path.exists():
            return None
        data = m.codec.strict_json_loads(file_path.read_text(encoding="utf-8"))
        if frozen_ids is not None:
            return data
        is_list = isinstance(data, list)
        tasks = data if is_list else data.get("tasks", [])
        for t in tasks:
            tid = t.get("id")
            if not tid:
                continue
            if tid in id_map:
                t["taskmaster_id"] = id_map[tid]
                t["taskmaster_exported"] = True
            else:
                # 仅在缺失时写入 False，避免覆盖之前的 True
                if "taskmaster_exported" not in t:
                    t["taskmaster_exported"] = False
        if is_list:
            new_data = tasks
        else:
            new_data = data
            new_data["tasks"] = tasks
        return new_data

    updates: list[tuple[Path, Any]] = [(m.TASKMASTER_TASKS_FILE, root_obj)]
    for src_file in task_files:
        marked = mark_exported(src_file)
        if marked is not None:
            updates.append((src_file, marked))
    current_scope = m.load_scope(m.ROOT)
    if current_scope is not None:
        current_ids = m.validate_master(m.ROOT, current_scope)
        if {row["id"] for row in root_obj[args.tag]["tasks"]} != current_ids:
            raise ValueError("Frozen Chapter 3 scope rejects changed task identities")
    m._atomic_write_many(updates)
    print(f"Wrote Task Master tasks file to: {m.TASKMASTER_TASKS_FILE}")
