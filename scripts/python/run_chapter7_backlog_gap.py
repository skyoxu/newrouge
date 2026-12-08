#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import Any

# Resolve flat codec and helper imports from the public package entry too.
_MODULE_DIR = str(Path(__file__).resolve().parent)
if _MODULE_DIR not in sys.path:
    sys.path.insert(0, _MODULE_DIR)

import _run_chapter7_backlog_gap_inputs as _inputs
import _run_chapter7_backlog_gap_matching as _matching
import _run_chapter7_backlog_gap_entry as _entry
import _run_chapter7_backlog_gap_cli as _cli
import _run_chapter7_backlog_gap_blocked as _blocked
import _run_chapter7_backlog_gap_reuse as _reuse
import _run_chapter7_backlog_gap_report as _report
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_codec as codec

_M = _LiveModuleProxy()
_M.bind(globals())


TASKS_JSON = Path(".taskmaster/tasks/tasks.json")
TASKS_BACK = Path(".taskmaster/tasks/tasks_back.json")
TASKS_GAMEPLAY = Path(".taskmaster/tasks/tasks_gameplay.json")


def _today() -> str:
    return _inputs._today(_M)


def _read_json(path: Path) -> Any:
    return _inputs._read_json(_M, path)


def _read_text(path: Path) -> str:
    return _inputs._read_text(_M, path)


def _resolve_path(repo_root: Path, value: str | Path) -> Path:
    return _inputs._resolve_path(_M, repo_root, value)


def _contract_path(repo_root: Path, value: Path) -> str:
    return _inputs._contract_path(_M, repo_root, value)


def _normalize_rel(path: Path) -> str:
    return _inputs._normalize_rel(_M, path)


def _tokenize(text: str) -> set[str]:
    return _inputs._tokenize(_M, text)


def _load_tasks(repo_root: Path, tasks_json_path: Path) -> list[dict[str, Any]]:
    return _inputs._load_tasks(_M, repo_root, tasks_json_path)


def _task_text(task: dict[str, Any]) -> str:
    return _inputs._task_text(_M, task)


def _score(query_tokens: set[str], task_tokens: set[str], title_tokens: set[str]) -> float:
    return _inputs._score(_M, query_tokens, task_tokens, title_tokens)


def _parse_epic_stories(epics_text: str) -> list[dict[str, str]]:
    return _inputs._parse_epic_stories(_M, epics_text)


def _extract_duplicate_clusters(duplicate_audit_text: str) -> list[str]:
    return _inputs._extract_duplicate_clusters(_M, duplicate_audit_text)


def _extract_gap_signals(design_text: str) -> list[str]:
    return _matching._extract_gap_signals(_M, design_text)


def _top_matches(text: str, scored_tasks: list[dict[str, Any]], *, limit: int = 3) -> list[dict[str, Any]]:
    return _matching._top_matches(_M, text, scored_tasks, limit=limit)


def _bucket_for_match(matches: list[dict[str, Any]], *, threshold: float = 0.06) -> str:
    return _matching._bucket_for_match(_M, matches, threshold=threshold)


_REUSE_GENERIC_STOPWORDS = frozenset(
    {
        "scene",
        "input",
        "feedback",
        "godot",
        "tests",
        "verified",
        "ui",
        "flow",
        "task",
        "test",
        "gd",
        "cs",
        "obl",
        "reused",
        "chapter",
        "engine",
        "real",
        "entry",
        "return",
        "screen",
        "panel",
        "button",
        "readout",
    }
)


def _reuse_tokens(text: str) -> set[str]:
    return _matching._reuse_tokens(_M, text)


def _matches_reused_obligation(query_text: str, obligation_records: list[dict[str, Any]]) -> bool:
    """Require exact Flow/Obligation/Req anchor match OR >= 0.6 stopword-filtered token coverage against a single obligation."""
    return _matching._matches_reused_obligation(_M, query_text, obligation_records)


def analyze(
    *,
    repo_root: Path,
    tasks_json_path: Path,
    tasks_back_path: Path,
    tasks_gameplay_path: Path,
    design_doc_path: Path,
    epics_doc_path: Path,
    duplicate_audit_path: Path,
    delivery_profile: str,
    slices: list[str] | None = None,
    flow_id: str = "",
    chapter7_profile_path: Path | None = None,
    ui_evidence: str | None = None,
) -> dict[str, Any]:
    return _entry.analyze(
        _M, repo_root=repo_root, tasks_json_path=tasks_json_path, tasks_back_path=tasks_back_path, tasks_gameplay_path=tasks_gameplay_path, design_doc_path=design_doc_path, epics_doc_path=epics_doc_path, duplicate_audit_path=duplicate_audit_path, delivery_profile=delivery_profile, slices=slices, flow_id=flow_id, chapter7_profile_path=chapter7_profile_path, ui_evidence=ui_evidence,
    )


def main(argv: list[str] | None = None) -> int:
    return _cli.main(_M, argv)



def _backlog_route_contracts():
    import _b_route_chapter6_gate as ch6_gate
    import _b_route_chapter7_slice as ch7_slice

    return ch6_gate, ch7_slice


def _backlog_route_presence(gate, repo_root: Path):
    return gate.detect_b_route_presence(repo_root, None)


if __name__ == "__main__":
    raise SystemExit(main())
