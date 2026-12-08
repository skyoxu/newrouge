#!/usr/bin/env python3
"""
sc-acceptance-check: local, reproducible acceptance gate.
"""

from __future__ import annotations

import os
import json
import subprocess
import uuid
from pathlib import Path
from typing import Any
from _acceptance_orchestration import (
    build_step_plan,
    is_enabled,
    run_registry_steps,
    run_tests_bundle,
)
from _acceptance_report import write_markdown_report
from _acceptance_runtime import (
    build_parser,
    compute_perf_p95_ms,
    normalize_subtasks_mode,
    parse_only_steps,
    resolve_security_modes,
    should_mark_hard_failure,
    validate_arg_conflicts,
)
from _acceptance_task_requirements import (
    parse_task_id,
    task_requires_env_evidence_preflight,
    task_requires_headless_e2e,
)
from _acceptance_verification_surface import requires_task_local_execution_evidence, validate_acceptance_verification
from _acceptance_steps import StepResult, step_perf_budget
from _risk_summary import write_risk_summary
from _security_profile import security_profile_payload
from _summary_schema import SummarySchemaError, validate_sc_acceptance_summary
from _taskmaster import resolve_triplet
from _unit_metrics import collect_unit_metrics
from _util import ci_dir, repo_root, today_str, write_json, write_text

if __package__:
    from . import _acceptance_check_context as _context
    from . import _acceptance_check_report as _report
    from . import _acceptance_check_entry as _entry
    from . import _acceptance_check_plan as _plan
    from . import _acceptance_check_execute as _execute
else:
    import _acceptance_check_context as _context
    import _acceptance_check_report as _report
    import _acceptance_check_entry as _entry
    import _acceptance_check_plan as _plan
    import _acceptance_check_execute as _execute

import sys
_PYTHON_ROOT = str(Path(__file__).resolve().parents[1] / "python")
if _PYTHON_ROOT not in sys.path:
    sys.path.insert(0, _PYTHON_ROOT)
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_codec as codec

_M = _LiveModuleProxy()
_M.bind(globals())


def _is_example_task_fixture_payload(tasks_json: Path, tasks_back: Path, tasks_gameplay: Path) -> bool:
    return _context._is_example_task_fixture_payload(_M, tasks_json, tasks_back, tasks_gameplay)


def _restore_task_triplet_from_head_if_needed() -> None:
    return _context._restore_task_triplet_from_head_if_needed(_M)


def _collect_metrics(steps: list[StepResult]) -> dict[str, Any]:
    return _context._collect_metrics(_M, steps)


def _task_test_refs(triplet: Any) -> list[str]:
    return _context._task_test_refs(_M, triplet)


def _task_chapter_refs(triplet: Any) -> list[str]:
    return _context._task_chapter_refs(_M, triplet)


def _append_risk_summary(
    *,
    out_dir: Path,
    triplet: Any,
    run_id: str,
    hard_failed: bool,
    steps: list[StepResult],
    metrics: dict[str, Any],
) -> tuple[bool, str | None]:
    return _report._append_risk_summary(
        _M, out_dir=out_dir, triplet=triplet, run_id=run_id, hard_failed=hard_failed, steps=steps, metrics=metrics,
    )


def _build_summary(
    *,
    mode: str,
    status: str,
    out_dir: Path,
    args: Any,
    subtasks_mode: str,
    security_profile: str,
    security_modes: dict[str, str],
    arg_errors: list[str],
    run_id: str | None = None,
    task_id: str | None = None,
    title: str | None = None,
    steps: list[StepResult] | None = None,
    adr_refs: list[str] | None = None,
    chapter_refs: list[str] | None = None,
    test_refs: list[str] | None = None,
    task_requirements: dict[str, Any] | None = None,
    metrics: dict[str, Any] | None = None,
    risk_summary_rel: str | None = None,
    step_plan: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return _report._build_summary(
        _M, mode=mode, status=status, out_dir=out_dir, args=args, subtasks_mode=subtasks_mode, security_profile=security_profile, security_modes=security_modes, arg_errors=arg_errors, run_id=run_id, task_id=task_id, title=title, steps=steps, adr_refs=adr_refs, chapter_refs=chapter_refs, test_refs=test_refs, task_requirements=task_requirements, metrics=metrics, risk_summary_rel=risk_summary_rel, step_plan=step_plan,
    )


def _write_validated_summary(out_dir: Path, summary: dict[str, Any]) -> bool:
    return _report._write_validated_summary(_M, out_dir, summary)


def _run_self_check(args: Any) -> int:
    return _report._run_self_check(_M, args)


def main() -> int:
    return _entry.main(_M)


if __name__ == "__main__":
    raise SystemExit(main())
