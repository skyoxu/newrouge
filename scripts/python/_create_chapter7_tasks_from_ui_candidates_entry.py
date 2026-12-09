"""Create or update candidate records through the existing guarded entry point."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any


def create_tasks(
    m,
    *,
    repo_root: Path,
    dry_run: bool,
    tasks_json_path: Path,
    tasks_back_path: Path,
    tasks_gameplay_path: Path,
    ui_candidates_path: Path,
    overlay_root_path: Path,
    chapter7_profile_path: Path | None,
    repo_label: str,
    back_story_id: str,
    gameplay_story_id: str,
) -> tuple[int, dict[str, Any]]:
    if m.load_scope(repo_root) is not None:
        raise ValueError("Frozen task scope rejects Chapter 7 task creation")

    config, blocked = _prepare_inputs(
        m, repo_root, tasks_json_path, tasks_back_path, tasks_gameplay_path, ui_candidates_path,
        overlay_root_path, chapter7_profile_path, repo_label, back_story_id, gameplay_story_id,
    )
    if blocked is not None:
        return blocked
    candidates, data = _read_candidates(m, repo_root, config)
    created, existing, updated = _apply_candidates(m, data, candidates, config)
    return _publish_result(m, repo_root, config, data, candidates, created, existing, updated, dry_run)


def _prepare_inputs(
    m, repo_root, tasks_json_path, tasks_back_path, tasks_gameplay_path, ui_candidates_path,
    overlay_root_path, chapter7_profile_path, repo_label, back_story_id, gameplay_story_id,
):
    tasks_json_path = m._resolve_path(tasks_json_path)
    tasks_back_path = m._resolve_path(tasks_back_path)
    tasks_gameplay_path = m._resolve_path(tasks_gameplay_path)
    ui_candidates_path = m._resolve_path(ui_candidates_path)
    overlay_root_path = m._resolve_path(overlay_root_path)
    chapter7_profile_path = m._resolve_path(chapter7_profile_path) if chapter7_profile_path else None
    sidecar_path = ui_candidates_path if ui_candidates_path.is_absolute() else (repo_root / ui_candidates_path)
    overlay_root = m._resolve_overlay_dir(repo_root, overlay_root_path)
    overlay_refs = m._overlay_refs_from_root(repo_root, overlay_root)
    overlay_index = m._overlay_index_from_root(repo_root, overlay_root)
    profile = m.load_chapter7_profile(repo_root=repo_root, profile_path=chapter7_profile_path)
    creation = m.task_creation_config(profile)
    effective_repo_label = (repo_label or '').strip() or m._repo_label_from_tasks_json(tasks_json_path)
    effective_back_story_id = (back_story_id or '').strip()
    effective_gameplay_story_id = (gameplay_story_id or '').strip()
    if not effective_back_story_id or not effective_gameplay_story_id:
        inferred_back_story_id, inferred_gameplay_story_id = m.default_story_ids(profile, effective_repo_label)
        if not effective_back_story_id:
            effective_back_story_id = inferred_back_story_id
        if not effective_gameplay_story_id:
            effective_gameplay_story_id = inferred_gameplay_story_id
    if not sidecar_path.exists():
        payload = {
            "action": "create-chapter7-tasks-from-ui-candidates",
            "status": "fail",
            "reason": "missing_candidate_sidecar",
            "source": m._normalize_rel_path(ui_candidates_path),
        }
        return None, (1, payload)
    return SimpleNamespace(tasks_json_path=tasks_json_path, tasks_back_path=tasks_back_path, tasks_gameplay_path=tasks_gameplay_path, ui_candidates_path=ui_candidates_path, overlay_root_path=overlay_root_path, chapter7_profile_path=chapter7_profile_path, sidecar_path=sidecar_path, overlay_root=overlay_root, overlay_refs=overlay_refs, overlay_index=overlay_index, profile=profile, creation=creation, effective_repo_label=effective_repo_label, effective_back_story_id=effective_back_story_id, effective_gameplay_story_id=effective_gameplay_story_id), None



def _read_candidates(m, repo_root, config):
    sidecar = m._read_json(config.sidecar_path)
    candidates = sidecar.get("candidates", []) if isinstance(sidecar, dict) else []
    if not isinstance(candidates, list):
        raise ValueError("ui-gdd-flow.candidates.json candidates must be a list")

    resolved_tasks_json_path = config.tasks_json_path if config.tasks_json_path.is_absolute() else (repo_root / config.tasks_json_path)
    tasks_payload = m._read_json(resolved_tasks_json_path)
    master = tasks_payload.setdefault("master", {})
    master_tasks = master.setdefault("tasks", [])
    if not isinstance(master_tasks, list):
        raise ValueError("tasks.json master.tasks must be a list")

    back_tasks = m._load_view_tasks(repo_root, config.tasks_back_path)
    gameplay_tasks = m._load_view_tasks(repo_root, config.tasks_gameplay_path)
    existing_by_candidate = m._existing_chapter7_task_ids(master_tasks)
    return candidates, SimpleNamespace(resolved_tasks_json_path=resolved_tasks_json_path, tasks_payload=tasks_payload, master_tasks=master_tasks, back_tasks=back_tasks, gameplay_tasks=gameplay_tasks, existing_by_candidate=existing_by_candidate)



def _apply_candidates(m, data, candidates, config):
    next_id = m._max_master_id(data.master_tasks) + 1
    created_task_ids = []
    existing_task_ids = []
    updated_task_ids = []

    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        screen_group = str(candidate.get("screen_group") or "").strip()
        if not screen_group:
            continue
        existing_id = data.existing_by_candidate.get(screen_group)
        if existing_id is not None:
            existing_task_ids.append(existing_id)
            _edit_candidate(m, existing_id, candidate, config, data)
            updated_task_ids.append(existing_id)
            continue
        task_id = next_id
        next_id += 1
        _append_candidate(m, task_id, candidate, config, data)
        created_task_ids.append(task_id)
        data.existing_by_candidate[screen_group] = task_id
    return created_task_ids, existing_task_ids, updated_task_ids


def _edit_candidate(m, existing_id, candidate, config, data):
    master_task = m._master_task(existing_id, candidate, ui_candidates_path=config.ui_candidates_path, overlay_index=config.overlay_index, profile=config.profile)
    master_task["adrRefs"] = list(config.creation.get("adr_refs") or [])
    master_task["archRefs"] = list(config.creation.get("chapter_refs") or [])
    master_task["priority"] = m.priority_for_bucket(config.profile, str(candidate.get("bucket") or "ui"))
    m._replace_task_by_id(data.master_tasks, existing_id, master_task)
    m._replace_view_task_by_taskmaster_id(
        data.back_tasks,
        existing_id,
        m._view_task(
            prefix="NG",
            task_id=existing_id,
            candidate=candidate,
            owner=m.owner_for_prefix(config.profile, "NG"),
            story_id=config.effective_back_story_id,
            source_label=m.source_label_for_prefix(config.profile, "NG"),
            repo_label=config.effective_repo_label,
            overlay_refs=config.overlay_refs,
            ui_candidates_path=config.ui_candidates_path,
            profile=config.profile,
        ),
    )
    m._replace_view_task_by_taskmaster_id(
        data.gameplay_tasks,
        existing_id,
        m._view_task(
            prefix="GM",
            task_id=existing_id,
            candidate=candidate,
            owner=m.owner_for_prefix(config.profile, "GM"),
            story_id=config.effective_gameplay_story_id,
            source_label=m.source_label_for_prefix(config.profile, "GM"),
            repo_label=config.effective_repo_label,
            overlay_refs=config.overlay_refs,
            ui_candidates_path=config.ui_candidates_path,
            profile=config.profile,
        ),
    )



def _append_candidate(m, task_id, candidate, config, data):
    master_task = m._master_task(task_id, candidate, ui_candidates_path=config.ui_candidates_path, overlay_index=config.overlay_index, profile=config.profile)
    master_task["adrRefs"] = list(config.creation.get("adr_refs") or [])
    master_task["archRefs"] = list(config.creation.get("chapter_refs") or [])
    master_task["priority"] = m.priority_for_bucket(config.profile, str(candidate.get("bucket") or "ui"))
    data.master_tasks.append(master_task)
    data.back_tasks.append(
        m._view_task(
            prefix="NG",
            task_id=task_id,
            candidate=candidate,
            owner=m.owner_for_prefix(config.profile, "NG"),
            story_id=config.effective_back_story_id,
            source_label=m.source_label_for_prefix(config.profile, "NG"),
            repo_label=config.effective_repo_label,
            overlay_refs=config.overlay_refs,
            ui_candidates_path=config.ui_candidates_path,
            profile=config.profile,
        )
    )
    data.gameplay_tasks.append(
        m._view_task(
            prefix="GM",
            task_id=task_id,
            candidate=candidate,
            owner=m.owner_for_prefix(config.profile, "GM"),
            story_id=config.effective_gameplay_story_id,
            source_label=m.source_label_for_prefix(config.profile, "GM"),
            repo_label=config.effective_repo_label,
            overlay_refs=config.overlay_refs,
            ui_candidates_path=config.ui_candidates_path,
            profile=config.profile,
        )
    )



def _publish_result(
    m, repo_root, config, data, candidates, created_task_ids, existing_task_ids, updated_task_ids, dry_run,
):
    payload = {
        "ts": m.dt.datetime.now(m.dt.timezone.utc).isoformat(),
        "action": "create-chapter7-tasks-from-ui-candidates",
        "status": "ok",
        "source": m._normalize_rel_path(config.ui_candidates_path),
        "dry_run": dry_run,
        "candidate_count": len(candidates),
        "created_count": len(created_task_ids),
        "created_task_ids": created_task_ids,
        "existing_task_ids": existing_task_ids,
        "updated_count": len(updated_task_ids),
        "updated_task_ids": updated_task_ids,
        "tasks_json": m._normalize_rel_path(config.tasks_json_path),
        "tasks_back": m._normalize_rel_path(config.tasks_back_path),
        "tasks_gameplay": m._normalize_rel_path(config.tasks_gameplay_path),
        "overlay_root": m._normalize_rel_path(config.overlay_root_path),
        "resolved_overlay_root": m._normalize_rel_path(config.overlay_root),
        "chapter7_profile_path": config.profile.get("_loaded_profile_path") or "",
        "repo_label": config.effective_repo_label,
        "back_story_id": config.effective_back_story_id,
        "gameplay_story_id": config.effective_gameplay_story_id,
    }
    if not dry_run:
        m._guard_task_publication(repo_root, updated_task_ids + created_task_ids)
        if m.load_scope(repo_root) is not None:
            raise ValueError("Frozen task scope rejects Chapter 7 task creation")
        m._write_json(data.resolved_tasks_json_path, data.tasks_payload)
        m._write_json(config.tasks_back_path if config.tasks_back_path.is_absolute() else (repo_root / config.tasks_back_path), data.back_tasks)
        m._write_json(config.tasks_gameplay_path if config.tasks_gameplay_path.is_absolute() else (repo_root / config.tasks_gameplay_path), data.gameplay_tasks)
    return 0, payload
