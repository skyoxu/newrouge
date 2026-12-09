#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
from typing import Any

from chapter3_task_scope import load_scope

import _create_chapter7_tasks_from_ui_candidates_inputs as _inputs
import _create_chapter7_tasks_from_ui_candidates_records as _records
import _create_chapter7_tasks_from_ui_candidates_entry as _entry
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_codec as codec

_M = _LiveModuleProxy()
_M.bind(globals())

from _chapter7_profile import (
    default_story_ids,
    layer_for_bucket,
    load_chapter7_profile,
    owner_for_prefix,
    priority_for_bucket,
    source_label_for_prefix,
    task_creation_config,
    view_id_for_prefix,
    view_priority_for_bucket,
)


TASKS_JSON = Path(".taskmaster/tasks/tasks.json")
TASKS_BACK = Path(".taskmaster/tasks/tasks_back.json")
TASKS_GAMEPLAY = Path(".taskmaster/tasks/tasks_gameplay.json")
UI_CANDIDATES = Path("docs/gdd/ui-gdd-flow.candidates.json")
DEFAULT_OVERLAY_ROOT = Path("docs/architecture/overlays")
DEFAULT_CHAPTER7_PROFILE_PATH = Path("docs/workflows/chapter7-profile.json")
DEFAULT_STORY_ID_BACK = ""
DEFAULT_STORY_ID_GAMEPLAY = ""
DEFAULT_REPO_LABEL = ""


def _resolve_path(value: str | Path) -> Path:
    return _inputs._resolve_path(_M, value)


def _normalize_rel_path(path: Path) -> str:
    return _inputs._normalize_rel_path(_M, path)


def _resolve_repo_path(repo_root: Path, value: Path) -> Path:
    return _inputs._resolve_repo_path(_M, repo_root, value)


def _repo_relative_path(repo_root: Path, path: Path) -> str:
    return _inputs._repo_relative_path(_M, repo_root, path)


def _resolve_overlay_dir(repo_root: Path, overlay_root: Path) -> Path:
    return _inputs._resolve_overlay_dir(_M, repo_root, overlay_root)


def _overlay_refs_from_root(repo_root: Path, overlay_root: Path) -> list[str]:
    return _inputs._overlay_refs_from_root(_M, repo_root, overlay_root)


def _overlay_index_from_root(repo_root: Path, overlay_root: Path) -> str:
    return _inputs._overlay_index_from_root(_M, repo_root, overlay_root)


def _repo_label_from_tasks_json(tasks_json_path: Path) -> str:
    return _inputs._repo_label_from_tasks_json(_M, tasks_json_path)


def _today() -> str:
    return _inputs._today(_M)


def _read_json(path: Path) -> Any:
    return _inputs._read_json(_M, path)


def _write_json(path: Path, payload: Any) -> None:
    return _inputs._write_json(_M, path, payload)


def _load_master_tasks(repo_root: Path, tasks_json_path: Path) -> list[dict[str, Any]]:
    return _inputs._load_master_tasks(_M, repo_root, tasks_json_path)


def _load_view_tasks(repo_root: Path, rel: Path) -> list[dict[str, Any]]:
    return _inputs._load_view_tasks(_M, repo_root, rel)


def _max_master_id(master_tasks: list[dict[str, Any]]) -> int:
    return _inputs._max_master_id(_M, master_tasks)


def _existing_chapter7_task_ids(master_tasks: list[dict[str, Any]]) -> dict[str, int]:
    return _inputs._existing_chapter7_task_ids(_M, master_tasks)


def _priority_for_bucket(bucket: str) -> str:
    return _inputs._priority_for_bucket(_M, bucket)


def _view_priority(master_priority: str) -> str:
    return _inputs._view_priority(_M, master_priority)


def _layer_for_bucket(bucket: str) -> str:
    return _inputs._layer_for_bucket(_M, bucket)


def _merge_refs(values: list[Any]) -> list[str]:
    return _records._merge_refs(_M, values)


def _acceptance(candidate: dict[str, Any], test_refs: list[str]) -> list[str]:
    return _records._acceptance(_M, candidate, test_refs)


def _master_task(task_id: int, candidate: dict[str, Any], *, ui_candidates_path: Path, overlay_index: str, profile: dict[str, Any]) -> dict[str, Any]:
    return _records._master_task(
        _M, task_id, candidate, ui_candidates_path=ui_candidates_path, overlay_index=overlay_index, profile=profile,
    )


def _view_task(*, prefix: str, task_id: int, candidate: dict[str, Any], owner: str, story_id: str, source_label: str, repo_label: str, overlay_refs: list[str], ui_candidates_path: Path, profile: dict[str, Any]) -> dict[str, Any]:
    return _records._view_task(
        _M, prefix=prefix, task_id=task_id, candidate=candidate, owner=owner, story_id=story_id, source_label=source_label, repo_label=repo_label, overlay_refs=overlay_refs, ui_candidates_path=ui_candidates_path, profile=profile,
    )


def _replace_task_by_id(tasks: list[dict[str, Any]], task_id: int, replacement: dict[str, Any]) -> bool:
    return _records._replace_task_by_id(_M, tasks, task_id, replacement)


def _replace_view_task_by_taskmaster_id(
    tasks: list[dict[str, Any]],
    task_id: int,
    replacement: dict[str, Any],
) -> bool:
    return _records._replace_view_task_by_taskmaster_id(_M, tasks, task_id, replacement)


def create_tasks(
    *,
    repo_root: Path,
    dry_run: bool = False,
    tasks_json_path: Path = TASKS_JSON,
    tasks_back_path: Path = TASKS_BACK,
    tasks_gameplay_path: Path = TASKS_GAMEPLAY,
    ui_candidates_path: Path = UI_CANDIDATES,
    overlay_root_path: Path = DEFAULT_OVERLAY_ROOT,
    chapter7_profile_path: Path | None = None,
    repo_label: str = DEFAULT_REPO_LABEL,
    back_story_id: str = DEFAULT_STORY_ID_BACK,
    gameplay_story_id: str = DEFAULT_STORY_ID_GAMEPLAY,
) -> tuple[int, dict[str, Any]]:
    return _entry.create_tasks(
        _M, repo_root=repo_root, dry_run=dry_run, tasks_json_path=tasks_json_path, tasks_back_path=tasks_back_path, tasks_gameplay_path=tasks_gameplay_path, ui_candidates_path=ui_candidates_path, overlay_root_path=overlay_root_path, chapter7_profile_path=chapter7_profile_path, repo_label=repo_label, back_story_id=back_story_id, gameplay_story_id=gameplay_story_id,
    )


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


def _guard_active_b_route_direct_write(repo_root: Path, target_task_ids: list[int] | None = None) -> None:
    """Fail-closed guard blocking direct Chapter 7 triplet creation when B-route governance is active."""
    if not _has_active_b_route_presence(repo_root):
        return
    import sys as _sys

    scripts_py = str(Path(__file__).resolve().parent)
    if scripts_py not in _sys.path:
        _sys.path.insert(0, scripts_py)
    try:
        import _b_route_chapter6_gate as _ch6_gate
        import _b_route_task_resolver as _task_resolver
    except ImportError as exc:
        raise ValueError(
            f"Active B-route governance blocks direct Chapter 7 task creation on {repo_root}; "
            f"use dev_cli.py b-route-chapter7-slice and b-route-task-compile ({exc})"
        ) from exc
    for tid in target_task_ids or []:
        res = _task_resolver.resolve_task_origin(repo_root, tid, operation="implement")
        if res.get("route") in {"B", "blocked"}:
            raise ValueError(
                f"Active B-route governance blocks direct Chapter 7 task mutation for Task {tid} "
                f"(route={res.get('route')}); use dev_cli.py b-route-chapter7-slice and b-route-task-compile"
            )
    presence = _ch6_gate.detect_b_route_presence(repo_root)
    if presence.get("b_route_present") or _has_active_b_route_presence(repo_root):
        raise ValueError(
            "Active B-route governance blocks direct Chapter 7 task creation; "
            "use dev_cli.py b-route-chapter7-slice and b-route-task-compile"
        )



def _guard_task_publication(repo_root: Path, task_ids: list[int]) -> None:
    _guard_active_b_route_direct_write(repo_root, task_ids)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create Taskmaster triplet tasks from Chapter 7 UI GDD candidates.")
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--tasks-json-path", default=str(TASKS_JSON))
    parser.add_argument("--tasks-back-path", default=str(TASKS_BACK))
    parser.add_argument("--tasks-gameplay-path", default=str(TASKS_GAMEPLAY))
    parser.add_argument("--ui-candidates-path", default=str(UI_CANDIDATES))
    parser.add_argument("--overlay-root-path", default=str(DEFAULT_OVERLAY_ROOT))
    parser.add_argument("--chapter7-profile-path", default="")
    parser.add_argument("--repo-label", default="")
    parser.add_argument("--back-story-id", default="")
    parser.add_argument("--gameplay-story-id", default="")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--out-json", default="")
    args = parser.parse_args(argv)

    repo_root = Path(args.repo_root).resolve()
    rc, payload = create_tasks(
        repo_root=repo_root,
        dry_run=bool(args.dry_run),
        tasks_json_path=Path(args.tasks_json_path),
        tasks_back_path=Path(args.tasks_back_path),
        tasks_gameplay_path=Path(args.tasks_gameplay_path),
        ui_candidates_path=Path(args.ui_candidates_path),
        overlay_root_path=Path(args.overlay_root_path),
        chapter7_profile_path=Path(args.chapter7_profile_path) if args.chapter7_profile_path else None,
        repo_label=args.repo_label,
        back_story_id=args.back_story_id,
        gameplay_story_id=args.gameplay_story_id,
    )
    out = Path(args.out_json) if args.out_json else (
        repo_root / "logs" / "ci" / _today() / "chapter7-ui-task-creation" / "summary.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(
        "CHAPTER7_CREATE_TASKS "
        f"status={payload['status']} created={payload.get('created_count', 0)} out={str(out).replace('\\\\', '/')}"
    )
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
