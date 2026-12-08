#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run workflow 5.1 single-task light lane with resilient full-step execution.

Key behavior:
- Runs all configured steps for each task by default (does not stop on step failure).
- Supports resume from summary.json.
- Writes per-step logs and rolling summary under logs/ci/<YYYY-MM-DD>/.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from functools import partial as _bind_light_lane
if __package__:
    from . import _run_single_task_light_lane_configuration as _lane_configuration
    from . import _run_single_task_light_lane_steps as _lane_steps
    from . import _run_single_task_light_lane_routing as _lane_routing
    from . import _run_single_task_light_lane_counts as _lane_counts
    from . import _run_single_task_light_lane_artifacts as _lane_artifacts
    from . import _run_single_task_light_lane_classification as _lane_classification
    from . import _run_single_task_light_lane_resume as _lane_resume
    from . import _run_single_task_light_lane_task_steps as _lane_task_steps
    from . import _run_single_task_light_lane_entry as _lane_entry
    from ._plan_mvg_runtime import _LiveModuleProxy
else:
    import _run_single_task_light_lane_configuration as _lane_configuration
    import _run_single_task_light_lane_steps as _lane_steps
    import _run_single_task_light_lane_routing as _lane_routing
    import _run_single_task_light_lane_counts as _lane_counts
    import _run_single_task_light_lane_artifacts as _lane_artifacts
    import _run_single_task_light_lane_classification as _lane_classification
    import _run_single_task_light_lane_resume as _lane_resume
    import _run_single_task_light_lane_task_steps as _lane_task_steps
    import _run_single_task_light_lane_entry as _lane_entry
    from _plan_mvg_runtime import _LiveModuleProxy

_M = _LiveModuleProxy()
_M.bind(globals())

_FILL_REFS_TIMEOUT_SEC = 300
_TIMEOUT_BUFFER_SEC = 120
_RETRY_TIMEOUT_BOOST_SEC = 240
_RETRYABLE_TIMEOUT_STEPS = {"extract", "align"}
_FILL_REF_STEP_NAMES = {"fill_refs_dry", "fill_refs_write", "fill_refs_verify"}
_EARLY_GUARD_STEP_NAMES = {"preflight_extract_guard"}
_SKIP_SOFT_STEP_NAMES = {"coverage", "semantic_gate", *_FILL_REF_STEP_NAMES}
_EXTRACT_FAIL_FAMILY_AUTO_SKIP_ALL = {
    "timeout",
    "stdout:sc_llm_obligations_status_fail",
    "stderr:sc_llm_obligations_status_fail",
}
_EXTRACT_FAIL_FAMILY_AUTO_SKIP_SOFT = {
    "stdout:model_output_invalid",
    "stderr:model_output_invalid",
    "error:model_output_invalid",
}
_SNAPSHOT_PATTERNS = (
    "summary.json",
    "report.md",
    "verdict.json",
    "prompt.md",
    "output-last-message*.txt",
    "batch-*.tsv",
    "batch-*.trace.log",
    "trace-run-*.log",
)
_repo_root = _bind_light_lane(_lane_configuration._repo_root, _M)
_today = _bind_light_lane(_lane_configuration._today, _M)
_default_out_dir = _bind_light_lane(_lane_configuration._default_out_dir, _M)
_relative_to_root = _bind_light_lane(_lane_configuration._relative_to_root, _M)
_parse_task_ids_csv = _bind_light_lane(_lane_configuration._parse_task_ids_csv, _M)
_taskmaster_tasks_path = _bind_light_lane(_lane_configuration._taskmaster_tasks_path, _M)


def _load_master_tasks(root: Path) -> list[dict[str, Any]]:
    path = _taskmaster_tasks_path(root)
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data.get("master"), dict) and isinstance(data["master"].get("tasks"), list):
        return [item for item in data["master"]["tasks"] if isinstance(item, dict)]
    if isinstance(data.get("tasks"), list):
        return [item for item in data["tasks"] if isinstance(item, dict)]
    return []


_load_master_task_ids = _bind_light_lane(_lane_configuration._load_master_task_ids, _M)
_load_in_progress_task_ids = _bind_light_lane(_lane_configuration._load_in_progress_task_ids, _M)


def _delivery_profile_defaults(root: Path, delivery_profile: str) -> dict[str, Any]:
    config_path = root / "scripts" / "sc" / "config" / "delivery_profiles.json"
    if not config_path.exists():
        return {}
    data = json.loads(config_path.read_text(encoding="utf-8"))
    profiles = data.get("profiles") or {}
    payload = profiles.get(str(delivery_profile)) or {}
    return payload if isinstance(payload, dict) else {}


_profile_step_llm_timeout_sec = _bind_light_lane(_lane_configuration._profile_step_llm_timeout_sec, _M)
_resolve_step_timeout_sec = _bind_light_lane(_lane_configuration._resolve_step_timeout_sec, _M)
_step_supports_inner_timeout = _bind_light_lane(_lane_configuration._step_supports_inner_timeout, _M)
_replace_or_append_timeout_arg = _bind_light_lane(_lane_configuration._replace_or_append_timeout_arg, _M)
_retry_inner_timeout_sec = _bind_light_lane(_lane_configuration._retry_inner_timeout_sec, _M)
_run_step_with_retry = _bind_light_lane(_lane_steps._run_step_with_retry, _M)
_steps = _bind_light_lane(_lane_steps._steps, _M)
_resolve_fill_refs_mode = _bind_light_lane(_lane_steps._resolve_fill_refs_mode, _M)
_apply_fill_refs_mode = _bind_light_lane(_lane_steps._apply_fill_refs_mode, _M)
_resolve_downstream_on_extract_fail = _bind_light_lane(_lane_steps._resolve_downstream_on_extract_fail, _M)
_resolve_downstream_on_extract_family_fail = _bind_light_lane(_lane_steps._resolve_downstream_on_extract_family_fail, _M)
_resolve_batch_lane = _bind_light_lane(_lane_steps._resolve_batch_lane, _M)
_build_wrapper_command = _bind_light_lane(_lane_routing._build_wrapper_command, _M)
_boosted_llm_timeout_sec = _bind_light_lane(_lane_routing._boosted_llm_timeout_sec, _M)
_derive_route_contract = _bind_light_lane(_lane_routing._derive_route_contract, _M)
_derive_route_explanation = _bind_light_lane(_lane_routing._derive_route_explanation, _M)
_refresh_route_contract = _bind_light_lane(_lane_routing._refresh_route_contract, _M)
_skip_reason_for_step_after_extract_fail = _bind_light_lane(_lane_routing._skip_reason_for_step_after_extract_fail, _M)
_run_step = _bind_light_lane(_lane_task_steps._run_step, _M)


def _load_summary(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return payload if isinstance(payload, dict) else None


_index_results = _bind_light_lane(_lane_counts._index_results, _M)
_rebuild_counts = _bind_light_lane(_lane_counts._rebuild_counts, _M)
_derive_summary_next_action = _bind_light_lane(_lane_counts._derive_summary_next_action, _M)
_select_task_ids = _bind_light_lane(_lane_counts._select_task_ids, _M)
_write_json = _bind_light_lane(_lane_artifacts._write_json, _M)
_extract_inner_out_dir = _bind_light_lane(_lane_artifacts._extract_inner_out_dir, _M)
_copy_file_set = _bind_light_lane(_lane_artifacts._copy_file_set, _M)
_summarize_inner_summary = _bind_light_lane(_lane_artifacts._summarize_inner_summary, _M)


def _snapshot_inner_artifacts(
    *,
    root: Path,
    wrapper_out_dir: Path,
    task_id: int,
    step_name: str,
    stdout: str,
    stderr: str,
) -> dict[str, Any]:
    inner_out_dir = _extract_inner_out_dir(stdout, stderr)
    if inner_out_dir is None:
        return {}
    source_dir = inner_out_dir if inner_out_dir.is_absolute() else (root / inner_out_dir)
    if not source_dir.exists():
        return {"inner_out_dir": str(inner_out_dir).replace("\\", "/"), "inner_artifacts_missing": True}

    artifact_dir = wrapper_out_dir / f"t{task_id:04d}--{step_name}.artifacts"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    copied = _copy_file_set(source_dir, artifact_dir)

    task_subdir_names = [f"task-{task_id}", f"task-{task_id:04d}"]
    copied_task_dirs: list[str] = []
    for name in task_subdir_names:
        source_task_dir = source_dir / name
        if not source_task_dir.is_dir():
            continue
        target_task_dir = artifact_dir / name
        shutil.copytree(source_task_dir, target_task_dir, dirs_exist_ok=True)
        copied_task_dirs.append(name)

    metadata: dict[str, Any] = {
        "inner_out_dir": str(source_dir).replace("\\", "/"),
        "artifact_dir": _relative_to_root(root, artifact_dir),
        "artifacts_copied": copied,
    }
    if copied_task_dirs:
        metadata["task_dirs_copied"] = copied_task_dirs
    summary_path = source_dir / "summary.json"
    if summary_path.is_file():
        try:
            payload = json.loads(summary_path.read_text(encoding="utf-8"))
        except Exception:
            payload = None
        if isinstance(payload, dict):
            metadata["inner_summary"] = _summarize_inner_summary(step_name, payload)
    return metadata


_classify_failed_task = _bind_light_lane(_lane_classification._classify_failed_task, _M)
_classify_extract_fail_bucket = _bind_light_lane(_lane_classification._classify_extract_fail_bucket, _M)
_normalize_extract_signature_text = _bind_light_lane(_lane_classification._normalize_extract_signature_text, _M)
_extract_fail_signature_family = _bind_light_lane(_lane_classification._extract_fail_signature_family, _M)
_extract_fail_signature = _bind_light_lane(_lane_classification._extract_fail_signature, _M)
_build_resume_scope = _bind_light_lane(_lane_resume._build_resume_scope, _M)
_summary_scope_matches = _bind_light_lane(_lane_resume._summary_scope_matches, _M)
_row_is_complete = _bind_light_lane(_lane_resume._row_is_complete, _M)
_prepare_failed_row_resume = _bind_light_lane(_lane_resume._prepare_failed_row_resume, _M)
_existing_step_map = _bind_light_lane(_lane_resume._existing_step_map, _M)
_prepare_phase_resume = _bind_light_lane(_lane_resume._prepare_phase_resume, _M)
_make_skipped_step = _bind_light_lane(_lane_resume._make_skipped_step, _M)
_collect_failed_steps = _bind_light_lane(_lane_resume._collect_failed_steps, _M)
_run_named_steps_for_task = _bind_light_lane(_lane_task_steps._run_named_steps_for_task, _M)


def build_parser() -> argparse.ArgumentParser:
    return _lane_entry.build_parser(_M)


def main() -> int:
    return _lane_entry.main(_M)


if __name__ == "__main__":
    raise SystemExit(main())
