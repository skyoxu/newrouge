#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
PYTHON_DIR = REPO_ROOT / "scripts" / "python"
SC_DIR = REPO_ROOT / "scripts" / "sc"
for _candidate_dir in (PYTHON_DIR, SC_DIR):
    if str(_candidate_dir) not in sys.path:
        sys.path.insert(0, str(_candidate_dir))

from _artifact_schema import (  # noqa: E402
    ArtifactSchemaError,
    validate_local_hard_checks_execution_context_payload,
    validate_local_hard_checks_latest_index_payload,
    validate_local_hard_checks_repair_guide_payload,
    validate_pipeline_execution_context_payload,
    validate_pipeline_latest_index_payload,
    validate_pipeline_repair_guide_payload,
)
from _failure_taxonomy import classify_run_failure  # noqa: E402
from _pipeline_helpers import derive_pipeline_run_type  # noqa: E402
from _pipeline_history import collect_recent_failure_summary  # noqa: E402
from _chapter6_recovery_common import (  # noqa: E402
    compact_recommendation_fields,
    candidate_commands as build_candidate_commands,
    extract_bottleneck_fields,
    forbidden_commands as build_forbidden_commands,
    recommended_command as build_recommended_command,
)
from _repair_approval import resolve_approval_state  # noqa: E402
from _summary_schema import (  # noqa: E402
    SummarySchemaError,
    validate_local_hard_checks_summary,
    validate_pipeline_summary,
)

from functools import partial as _bind_inspection
import _inspect_run_paths as _inspect_paths
import _inspect_run_sidecars as _inspect_sidecars
import _inspect_run_hints as _inspect_hints
import _inspect_run_inspection as _inspect_inspection
import _inspect_run_cli as _inspect_cli
from _plan_mvg_runtime import _LiveModuleProxy


_M = _LiveModuleProxy()
_M.bind(globals())

_REPAIR_GUIDE_ACTION_MAP: dict[str, str] = {
    "approval-fork-approved": "fork",
    "approval-fork-denied": "resume",
    "approval-fork-pending": "pause",
    "approval-fork-invalid": "inspect",
    "chapter6-route-run-6-8": "needs-fix-fast",
    "chapter6-route-fix-deterministic": "fix-and-resume",
    "chapter6-route-repo-noise": "inspect",
    "chapter6-route-inspect-first": "inspect",
}


_join_command = _bind_inspection(_inspect_paths._join_command, _M)
_local_hard_check_candidate_commands = _bind_inspection(_inspect_paths._local_hard_check_candidate_commands, _M)
_to_posix = _bind_inspection(_inspect_paths._to_posix, _M)


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON payload must be an object: {path}")
    return payload


_load_json_soft = _bind_inspection(_inspect_paths._load_json_soft, _M)


def _load_jsonl_soft(path: Path | None) -> list[dict[str, Any]]:
    if path is None or not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            text = line.strip()
            if not text:
                continue
            try:
                payload = json.loads(text)
            except Exception:
                continue
            if isinstance(payload, dict):
                rows.append(payload)
    except Exception:
        return []
    return rows


_normalize_legacy_pipeline_summary = _bind_inspection(_inspect_paths._normalize_legacy_pipeline_summary, _M)
_normalize_sidecar_payload = _bind_inspection(_inspect_paths._normalize_sidecar_payload, _M)
_resolve_path = _bind_inspection(_inspect_paths._resolve_path, _M)
_bundle_root_from_latest = _bind_inspection(_inspect_paths._bundle_root_from_latest, _M)
_detect_kind = _bind_inspection(_inspect_paths._detect_kind, _M)
_latest_candidates = _bind_inspection(_inspect_paths._latest_candidates, _M)
_looks_like_dry_run_pipeline_summary = _bind_inspection(_inspect_paths._looks_like_dry_run_pipeline_summary, _M)
_latest_candidate_priority = _bind_inspection(_inspect_paths._latest_candidate_priority, _M)
_resolve_latest_path = _bind_inspection(_inspect_paths._resolve_latest_path, _M)
_validate_latest = _bind_inspection(_inspect_paths._validate_latest, _M)
_validate_execution_context = _bind_inspection(_inspect_paths._validate_execution_context, _M)
_validate_repair_guide = _bind_inspection(_inspect_paths._validate_repair_guide, _M)
_validate_summary = _bind_inspection(_inspect_paths._validate_summary, _M)
_default_sidecar_paths = _bind_inspection(_inspect_paths._default_sidecar_paths, _M)
_sidecar_paths = _bind_inspection(_inspect_sidecars._sidecar_paths, _M)
_has_run_completed_event = _bind_inspection(_inspect_sidecars._has_run_completed_event, _M)
_summarize_run_events = _bind_inspection(_inspect_sidecars._summarize_run_events, _M)
_resolve_artifact_root = _bind_inspection(_inspect_sidecars._resolve_artifact_root, _M)
_collect_sidecars = _bind_inspection(_inspect_sidecars._collect_sidecars, _M)
_extract_latest_summary_signals = _bind_inspection(_inspect_sidecars._extract_latest_summary_signals, _M)
_resolve_approval = _bind_inspection(_inspect_sidecars._resolve_approval, _M)
_derive_chapter6_hints = _bind_inspection(_inspect_hints._derive_chapter6_hints, _M)
_derive_recommended_action_why = _bind_inspection(_inspect_hints._derive_recommended_action_why, _M)
_merge_candidate_commands = _bind_inspection(_inspect_hints._merge_candidate_commands, _M)
_repair_guide_recommendation = _bind_inspection(_inspect_hints._repair_guide_recommendation, _M)
_local_hard_check_recommendation = _bind_inspection(_inspect_hints._local_hard_check_recommendation, _M)


def _apply_live_recovery_recommendation(artifact_root, inspected_tid, out_dir, failure, payload):
    if inspected_tid:
        import _b_route_chapter6_gate as _ch6_gate
        import _b_route_chapter6_recovery as _ch6_recovery

        presence = _ch6_gate.detect_b_route_presence(artifact_root, inspected_tid or None)
        if presence.get("should_enforce_gate"):
            rec_eval = _ch6_recovery.evaluate_chapter6_recovery(
                artifact_root,
                inspected_tid,
                run_dir=out_dir,
                operation="inspect",
                recommendation_only=True,
                consumer="inspect_run",
            )
            if not rec_eval.get("legacy_a_passthrough"):
                payload["b_route_recovery"] = rec_eval
                payload["runtime_verified"] = False
                payload["default_b_enabled"] = False
                if not rec_eval.get("ok"):
                    block_msg = _ch6_recovery.format_recovery_block_message("inspect-run", rec_eval)
                    failure["code"] = "b-route-gate-blocked"
                    failure["message"] = block_msg
                    failure["severity"] = "hard"
                    payload["status"] = "fail"
                    payload["recommended_action"] = "blocked-by-b-route-gate"
                    payload["recommended_command"] = ""
                    payload["recommended_action_why"] = block_msg
                    payload["reason_code"] = rec_eval.get("reason_code")
                    payload["return_stage"] = rec_eval.get("return_stage")
                    payload["resume_ref"] = rec_eval.get("resume_ref")
                    hints_copy = dict(payload.get("chapter6_hints") or {})
                    hints_copy["next_action"] = "blocked-by-b-route-gate"
                    hints_copy["blocked_by"] = "b_route_chapter6_gate"
                    hints_copy["can_skip_6_7"] = False
                    hints_copy["can_go_to_6_8"] = False
                    hints_copy["rerun_forbidden"] = True
                    payload["chapter6_hints"] = hints_copy



def inspect_run_artifacts(
    *,
    repo_root: Path,
    latest: str = "",
    kind: str = "",
    task_id: str = "",
    run_id: str = "",
) -> tuple[int, dict[str, Any]]:
    return _inspect_inspection.inspect_run_artifacts(
        _M, repo_root=repo_root, latest=latest, kind=kind, task_id=task_id, run_id=run_id,
    )


def build_parser() -> argparse.ArgumentParser:
    return _inspect_cli.build_parser(_M)
_render_recommendation_only = _bind_inspection(_inspect_cli._render_recommendation_only, _M)
_compact_recommendation_payload = _bind_inspection(_inspect_cli._compact_recommendation_payload, _M)


def main(argv: list[str] | None = None) -> int:
    return _inspect_cli.main(_M, argv)


if __name__ == "__main__":
    raise SystemExit(main())
