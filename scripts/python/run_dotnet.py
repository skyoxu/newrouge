#!/usr/bin/env python3
"""
Run dotnet restore/test with coverage and archive artifacts under logs/unit/<date>/.
Exits non-zero on test failure or when coverage thresholds (if provided) are not met.

Env thresholds:
  COVERAGE_LINES_THRESHOLD      preferred override (percent)
  COVERAGE_BRANCHES_THRESHOLD   preferred override (percent)
  COVERAGE_LINES_MIN            legacy alias (percent)
  COVERAGE_BRANCHES_MIN         legacy alias (percent)
  COVERAGE_GATE_MODE            hard|soft (default: hard)

Usage (Windows):
  py -3 scripts/python/run_dotnet.py --configuration Debug
"""
import argparse
import datetime as dt
import io
import json
import locale
import os
import platform
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

from pathlib import Path
_MODULE_DIR = str(Path(__file__).resolve().parent)
if _MODULE_DIR not in sys.path:
    sys.path.insert(0, _MODULE_DIR)

import _run_dotnet_process as _process
import _run_dotnet_selection as _selection
import _run_dotnet_report as _report
import _run_dotnet_entry as _entry
from _plan_mvg_runtime import _LiveModuleProxy

_M = _LiveModuleProxy()
_M.bind(globals())

DEFAULT_LINES_THRESHOLD = 90.0
DEFAULT_BRANCHES_THRESHOLD = 85.0


def run_cmd(args, cwd=None, timeout=900_000):
    return _process.run_cmd(_M, args, cwd, timeout)


def _best_effort_cleanup_testhosts(cwd: str) -> None:
    return _process._best_effort_cleanup_testhosts(_M, cwd)


def _is_retryable_coverlet_file_lock_abort(output: str) -> bool:
    return _process._is_retryable_coverlet_file_lock_abort(_M, output)


def _is_retryable_post_run_abort(output: str) -> bool:
    return _process._is_retryable_post_run_abort(_M, output)


def _trx_reports_all_green(path: str | None) -> bool:
    return _process._trx_reports_all_green(_M, path)


def _is_retryable_post_run_abort_with_trx(output: str, trx_path: str | None) -> bool:
    return _process._is_retryable_post_run_abort_with_trx(_M, output, trx_path)
def _clean_retry_test_outputs(root: str, configuration: str) -> None:
    return _process._clean_retry_test_outputs(_M, root, configuration)


def _script_repo_root() -> str:
    return _selection._script_repo_root(_M)


def _resolve_default_solution(root: str | None = None) -> str:
    """Resolve default solution path with stable priority."""
    return _selection._resolve_default_solution(_M, root)


def _normalize_solution_arg(raw: str | None) -> str:
    return _selection._normalize_solution_arg(_M, raw)


def _solution_contains_tests(root: str, solution: str) -> bool:
    return _selection._solution_contains_tests(_M, root, solution)


def _resolve_test_target_for_auto(root: str, resolved_solution: str) -> str:
    return _selection._resolve_test_target_for_auto(_M, root, resolved_solution)


def ensure_dir(path):
    return _selection.ensure_dir(_M, path)


def parse_cobertura(path):
    return _report.parse_cobertura(_M, path)


def parse_paths_from_test_output(output: str):
    """
    Extract artifact paths from `dotnet test` output.

    This avoids accidentally copying stale artifacts from logs/ or previous TestResults runs.
    """
    return _report.parse_paths_from_test_output(_M, output)


def pick_latest_existing(paths):
    return _report.pick_latest_existing(_M, paths)


def extract_failure_excerpt(output: str, max_lines: int = 40):
    return _report.extract_failure_excerpt(_M, output, max_lines)


def _parse_non_negative_float(raw: str | None) -> float | None:
    return _report._parse_non_negative_float(_M, raw)


def _resolve_threshold_value(
    *,
    preferred_key: str,
    legacy_key: str,
    default_value: float,
) -> tuple[float, str]:
    return _report._resolve_threshold_value(
        _M, preferred_key=preferred_key, legacy_key=legacy_key, default_value=default_value,
    )


def _resolve_gate_mode(raw: str | None) -> tuple[str, str]:
    return _report._resolve_gate_mode(_M, raw)


def main(argv=None):
    return _entry.main(_M, argv)


if __name__ == '__main__':
    sys.exit(main())
