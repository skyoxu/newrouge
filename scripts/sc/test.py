#!/usr/bin/env python3
"""
sc-test: Repo-specific test shim (Godot+C# template).

This script maps SuperClaude `/sc:test` into repository-native test entrypoints:
- unit: dotnet test + coverage via scripts/python/run_dotnet.py
- e2e: Godot headless tests via scripts/python/run_gdunit.py + smoke_headless.py

Usage (Windows):
  py -3 scripts/sc/test.py --type unit
  py -3 scripts/sc/test.py --type e2e --godot-bin \"C:\\Godot\\Godot_v4.5.1-stable_mono_win64_console.exe\"
  py -3 scripts/sc/test.py --type all --godot-bin \"%GODOT_BIN%\"
"""

from __future__ import annotations

import argparse
import os
import uuid
from pathlib import Path
from typing import Any

from _delivery_profile import default_security_profile_for_delivery, known_delivery_profiles, profile_test_defaults, resolve_delivery_profile
from _sc_test_refs import (
    build_dotnet_filter_from_cs_refs as _build_dotnet_filter_from_cs_refs_impl,
    normalize_task_root_id as _normalize_task_root_id_impl,
    task_scoped_cs_refs as _task_scoped_cs_refs_impl,
    task_scoped_gdunit_refs as _task_scoped_gdunit_refs_impl,
)
from _sc_test_steps import (
    run_csharp_test_conventions as _run_csharp_test_conventions_impl,
    run_coverage_report as _run_coverage_report_impl,
    run_gdunit_hard as _run_gdunit_hard_impl,
    run_smoke as _run_smoke_impl,
    run_unit as _run_unit_impl,
)
from _security_profile import resolve_security_profile
from _summary_schema import SummarySchemaError, validate_sc_test_summary
from _util import ci_dir, repo_root, today_str, write_json, write_text

if __package__:
    from . import _test_settings as _settings
    from . import _test_steps as _steps
    from . import _test_entry as _entry
    from . import _test_lanes as _lanes
else:
    import _test_settings as _settings
    import _test_steps as _steps
    import _test_entry as _entry
    import _test_lanes as _lanes

import sys
_PYTHON_ROOT = str(Path(__file__).resolve().parents[1] / "python")
if _PYTHON_ROOT not in sys.path:
    sys.path.insert(0, _PYTHON_ROOT)
from _plan_mvg_runtime import _LiveModuleProxy

_M = _LiveModuleProxy()
_M.bind(globals())


DELIVERY_PROFILE_CHOICES = tuple(sorted(known_delivery_profiles()))


def resolve_test_runtime(*, delivery_profile: str | None, security_profile: str | None, no_coverage_gate: bool) -> dict[str, Any]:
    return _settings.resolve_test_runtime(
        _M, delivery_profile=delivery_profile, security_profile=security_profile, no_coverage_gate=no_coverage_gate,
    )


def build_parser() -> argparse.ArgumentParser:
    return _settings.build_parser(_M)


def _planned_steps(*, test_type: str, include_coverage_report: bool, skip_smoke: bool) -> list[dict[str, Any]]:
    return _settings._planned_steps(
        _M, test_type=test_type, include_coverage_report=include_coverage_report, skip_smoke=skip_smoke,
    )


def _validate_planned_runtime_summary(*, run_id: str, args: argparse.Namespace, task_root_id: str | None, include_coverage_report: bool) -> None:
    return _settings._validate_planned_runtime_summary(
        _M, run_id=run_id, args=args, task_root_id=task_root_id, include_coverage_report=include_coverage_report,
    )


def _run_self_check(args: argparse.Namespace) -> int:
    return _steps._run_self_check(_M, args)


def _normalize_task_root_id(task_id: str | None) -> str | None:
    return _steps._normalize_task_root_id(_M, task_id)


def _task_scoped_gdunit_refs(*, task_id: str | None, tests_project: Path) -> list[str]:
    return _steps._task_scoped_gdunit_refs(_M, task_id=task_id, tests_project=tests_project)


def _task_scoped_cs_refs(*, task_id: str | None) -> list[str]:
    return _steps._task_scoped_cs_refs(_M, task_id=task_id)


def _build_dotnet_filter_from_cs_refs(cs_refs: list[str]) -> str:
    return _steps._build_dotnet_filter_from_cs_refs(_M, cs_refs)


def run_unit(
    out_dir: Path,
    solution: str,
    configuration: str,
    *,
    run_id: str,
    task_id: str | None = None,
    allow_full_unit_fallback: bool = False,
) -> dict[str, Any]:
    return _steps.run_unit(
        _M, out_dir, solution, configuration, run_id=run_id, task_id=task_id, allow_full_unit_fallback=allow_full_unit_fallback,
    )


def run_coverage_report(out_dir: Path, unit_artifacts_dir: Path) -> dict[str, Any]:
    return _steps.run_coverage_report(_M, out_dir, unit_artifacts_dir)


def run_csharp_test_conventions(out_dir: Path, *, task_id: str | None = None) -> dict[str, Any]:
    return _steps.run_csharp_test_conventions(_M, out_dir, task_id=task_id)


def run_gdunit_hard(
    out_dir: Path,
    godot_bin: str,
    timeout_sec: int,
    *,
    run_id: str,
    task_id: str | None = None,
    require_task_scoped_refs: bool = False,
) -> dict[str, Any]:
    return _steps.run_gdunit_hard(
        _M, out_dir, godot_bin, timeout_sec, run_id=run_id, task_id=task_id, require_task_scoped_refs=require_task_scoped_refs,
    )


def run_smoke(out_dir: Path, godot_bin: str, scene: str, task_id: str | None = None, *, strict: bool = True) -> dict[str, Any]:
    return _steps.run_smoke(_M, out_dir, godot_bin, scene, task_id, strict=strict)


def _skipped_step(*, name: str, reason: str, cmd: list[str] | None = None) -> dict[str, Any]:
    return _steps._skipped_step(_M, name=name, reason=reason, cmd=cmd)


def main() -> int:
    return _entry.main(_M)


if __name__ == "__main__":
    raise SystemExit(main())
