#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Build Task Master compatible .taskmaster/tasks/tasks.json from NG/GM task files.

This script:
- Reads .taskmaster/tasks/tasks_back.json and tasks_gameplay.json (SSoT for NG/GM)
  by default, or任意指定的任务文件（见参数）。
- 根据给定的任务 ID 集合（或默认的 T2 根任务）计算依赖闭包，并将这些任务映射到
  Task Master schema 下指定的 Tag（默认 master），采用数字 ID 与数字依赖。
- 追加写入 .taskmaster/tasks/tasks.json（不会覆盖其他 Tag），并在源任务文件上标记：
  - taskmaster_id: 数字 ID（Task Master 使用）
  - taskmaster_exported: 是否已映射到 Task Master

Constraints are enforced by this script and the generated Task Master schema:
- Root object must be { "<tag>": { "tasks": [...] }, ... }
- id: number
- dependencies: number[]
- status: one of "pending" | "in-progress" | "done" | "deferred" | "cancelled" | "blocked"
- priority: "high" | "medium" | "low"
- testStrategy: string

Usage (from repo root on Windows):

    # 从指定任务文件中选择给定 ID（及其依赖）映射到指定 Tag（自动追加）
    py -3 scripts/python/build_taskmaster_tasks.py `
        --tasks-file .taskmaster/tasks/tasks_back.json `
        --ids NG-0001 NG-0020 `
        --tag master

    # 或使用 JSON 文件提供 ID 数组：
    # ids.json 内容示例：["NG-0001","NG-0020","GM-0101"]
    py -3 scripts/python/build_taskmaster_tasks.py `
        --tasks-file .taskmaster/tasks/tasks_back.json `
        --ids-file .taskmaster/tasks/ids.json `
        --tag feature-t2
"""

from __future__ import annotations

import json
import argparse
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Set

from chapter3_task_scope import load_scope, validate_master

import _build_taskmaster_tasks_views as _views
import _build_taskmaster_tasks_entry as _entry
import _build_taskmaster_tasks_storage as _storage
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_codec as codec

_M = _LiveModuleProxy()
_M.bind(globals())


ROOT = Path(__file__).resolve().parents[2]

TASKS_DIR = ROOT / ".taskmaster" / "tasks"
TASKS_BACK_FILE = TASKS_DIR / "tasks_back.json"
TASKS_GAMEPLAY_FILE = TASKS_DIR / "tasks_gameplay.json"
TASKS_LONGTERM_FILE = TASKS_DIR / "tasks_longterm.json"
TASKMASTER_TASKS_FILE = TASKS_DIR / "tasks.json"

# Seed tasks considered as "T2 scene" roots; their dependency closure will be exported
# when no explicit --ids/--ids-file are provided.
T2_ROOT_IDS: Set[str] = {
    "NG-0020",
    "NG-0021",
    "GM-0101",
    "GM-0103",
}


def load_tasks(task_file: Path) -> List[Dict]:
    return _views.load_tasks(_M, task_file)


def _merge_view_task(existing: Dict[str, Any], incoming: Dict[str, Any], tid: str, *, numeric_group: bool = False) -> Dict[str, Any]:
    return _views._merge_view_task(_M, existing, incoming, tid, numeric_group=numeric_group)


def build_all_tasks(task_files: List[Path]) -> Dict[str, Dict]:
    """Load tasks from views and merge shared string ids without last-writer-wins."""
    return _views.build_all_tasks(_M, task_files)


def get_dependencies(t: Dict) -> List[str]:
    return _views.get_dependencies(_M, t)


def compute_closure(all_tasks: Dict[str, Dict], root_ids: Set[str]) -> Set[str]:
    """Compute dependency closure starting from root_ids."""
    return _views.compute_closure(_M, all_tasks, root_ids)


def map_status(status: str | None) -> str:
    return _views.map_status(_M, status)


def map_priority(priority: str | None) -> str:
    return _views.map_priority(_M, priority)


def merge_master_fields(existing_task: Dict[str, Any], generated_fields: Dict[str, Any]) -> Dict[str, Any]:
    """Update only view-owned Taskmaster fields while preserving master-native extensions."""
    return _views.merge_master_fields(_M, existing_task, generated_fields)

def merge_numeric_view_group(rows: List[Dict[str, Any]], num_id: int) -> Dict[str, Any]:
    """Merge distinct view rows that intentionally map to one Taskmaster id."""
    return _views.merge_numeric_view_group(_M, rows, num_id)


def _has_active_b_route_presence(repo_root: Path) -> bool:
    for rel in (
        "docs/planning/b-route/catalog.v1.json",
        "docs/planning/b-route/policy.v1.json",
        "docs/planning/b-route/task-origins.v1.json",
        "docs/planning/b-route/origins/origins.json",
    ):
        if (repo_root / rel).exists():
            return True
    ops_dir = repo_root / "logs/ci/b-route-operations"
    if ops_dir.is_dir():
        for item in ops_dir.rglob("*.json"):
            if not item.name.endswith(".lock.json"):
                return True
    return False


def _guard_active_b_route_direct_write(repo_root: Path) -> None:
    """Fail-closed guard blocking direct un-governed tasks.json rebuilds when B-route governance is active."""
    if not _has_active_b_route_presence(repo_root):
        return
    import sys as _sys

    scripts_py = str(Path(__file__).resolve().parent)
    if scripts_py not in _sys.path:
        _sys.path.insert(0, scripts_py)
    try:
        import _b_route_chapter6_gate as _ch6_gate
    except ImportError as exc:
        raise SystemExit(
            f"active B-route governance detected on {repo_root}; direct build_taskmaster_tasks write is blocked "
            f"(use dev_cli.py b-route-task-compile; helper import failed: {exc})"
        ) from exc
    presence = _ch6_gate.detect_b_route_presence(repo_root)
    if presence.get("b_route_present") or _has_active_b_route_presence(repo_root):
        raise SystemExit(
            "active B-route governance blocks direct build_taskmaster_tasks write; "
            "use dev_cli.py b-route-task-compile"
        )


def build_taskmaster_tasks(args: argparse.Namespace) -> None:
    _guard_active_b_route_direct_write(ROOT)
    return _entry.build_taskmaster_tasks(_M, args)


def _atomic_write_many(updates: list[tuple[Path, Any]]) -> None:
    return _storage._atomic_write_many(_M, updates)

def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Build or update Task Master-compatible tasks.json from NG/GM tasks, "
            "optionally for a specific tag and task id set."
        )
    )
    parser.add_argument(
        "--tag",
        default="master",
        help="Task Master tag name to update (default: master).",
    )
    parser.add_argument(
        "--tasks-file",
        dest="tasks_files",
        action="append",
        help="Source tasks json file (e.g. .taskmaster/tasks/tasks_back.json). "
             "Can be given multiple times; defaults to tasks_back/gameplay/longterm.",
    )
    parser.add_argument(
        "--ids",
        nargs="+",
        help="Task ids (e.g. NG-0020 GM-0101) to export (closure of dependencies will be included).",
    )
    parser.add_argument(
        "--ids-file",
        help="JSON file containing an array of task ids (strings) to export.",
    )
    parser.add_argument(
        "--allow-legacy-t2-default",
        action="store_true",
        help="Use the historical T2 root set when no explicit ids are supplied. Not for Chapter 3 incremental export.",
    )
    args = parser.parse_args()
    build_taskmaster_tasks(args)


if __name__ == "__main__":
    main()
