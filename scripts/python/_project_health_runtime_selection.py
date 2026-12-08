"""Resolve live gameplay tasks, revisions and source evidence."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _references(m, value, sources: dict[str, str]) -> list[str]:
    text = m.json.dumps(value, ensure_ascii=False)
    refs = m.re.findall(r"Tests\.Godot/[A-Za-z0-9_./-]+", text.replace("\\\\", "/"))
    refs = [ref.rstrip(".,;/") for ref in refs]
    refs = [ref for ref in refs if '..' not in Path(ref).parts and
            (ref in sources or any(path.startswith(ref.rstrip('/') + '/') for path in sources))]
    return list(dict.fromkeys(refs))


def _task_id(m, value) -> str:
    text = str(value)
    if not m.re.fullmatch(r"[1-9][0-9]*", text):
        raise ValueError("taskmaster_id must be a canonical positive numeric id")
    return text


def _collect_live_godot_sources(m, root: Path) -> dict[str, str]:
    godot_dir = root / "Tests.Godot"
    if not m.os.path.lexists(godot_dir):
        return {}
    try:
        m._inventory.no_reparse(godot_dir)
        if not godot_dir.is_dir():
            return {}
    except (m._codec.CodecError, OSError, ValueError) as exc:
        raise m.RuntimeGateBlockedError(
            {
                "ok": False,
                "admitted": False,
                "route": "blocked",
                "reason_code": m._codec.ReasonCode.UNSAFE_PATH.value,
                "public_reason_code": m._codec.ReasonCode.UNSAFE_PATH.value,
                "reason": f"unsafe_tests_godot_dir:{exc}",
                "blocked_by": "b_route_chapter6_gate",
                "return_stage": "5",
                "runtime_verified": False,
                "default_b_enabled": False,
            }
        ) from exc
    out: dict[str, str] = {}
    stack = [godot_dir]
    while stack:
        cur = stack.pop()
        for entry in sorted(cur.iterdir()):
            m._inventory.no_reparse(entry)
            if entry.is_dir():
                if entry.name not in {".godot", "reports"}:
                    stack.append(entry)
            elif entry.is_file():
                out[entry.relative_to(root).as_posix()] = ""
    return out


def _safe_live_json(m, root: Path, rel: str) -> Any:
    try:
        target = m._inventory.safe_input(root, rel, allow_logs=False)
    except (m._codec.CodecError, OSError, ValueError) as exc:
        raise m.RuntimeGateBlockedError(
            {
                "ok": False,
                "admitted": False,
                "route": "blocked",
                "reason_code": m._codec.ReasonCode.UNSAFE_PATH.value,
                "public_reason_code": m._codec.ReasonCode.UNSAFE_PATH.value,
                "reason": f"unsafe_live_authority_path:{rel}",
                "blocked_by": "b_route_chapter6_gate",
                "return_stage": "3C",
                "resume_ref": rel,
                "runtime_verified": False,
                "default_b_enabled": False,
            }
        ) from exc
    if not target.is_file():
        return None
    try:
        return m._codec.strict_json_loads(target.read_bytes())
    except m._codec.CodecError as err:
        d = err.diagnostic.to_dict()
        raise m.RuntimeGateBlockedError(
            {
                "ok": False,
                "admitted": False,
                "route": "blocked",
                "reason_code": d["reason_code"],
                "public_reason_code": d["reason_code"],
                "reason": f"invalid_live_authority_json:{rel}",
                "blocked_by": "b_route_chapter6_gate",
                "return_stage": "3C",
                "resume_ref": rel,
                "diagnostics": [d],
                "runtime_verified": False,
                "default_b_enabled": False,
            }
        ) from err


def _discover_live_all_gameplay_gate_ids(m, root: Path) -> list[str] | None:
    """Discover live gameplay + B/blocked origin task IDs from disk BEFORE reading latest.json."""
    presence = m._ch6_gate.detect_b_route_presence(root, None)
    gp_doc = m._safe_live_json(root, ".taskmaster/tasks/tasks_gameplay.json")
    master_doc = m._safe_live_json(root, ".taskmaster/tasks/tasks.json")
    origins_doc = m._safe_live_json(root, "docs/planning/b-route/task-origins.v1.json")
    if gp_doc is None and master_doc is None and origins_doc is None and not presence.get("should_enforce_gate"):
        return None
    discovered: set[str] = set()
    master_ids: set[str] = set()
    if isinstance(master_doc, dict) and isinstance(master_doc.get("master"), dict):
        for mrow in master_doc["master"].get("tasks") or []:
            if isinstance(mrow, dict) and mrow.get("id") is not None:
                try:
                    master_ids.add(m._task_id(mrow["id"]))
                except ValueError:
                    continue
    if isinstance(gp_doc, list):
        for grow in gp_doc:
            if not isinstance(grow, dict) or grow.get("taskmaster_id") is None:
                continue
            tid = m._task_id(grow.get("taskmaster_id"))
            if not master_ids or tid in master_ids:
                discovered.add(tid)
    if isinstance(origins_doc, dict) and isinstance(origins_doc.get("tasks"), list):
        for orow in origins_doc["tasks"]:
            if not isinstance(orow, dict) or orow.get("task_id") is None:
                continue
            tid = m._task_id(orow.get("task_id"))
            orig = orow.get("origin")
            if orig is not None and str(orig).strip() not in {"B", "A", "b_route", "compiled"}:
                discovered.add(tid)
            elif not discovered and (orig is None or str(orig).strip() != "A"):
                discovered.add(tid)
    return sorted(discovered, key=int)


def _gameplay_tasks(m, root: Path, state: dict | None, include_all: bool) -> list[dict]:
    presence = m._ch6_gate.detect_b_route_presence(root, None)
    live_gp = m._safe_live_json(root, ".taskmaster/tasks/tasks_gameplay.json")
    live_master = m._safe_live_json(root, ".taskmaster/tasks/tasks.json")
    use_live = (live_gp is not None and live_master is not None) or bool(presence.get("has_b_traces"))
    if use_live:
        if not isinstance(live_gp, list) or not isinstance(live_master, dict):
            raise m.RuntimeGateBlockedError(
                {
                    "ok": False,
                    "admitted": False,
                    "route": "blocked",
                    "reason_code": m._codec.ReasonCode.FILE_NOT_FOUND.value,
                    "public_reason_code": m._codec.ReasonCode.FILE_NOT_FOUND.value,
                    "reason": "live_taskmaster_triplet_missing_or_invalid",
                    "blocked_by": "b_route_chapter6_gate",
                    "return_stage": "3C",
                    "resume_ref": ".taskmaster/tasks/tasks_gameplay.json",
                    "runtime_verified": False,
                    "default_b_enabled": False,
                }
            )
        rows = live_gp
        live_sources = m._collect_live_godot_sources(root)
        scan_static = {
            m._task_id(item["task"]["id"]): item.get("godot", {})
            for item in (state or {}).get("tasks", [])
            if isinstance(item, dict) and isinstance(item.get("task"), dict) and item["task"].get("id") is not None
        }
        static_by_id: dict[str, dict] = {}
        for mrow in (live_master.get("master") or {}).get("tasks") or []:
            if isinstance(mrow, dict) and mrow.get("id") is not None:
                mtid = m._task_id(mrow["id"])
                static_by_id[mtid] = scan_static.get(mtid, {})
        sources_for_refs = live_sources
    else:
        if state is None:
            latest = m.base_dir(root) / "latest.json"
            if not latest.exists():
                raise ValueError("A successful local source scan is required before runtime verification")
            state = m.read_json(latest)
        source = state.get("sources", {}).get(".taskmaster/tasks/tasks_gameplay.json")
        if not isinstance(source, str):
            raise ValueError("The selected scan does not contain tasks_gameplay.json")
        rows = m.codec.strict_json_loads(source)
        static_by_id = {m._task_id(item["task"]["id"]): item.get("godot", {}) for item in state.get("tasks", [])}
        sources_for_refs = state.get("sources", {})

    result, seen = [], set()
    for row in rows:
        task_id = m._task_id(row.get("taskmaster_id", ""))
        if task_id not in static_by_id:
            continue
        if task_id in seen:
            continue
        seen.add(task_id)
        refs = m._references({"test_refs": row.get("test_refs", []),
                            "acceptance_criteria": row.get("acceptance_criteria", []),
                            "test_strategy": row.get("testStrategy", row.get("test_strategy", []))},
                           sources_for_refs)
        static = static_by_id.get(task_id, {})
        explicit_runtime = "gdunit" in m.json.dumps(row, ensure_ascii=False).casefold()
        reviewed_mapping = bool(static.get("scenes"))
        if include_all or refs or explicit_runtime or reviewed_mapping:
            result.append({**row, "taskmaster_id": task_id,
                           "runtime_test_refs": refs, "static_godot": static})
    return result
