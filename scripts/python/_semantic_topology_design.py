"""Attach read-only topology traces to scene design."""

from __future__ import annotations

from typing import Any


def attach_scene_design_trace(m, scene_graph: dict[str, Any], topology: dict[str, Any], task_details: list[dict[str, Any]]) -> None:
    traces: dict[str, dict[str, Any]] = {}
    task_trace = topology.get("task_trace", {}) if topology.get("available") else {}
    for detail in task_details:
        task = detail.get("task") if isinstance(detail.get("task"), dict) else {}
        task_id = str(task.get("id")) if task.get("id") is not None else None
        if not task_id:
            continue
        godot = detail.get("godot") if isinstance(detail.get("godot"), dict) else {}
        level = godot.get("status", "unmapped")
        scenes = godot.get("scenes", [])
        for scene in scenes if isinstance(scenes, list) else []:
            path = scene.get("scene") if isinstance(scene, dict) else scene
            if not isinstance(path, str) or not path:
                continue
            entry = traces.setdefault(path, {
                "tasks": [], "capabilities": set(), "requirements": set(),
                "source_blocks": set(), "evidence_levels": set(),
            })
            entry["tasks"].append({
                "task_id": task_id, "title": task.get("title"),
                "status": task.get("status")
            })
            entry["evidence_levels"].add(str(level))
            trace = task_trace.get(task_id, {})
            entry["capabilities"].update(trace.get("capabilities", []))
            entry["requirements"].update(trace.get("requirements", []))
            entry["source_blocks"].update(trace.get("source_blocks", []))
    scene_graph["design_trace"] = {
        path: {
            "tasks": value["tasks"],
            "capabilities": sorted(value["capabilities"]),
            "requirements": sorted(value["requirements"]),
            "source_blocks": sorted(value["source_blocks"]),
            "evidence_levels": sorted(value["evidence_levels"]),
            "semantic_claim": "navigation_only",
        }
        for path, value in traces.items()
    }
    scene_graph["topology_identity"] = topology.get("identity")
