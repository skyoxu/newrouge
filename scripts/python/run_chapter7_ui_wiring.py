#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

from functools import partial as _bind_ui
import _run_chapter7_ui_wiring_support as _ui_support
import _run_chapter7_ui_wiring_status_patch as _ui_status_patch
import _run_chapter7_ui_wiring_closure as _ui_closure
import _run_chapter7_ui_wiring_aggregate as _ui_aggregate
import _run_chapter7_ui_wiring_entry as _ui_entry
import _run_chapter7_ui_wiring_cli as _ui_cli
from _plan_mvg_runtime import _LiveModuleProxy

from _chapter7_profile import bucket_names, bucket_profile, load_chapter7_profile, surface_aliases
from chapter3_task_scope import load_scope
from chapter7_output_policy import output_path, validate_output

_M = _LiveModuleProxy()
_M.bind(globals())
_today = _bind_ui(_ui_support._today, _M)
_run = _bind_ui(_ui_support._run, _M)
_write = _bind_ui(_ui_support._write, _M)
_script_path = _bind_ui(_ui_support._script_path, _M)
_sha256_file = _bind_ui(_ui_support._sha256_file, _M)


def _load_json_if_exists(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding='utf-8'))
_optional_resolved_path = _bind_ui(_ui_support._optional_resolved_path, _M)
_contract_path = _bind_ui(_ui_support._contract_path, _M)
_canonical_input_snapshot = _bind_ui(_ui_support._canonical_input_snapshot, _M)
_read_text_if_exists = _bind_ui(_ui_support._read_text_if_exists, _M)
_scene_has_surface_nodes = _bind_ui(_ui_support._scene_has_surface_nodes, _M)
_extract_section = _bind_ui(_ui_support._extract_section, _M)
_normalize_table_cell = _bind_ui(_ui_support._normalize_table_cell, _M)
_split_path_list = _bind_ui(_ui_support._split_path_list, _M)
_dedupe_keep_order = _bind_ui(_ui_support._dedupe_keep_order, _M)
_pick_evidence_status = _bind_ui(_ui_support._pick_evidence_status, _M)
_surface_closure_status = _bind_ui(_ui_support._surface_closure_status, _M)
_surface_present_in_paths = _bind_ui(_ui_support._surface_present_in_paths, _M)
_load_task_status_views = _bind_ui(_ui_support._load_task_status_views, _M)
_build_status_patch_preview = _bind_ui(_ui_status_patch._build_status_patch_preview, _M)
_render_status_patch_preview_markdown = _bind_ui(_ui_status_patch._render_status_patch_preview_markdown, _M)
_build_status_patch_contract = _bind_ui(_ui_status_patch._build_status_patch_contract, _M)
_extract_table_row = _bind_ui(_ui_closure._extract_table_row, _M)
_extract_all_table_rows = _bind_ui(_ui_closure._extract_all_table_rows, _M)
_candidate_by_bucket = _bind_ui(_ui_closure._candidate_by_bucket, _M)
_bucket_to_section_heading = _bind_ui(_ui_closure._bucket_to_section_heading, _M)


def _build_closure_summary(
    *,
    repo_root: Path,
    source_payload: dict[str, Any],
    ui_candidates_path: Path,
    wiring_audit_path: Path | None,
    profile: dict[str, Any],
    target_slices: list[str] | None = None,
) -> dict[str, Any]:
    return _ui_closure._build_closure_summary(
        _M, repo_root=repo_root, source_payload=source_payload, ui_candidates_path=ui_candidates_path, wiring_audit_path=wiring_audit_path, profile=profile, target_slices=target_slices,
    )
_artifact_entry = _bind_ui(_ui_closure._artifact_entry, _M)
_is_skipped_input_summary = _bind_ui(_ui_closure._is_skipped_input_summary, _M)


def _detect_active_b_route(repo_root: Path) -> bool:
    import _b_route_chapter6_gate as ch6_gate

    presence = ch6_gate.detect_b_route_presence(repo_root, None)
    return bool(
        presence.get('has_b_traces')
        or presence.get('capability_apply_pending')
        or presence.get('pending_journals')
        or presence.get('na_labels')
    )
_aggregate_b_route_slice_results = _bind_ui(_ui_aggregate._aggregate_b_route_slice_results, _M)


def _evaluate_governed_slice(repo_root, norm_flow_id, target, chapter7_profile_path, delivery_profile):
    import _b_route_chapter7_slice as ch7_slice

    return ch7_slice.evaluate_chapter7_slice(repo_root, flow_id=norm_flow_id or None, slice_name=target,
                                           profile_path=chapter7_profile_path, delivery_profile=delivery_profile)


def orchestrate(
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
    slices: list[str] | None = None,
    flow_id: str = '',
) -> tuple[int, dict[str, Any]]:
    return _ui_entry.orchestrate(
        _M, repo_root=repo_root, delivery_profile=delivery_profile, write_doc=write_doc, create_tasks=create_tasks, tasks_json_path=tasks_json_path, tasks_back_path=tasks_back_path, tasks_gameplay_path=tasks_gameplay_path, overlay_root_path=overlay_root_path, ui_gdd_flow_path=ui_gdd_flow_path, alignment_audit_path=alignment_audit_path, wiring_audit_path=wiring_audit_path, chapter7_profile_path=chapter7_profile_path, repo_label=repo_label, back_story_id=back_story_id, gameplay_story_id=gameplay_story_id, slices=slices, flow_id=flow_id,
    )


def main(argv: list[str] | None = None) -> int:
    return _ui_cli.main(_M, argv)


if __name__ == '__main__':
    raise SystemExit(main())
