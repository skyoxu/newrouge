#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "scripts" / "python") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts" / "python"))
if str(REPO_ROOT / "scripts" / "sc") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts" / "sc"))

from inspect_run import inspect_run_artifacts  # noqa: E402
from validate_recovery_docs import extract_repo_paths, is_readme, is_template, parse_fields  # noqa: E402
from _active_task_sidecar import write_active_task_sidecar  # noqa: E402
import _b_route_chapter6_recovery as _ch6_recovery  # noqa: E402
from _chapter6_recovery_common import (  # noqa: E402
    compact_recommendation_fields,
    candidate_commands as _shared_candidate_commands,
    chapter6_stop_loss_note as _chapter6_stop_loss_note,
    extract_bottleneck_fields as _extract_bottleneck_fields,
    format_metric_map as _format_metric_map,
    forbidden_commands as _shared_forbidden_commands,
    recommended_command as _shared_recommended_command,
)


from functools import partial as _bind_resume
import _resume_task_inputs as _resume_inputs
import _resume_task_task_pointer as _resume_task_pointer
import _resume_task_recommendations as _resume_recommendations
import _resume_task_resume as _resume_resume
import _resume_task_render as _resume_render
import _resume_task_cli as _resume_cli
from _plan_mvg_runtime import _LiveModuleProxy

_M = _LiveModuleProxy()
_M.bind(globals())
_repo_rel = _bind_resume(_resume_inputs._repo_rel, _M)
_resolve_path = _bind_resume(_resume_inputs._resolve_path, _M)
_today = _bind_resume(_resume_inputs._today, _M)
_default_output_paths = _bind_resume(_resume_inputs._default_output_paths, _M)


def _read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON payload must be an object: {path}")
    return payload


_extract_scalar_tokens = _bind_resume(_resume_inputs._extract_scalar_tokens, _M)
_doc_match_score = _bind_resume(_resume_inputs._doc_match_score, _M)
_find_related_docs = _bind_resume(_resume_inputs._find_related_docs, _M)
_load_optional_agent_review = _bind_resume(_resume_inputs._load_optional_agent_review, _M)
_active_task_json_path = _bind_resume(_resume_inputs._active_task_json_path, _M)
_resolve_latest_out_dir = _bind_resume(_resume_inputs._resolve_latest_out_dir, _M)
_load_active_task = _bind_resume(_resume_inputs._load_active_task, _M)
_normalized_active_task_snapshot = _bind_resume(_resume_task_pointer._normalized_active_task_snapshot, _M)
_repair_active_task_latest_pointer = _bind_resume(_resume_task_pointer._repair_active_task_latest_pointer, _M)
_fallback_recommendation = _bind_resume(_resume_recommendations._fallback_recommendation, _M)




_recommendation_from_agent_review = _bind_resume(_resume_recommendations._recommendation_from_agent_review, _M)
_recommendation_from_active_task = _bind_resume(_resume_recommendations._recommendation_from_active_task, _M)
_load_pipeline_summary_from_inspection = _bind_resume(_resume_recommendations._load_pipeline_summary_from_inspection, _M)
_recommendation_from_pipeline_summary = _bind_resume(_resume_recommendations._recommendation_from_pipeline_summary, _M)
_recommendation_from_inspection = _bind_resume(_resume_recommendations._recommendation_from_inspection, _M)
_candidate_commands = _bind_resume(_resume_recommendations._candidate_commands, _M)


def _recommended_command(
    recommended_action: str,
    commands: dict[str, str],
    chapter6_hints: dict[str, Any],
    approval: dict[str, Any] | None = None,
) -> str:
    return _resume_recommendations._recommended_command(_M, recommended_action, commands, chapter6_hints, approval)


def _forbidden_commands(
    *,
    recommended_action: str,
    commands: dict[str, str],
    chapter6_hints: dict[str, Any],
    approval: dict[str, Any] | None = None,
) -> list[str]:
    return _resume_recommendations._forbidden_commands(
        _M, recommended_action=recommended_action, commands=commands, chapter6_hints=chapter6_hints, approval=approval,
    )
_durable_fallback_inspection = _bind_resume(_resume_recommendations._durable_fallback_inspection, _M)


def _evaluate_resume_recovery(repo_root, task_id, recommendation_only, **kwargs):
    return _ch6_recovery.evaluate_chapter6_recovery(
        repo_root, task_id, operation="resume", recommendation_only=recommendation_only,
        consumer="resume_task", **kwargs,
    )


def _build_defect_handoff(repo_root: Path, task_id: str, **kwargs: Any) -> dict[str, Any]:
    import _b_route_defect_routing as _defect_routing

    return _defect_routing.build_chapter6_handoff_summary(repo_root, task_id, **kwargs)


def build_resume_payload(
    *,
    repo_root: Path,
    task_id: str,
    latest: str,
    run_id: str,
    recommendation_only: bool = False,
) -> tuple[int, dict[str, Any]]:
    return _resume_resume.build_resume_payload(
        _M, repo_root=repo_root, task_id=task_id, latest=latest, run_id=run_id, recommendation_only=recommendation_only,
    )
_render_markdown = _bind_resume(_resume_render._render_markdown, _M)
_render_recommendation_only = _bind_resume(_resume_render._render_recommendation_only, _M)
_compact_recommendation_payload = _bind_resume(_resume_render._compact_recommendation_payload, _M)


def build_parser() -> argparse.ArgumentParser:
    return _resume_cli.build_parser(_M)


def main(argv: list[str] | None = None) -> int:
    return _resume_cli.main(_M, argv)


if __name__ == "__main__":
    raise SystemExit(main())
