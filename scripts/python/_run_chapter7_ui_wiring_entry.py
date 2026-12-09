"""Prepare the Chapter 7 wiring request and choose the governed route."""

from __future__ import annotations

import _run_chapter7_ui_wiring_governed as _governed
import _run_chapter7_ui_wiring_legacy as _legacy
from pathlib import Path
from typing import Any
from types import SimpleNamespace


def _input_contract(m, run):
    return {
        'repo_root': str(run.repo_root.resolve()).replace('\\', '/'),
        'tasks_json_path': m._contract_path(run.repo_root, run.tasks_json_path),
        'tasks_back_path': m._contract_path(run.repo_root, run.tasks_back_path),
        'tasks_gameplay_path': m._contract_path(run.repo_root, run.tasks_gameplay_path),
        'overlay_root_path': m._contract_path(run.repo_root, run.overlay_root_path),
        'ui_gdd_flow_path': m._contract_path(run.repo_root, run.ui_gdd_flow_path),
        'ui_candidates_path': m._contract_path(run.repo_root, run.ui_candidates_path),
        'alignment_audit_path': m._contract_path(run.repo_root, run.alignment_audit_path),
        'wiring_audit_path': m._contract_path(run.repo_root, run.wiring_audit_path),
        'chapter7_profile_path': run.profile.get('_loaded_profile_path') or '',
        'repo_label': run.repo_label,
        'back_story_id': run.back_story_id,
        'gameplay_story_id': run.gameplay_story_id,
        'target_slices': run.norm_slices,
        'target_flow_id': run.norm_flow_id,
    }


def orchestrate(
    m,
    *,
    repo_root: Path,
    delivery_profile: str,
    write_doc: bool,
    create_tasks: bool,
    tasks_json_path: Path,
    tasks_back_path: Path,
    tasks_gameplay_path: Path,
    overlay_root_path: Path,
    ui_gdd_flow_path: Path,
    alignment_audit_path: Path | None,
    wiring_audit_path: Path | None,
    chapter7_profile_path: Path | None,
    repo_label: str,
    back_story_id: str,
    gameplay_story_id: str,
    slices: list[str] | None,
    flow_id: str,
) -> tuple[int, dict[str, Any]]:
    out_dir = repo_root / 'logs' / 'ci' / m._today() / 'chapter7-ui-wiring'
    steps: list[dict[str, Any]] = []
    artifact_entries: list[dict[str, str]] = []
    ui_candidates_path = ui_gdd_flow_path.with_suffix('.candidates.json')
    resolved_alignment_audit_path = m._optional_resolved_path(repo_root, alignment_audit_path)
    resolved_wiring_audit_path = m._optional_resolved_path(repo_root, wiring_audit_path)
    profile = m.load_chapter7_profile(repo_root=repo_root, profile_path=chapter7_profile_path)
    norm_slices = [str(item).strip() for item in (slices or []) if str(item).strip()]
    norm_flow_id = str(flow_id or '').strip()

    run = SimpleNamespace(
        repo_root=repo_root,
        delivery_profile=delivery_profile,
        write_doc=write_doc,
        create_tasks=create_tasks,
        tasks_json_path=tasks_json_path,
        tasks_back_path=tasks_back_path,
        tasks_gameplay_path=tasks_gameplay_path,
        overlay_root_path=overlay_root_path,
        ui_gdd_flow_path=ui_gdd_flow_path,
        alignment_audit_path=alignment_audit_path,
        wiring_audit_path=wiring_audit_path,
        chapter7_profile_path=chapter7_profile_path,
        repo_label=repo_label,
        back_story_id=back_story_id,
        gameplay_story_id=gameplay_story_id,
        out_dir=out_dir,
        steps=steps,
        artifact_entries=artifact_entries,
        ui_candidates_path=ui_candidates_path,
        resolved_alignment_audit_path=resolved_alignment_audit_path,
        resolved_wiring_audit_path=resolved_wiring_audit_path,
        profile=profile,
        norm_slices=norm_slices,
        norm_flow_id=norm_flow_id,

    )
    run.input_contract = _input_contract(m, run)
    try:
        is_b_route = m._detect_active_b_route(repo_root)
    except Exception as exc:
        return _governed._report_detection_failure(m, run, exc)
    if is_b_route and (create_tasks or norm_slices or norm_flow_id):
        return _governed._run_b_route_slices(m, run)
    return _legacy._run_legacy_wiring(m, run)
