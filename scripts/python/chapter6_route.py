#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from chapter5_semantic_reconciliation import load_task_readiness
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
PYTHON_DIR = REPO_ROOT / "scripts" / "python"
SC_DIR = REPO_ROOT / "scripts" / "sc"
for candidate in (PYTHON_DIR, SC_DIR):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from _change_scope import classify_change_scope_between_snapshots  # noqa: E402
from _technical_debt import update_technical_debt_register  # noqa: E402
from _agent_review_contract import normalize_finding_severity  # noqa: E402
import _b_route_chapter6_recovery as _ch6_recovery  # noqa: E402
from llm_review_needs_fix_fast import _changed_paths_hit_reviewer_anchors, current_git_fingerprint  # noqa: E402
from resume_task import build_resume_payload  # noqa: E402

import _chapter6_route_evidence as _evidence
import _chapter6_route_blocked as _blocked
import _chapter6_route_entry as _entry
import _chapter6_route_cli as _cli
import _chapter6_route_assessment as _assessment
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_codec as codec

_M = _LiveModuleProxy()
_M.bind(globals())


_REPO_NOISE_TOKENS = (
    "being used by another process",
    "sharing violation",
    "file is locked",
    "access is denied",
    "permission denied",
    "could not find a part of the path",
    "network path was not found",
    "connection reset",
    "connection aborted",
    "unable to write to the transport connection",
)

_P1_FLOOR_CATEGORIES = {
    "acceptance-refs",
    "acceptance-anchors",
    "artifact-integrity",
    "planned-only",
    "planned_only",
    "security",
    "security-boundary",
    "test-false-green",
    "false-green",
}

_P1_FLOOR_OWNER_STEPS = {
    "sc-acceptance-check",
    "artifact-integrity",
    "producer-pipeline",
}


def _contains_repo_noise_token(value: Any) -> bool:
    return _evidence._contains_repo_noise_token(_M, value)


def _resolve_path(root: Path, raw_value: str) -> Path | None:
    return _evidence._resolve_path(_M, root, raw_value)


def _read_json(path: Path | None) -> dict[str, Any]:
    return _evidence._read_json(_M, path)


def _load_execution_context(root: Path, payload: dict[str, Any]) -> dict[str, Any]:
    return _evidence._load_execution_context(_M, root, payload)


def _load_agent_review(root: Path, payload: dict[str, Any]) -> dict[str, Any]:
    return _evidence._load_agent_review(_M, root, payload)


def _load_low_priority_findings(root: Path, payload: dict[str, Any]) -> list[dict[str, str]]:
    return _evidence._load_low_priority_findings(_M, root, payload)


def _derive_change_scope(execution_context: dict[str, Any]) -> dict[str, Any]:
    return _evidence._derive_change_scope(_M, execution_context)


def _classify_repo_noise(payload: dict[str, Any]) -> tuple[str, str]:
    return _evidence._classify_repo_noise(_M, payload)


def _residual_reason_from_agent_review(
    agent_review: dict[str, Any],
    *,
    fix_through: str = "P1",
) -> tuple[bool, str]:
    return _evidence._residual_reason_from_agent_review(_M, agent_review, fix_through=fix_through)


def _summarize_low_priority_findings(findings: list[dict[str, str]]) -> str:
    return _evidence._summarize_low_priority_findings(_M, findings)


def _record_residual_docs(
    *,
    root: Path,
    payload: dict[str, Any],
    low_priority_findings: list[dict[str, str]],
) -> dict[str, Any]:
    return _evidence._record_residual_docs(
        _M, root=root, payload=payload, low_priority_findings=low_priority_findings,
    )


def _b_route_blocked_route_payload(
    task_id: str,
    run_id: str,
    rec_eval: dict[str, Any],
    *,
    repo_root: Path | None = None,
    run_dir: Path | None = None,
    fix_through: str = "P1",
) -> dict[str, Any]:
    return _blocked._b_route_blocked_route_payload(
        _M, task_id, run_id, rec_eval, repo_root=repo_root, run_dir=run_dir, fix_through=fix_through,
    )


def route_chapter6(
    *,
    repo_root: Path,
    task_id: str,
    latest: str = "",
    run_id: str = "",
    record_residual: bool = False,
    fix_through: str = "P1",
    recommendation_only: bool = False,
) -> tuple[int, dict[str, Any]]:
    return _entry.route_chapter6(
        _M, repo_root=repo_root, task_id=task_id, latest=latest, run_id=run_id, record_residual=record_residual, fix_through=fix_through, recommendation_only=recommendation_only,
    )


def build_parser() -> argparse.ArgumentParser:
    return _cli.build_parser(_M)


def _render_markdown(payload: dict[str, Any]) -> str:
    return _cli._render_markdown(_M, payload)


def _compact_payload(payload: dict[str, Any]) -> dict[str, Any]:
    return _cli._compact_payload(_M, payload)


def main(argv: list[str] | None = None) -> int:
    return _cli.main(_M, argv)



def _defect_handoff(root, task_id, **kwargs):
    import _b_route_defect_routing as _defect_routing

    return _defect_routing.build_chapter6_handoff_summary(root, task_id, **kwargs)


def _evaluate_route_recovery(root: Path, task_id: str, **options: Any) -> dict[str, Any]:
    return _ch6_recovery.evaluate_chapter6_recovery(root, task_id, **options)


def _detect_route_presence(root):
    import _b_route_chapter6_gate as _ch6_gate

    return _ch6_gate.detect_b_route_presence(root, None)


if __name__ == "__main__":
    raise SystemExit(main())
