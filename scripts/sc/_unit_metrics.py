#!/usr/bin/env python3
"""
Unit test/coverage metrics extraction helpers.

Why:
  - sc-acceptance-check should surface key unit-test metrics (count + coverage)
    without forcing humans to open multiple log files.
  - Keep sc-acceptance-check.py under the repo's script size guideline.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from _unit_test_evidence import (
    emitted_coverage_path,
    emitted_trx_path,
    sc_test_output_dir,
    unit_artifacts_for_summary,
)


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _parse_trx_counters(path: Path) -> dict[str, int] | None:
    try:
        tree = ET.parse(path)  # noqa: S314
        root = tree.getroot()
        for elem in root.iter():
            if not str(elem.tag).endswith("Counters"):
                continue
            counters: dict[str, int] = {}
            for k, v in elem.attrib.items():
                try:
                    counters[k] = int(v)
                except Exception:
                    continue
            return counters or None
    except Exception:
        return None


def _collect_unit_metrics_from_dir(unit_dir: Path) -> dict[str, Any] | None:
    summary_path = unit_dir / "summary.json"
    summary = _read_json(summary_path)
    if not isinstance(summary, dict):
        return None

    coverage = summary.get("coverage") if isinstance(summary.get("coverage"), dict) else {}
    coverage_path = emitted_coverage_path(summary)
    trx_path = emitted_trx_path(summary)
    if unit_dir.parent.name == "unit-artifacts":
        # Archived runs must not follow a live TestResults path overwritten by a later run.
        trx_path = unit_dir / "tests.trx" if trx_path is not None else None
        coverage_path = unit_dir / "coverage.cobertura.xml" if coverage_path is not None else None
    if coverage_path is None or not coverage_path.is_file():
        coverage = {}
        coverage_path = None

    counters = _parse_trx_counters(trx_path) if (trx_path and trx_path.exists()) else None

    return {
        "unit_dir": str(unit_dir),
        "summary_path": str(summary_path),
        "threshold_ok": bool(coverage) and bool(summary.get("threshold_ok")),
        "coverage": {
            "line_pct": coverage.get("line_pct"),
            "branch_pct": coverage.get("branch_pct"),
            "lines_covered": coverage.get("lines_covered"),
            "lines_valid": coverage.get("lines_valid"),
            "branches_covered": coverage.get("branches_covered"),
            "branches_valid": coverage.get("branches_valid"),
        },
        "tests": counters,
        "trx": str(trx_path) if trx_path else None,
        "coverage_cobertura": str(coverage_path) if coverage_path is not None else None,
    }


def collect_unit_metrics(
    *, tests_all_log: Path | None, fallback_unit_dir: Path, source_summary: Path | None = None, source_run_id: str = "",
) -> dict[str, Any] | None:
    """Read the reused snapshot, the reported SC run, or an explicitly unscoped daily summary."""
    if source_summary is None:
        if tests_all_log is None:
            return _collect_unit_metrics_from_dir(fallback_unit_dir)
        try:
            sc_dir = sc_test_output_dir(tests_all_log.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            return None
        if sc_dir is None:
            return None
        source_summary = sc_dir / "summary.json"
    summary = _read_json(source_summary)
    if not isinstance(summary, dict) or (source_run_id and summary.get("run_id") != source_run_id):
        return None
    directory = unit_artifacts_for_summary(source_summary.parent, summary)
    return _collect_unit_metrics_from_dir(directory) if directory else None
