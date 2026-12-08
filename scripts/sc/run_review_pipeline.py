#!/usr/bin/env python3
"""
Run a deterministic local review pipeline with one shared run_id:
1) sc-test
2) sc-acceptance-check
3) sc-llm-review
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _bootstrap_imports() -> None:
    for candidate in (
        Path(__file__).resolve().parent,
        Path(__file__).resolve().parents[1] / "python",
    ):
        text = str(candidate)
        if text not in sys.path:
            sys.path.insert(0, text)


_bootstrap_imports()

from chapter5_semantic_reconciliation import load_task_readiness, reconciliation_path_for_task  # noqa: E402
from agent_to_agent_review import write_agent_review  # noqa: E402
from _active_task_sidecar import write_active_task_sidecar as _write_active_task_sidecar_impl  # noqa: E402
from _agent_review_policy import apply_agent_review_policy, apply_agent_review_signal  # noqa: E402
from _change_scope import classify_change_scope_between_snapshots  # noqa: E402
from _delivery_profile import (  # noqa: E402
    default_security_profile_for_delivery,
    profile_acceptance_defaults,
    profile_llm_review_defaults,
    profile_review_pipeline_defaults,
    resolve_delivery_profile,
)
from _deterministic_review import DETERMINISTIC_AGENTS  # noqa: E402
from _harness_capabilities import write_harness_capabilities  # noqa: E402
from _llm_review_cli import normalize_agent_timeout_overrides, parse_agent_timeout_overrides, resolve_agents  # noqa: E402
from _llm_review_tier import resolve_llm_review_tier_plan  # noqa: E402
from _marathon_policy import (  # noqa: E402
    apply_context_refresh_policy,
    cap_step_timeout,
    mark_wall_time_exceeded,
    refresh_diff_stats,
    wall_time_exceeded,
)
from _marathon_state import (  # noqa: E402
    build_forked_state,
    build_initial_state,
    can_retry_failed_step,
    load_marathon_state,
    mark_aborted,
    record_step_result,
    resolve_existing_out_dir,
    resume_state,
    save_marathon_state,
    step_is_already_complete,
)
from _pipeline_approval import sync_soft_approval_sidecars  # noqa: E402
from _pipeline_events import append_run_event, build_turn_id  # noqa: E402
from _pipeline_helpers import allocate_out_dir as _allocate_out_dir_impl  # noqa: E402
from _pipeline_helpers import append_step_event as _append_step_event_impl  # noqa: E402
from _pipeline_helpers import build_parser as _build_parser_impl  # noqa: E402
from _pipeline_helpers import derive_pipeline_run_type as _derive_pipeline_run_type_impl  # noqa: E402
from _pipeline_helpers import has_materialized_pipeline_steps as _has_materialized_pipeline_steps_impl  # noqa: E402
from _pipeline_helpers import load_source_run as _load_source_run_impl  # noqa: E402
from _pipeline_helpers import pipeline_latest_index_path as _pipeline_latest_index_path_impl  # noqa: E402
from _pipeline_helpers import pipeline_run_dir as _pipeline_run_dir_impl  # noqa: E402
from _pipeline_helpers import prepare_env as _prepare_env_impl  # noqa: E402
from _pipeline_helpers import run_agent_review_post_hook as _run_agent_review_post_hook_impl  # noqa: E402
from _pipeline_helpers import task_root_id as _task_root_id_impl  # noqa: E402
from _pipeline_helpers import write_latest_index as _write_latest_index_impl  # noqa: E402
from _pipeline_history import collect_recent_failure_summary  # noqa: E402
from _pipeline_plan import build_acceptance_command, build_pipeline_steps  # noqa: E402
from _pipeline_session import PipelineSession  # noqa: E402
from _pipeline_support import (  # noqa: E402
    load_existing_summary as _load_existing_summary,
    resolve_agent_review_mode as _resolve_agent_review_mode,
    run_step as _run_step,
    upsert_step as _upsert_step,
)
from _repair_approval import resolve_approval_state  # noqa: E402
from _repair_guidance import build_execution_context, build_repair_guide, render_repair_guide_markdown  # noqa: E402
from _review_pipeline_bootstrap import (  # noqa: E402
    handle_abort_request,
    initialize_pipeline_run,
    persist_chapter5_evidence,
    persist_handoff_identity,
)
from _review_pipeline_common import (  # noqa: E402
    ACCEPTANCE_PRECHECK_STEP_GROUPS as _ACCEPTANCE_PRECHECK_STEP_GROUPS,
    DIRTY_WORKTREE_CHANGED_PATHS_CEILING,
    DIRTY_WORKTREE_UNSAFE_PATHS_CEILING,
    LLM_REVIEWER_NARROW_ALLOWED_EXACT as _LLM_REVIEWER_NARROW_ALLOWED_EXACT,
    LLM_REVIEWER_NARROW_ALLOWED_PREFIXES as _LLM_REVIEWER_NARROW_ALLOWED_PREFIXES,
    PROFILE_DRIFT_CHANGED_PATHS_CEILING,
    PROFILE_DRIFT_UNSAFE_PATHS_CEILING,
    REUSE_MODES,
    TECHNICAL_DEBT_SYNC_ERROR_RC,
    bind_common_helpers,
)
from _review_pipeline_guards import bind_guard_helpers  # noqa: E402
from _review_pipeline_llm_signals import bind_llm_signal_helpers  # noqa: E402
from _review_pipeline_reuse import bind_reuse_helpers  # noqa: E402
from _review_pipeline_runner import bind_runner_helpers, run_with_chapter6_recovery_guard  # noqa: E402
from _review_pipeline_session_setup import setup_pipeline_session_and_context  # noqa: E402
from _review_pipeline_summary import bind_summary_helpers  # noqa: E402
from _risk_profile_floor import derive_delivery_profile_floor  # noqa: E402
from _summary_schema import SummarySchemaError, validate_pipeline_summary  # noqa: E402
from _taskmaster import resolve_triplet  # noqa: E402
from _technical_debt import write_low_priority_debt_artifacts  # noqa: E402
from _util import repo_root, write_json, write_text  # noqa: E402
from impact_analysis_handoff import validate_handoff  # noqa: E402


class _LiveModuleProxy:
    def __init__(self, namespace: dict[str, Any]) -> None:
        self._ns = namespace

    def __getattr__(self, name: str) -> Any:
        return self._ns[name]


_PIPE_PROXY = _LiveModuleProxy(globals())
globals().update(bind_common_helpers(_PIPE_PROXY))
globals().update(bind_summary_helpers(_PIPE_PROXY))
globals().update(bind_guard_helpers(_PIPE_PROXY))
globals().update(bind_llm_signal_helpers(_PIPE_PROXY))
globals().update(bind_reuse_helpers(_PIPE_PROXY))
globals().update(bind_runner_helpers(_PIPE_PROXY))


def build_parser() -> argparse.ArgumentParser:
    return _build_parser_impl()


def _task_root_id(task_id: str) -> str:
    return _task_root_id_impl(task_id)


def _prepare_env(run_id: str, delivery_profile: str, security_profile: str) -> None:
    _prepare_env_impl(run_id, delivery_profile, security_profile)


def _pipeline_run_dir(task_id: str, run_id: str) -> Path:
    return _pipeline_run_dir_impl(task_id, run_id)


def _pipeline_latest_index_path(task_id: str) -> Path:
    return _pipeline_latest_index_path_impl(task_id)


def _write_latest_index(*, task_id: str, run_id: str, out_dir: Path, status: str) -> None:
    _write_latest_index_impl(
        task_id=task_id, run_id=run_id, out_dir=out_dir, status=status,
        latest_index_path_fn=_pipeline_latest_index_path,
    )


def _has_materialized_pipeline_steps(summary: dict[str, Any]) -> bool:
    return _has_materialized_pipeline_steps_impl(summary)


def _derive_pipeline_run_type(summary: dict[str, Any]) -> str:
    return _derive_pipeline_run_type_impl(summary)


def _write_active_task_sidecar(*, task_id: str, run_id: str, out_dir: Path, status: str) -> tuple[Path, Path]:
    effective_status = status
    latest_path = _pipeline_latest_index_path(task_id)
    if latest_path.exists():
        try:
            latest_payload = json.loads(latest_path.read_text(encoding="utf-8"))
            if isinstance(latest_payload, dict):
                latest_status = str(latest_payload.get("status") or "").strip()
                if latest_status:
                    effective_status = latest_status
        except Exception:
            pass
    return _write_active_task_sidecar_impl(
        task_id=task_id, run_id=run_id, out_dir=out_dir,
        status=effective_status, latest_json_path=latest_path,
    )


def _allocate_out_dir(task_id: str, requested_run_id: str, *, force_new_run_id: bool, allow_overwrite: bool) -> tuple[str, Path]:
    return _allocate_out_dir_impl(
        task_id, requested_run_id, force_new_run_id=force_new_run_id,
        allow_overwrite=allow_overwrite, run_dir_fn=_pipeline_run_dir,
    )


_refresh_diff_stats = refresh_diff_stats


def _apply_runtime_policy(
    state: dict[str, Any], *, failure_threshold: int, resume_threshold: int,
    diff_lines_threshold: int, diff_categories_threshold: int,
) -> dict[str, Any]:
    return apply_context_refresh_policy(
        _refresh_diff_stats(state),
        failure_threshold=failure_threshold, resume_threshold=resume_threshold,
        diff_lines_threshold=diff_lines_threshold, diff_categories_threshold=diff_categories_threshold,
    )


def _append_step_event(
    *, out_dir: Path, task_id: str, run_id: str, turn_id: str | None, turn_seq: int | None,
    delivery_profile: str, security_profile: str, step: dict[str, Any],
) -> None:
    _append_step_event_impl(
        out_dir=out_dir, task_id=task_id, run_id=run_id, turn_id=turn_id, turn_seq=turn_seq,
        delivery_profile=delivery_profile, security_profile=security_profile, step=step,
        append_run_event_fn=append_run_event,
    )


def _run_agent_review_post_hook(*, out_dir: Path, mode: str, marathon_state: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    return _run_agent_review_post_hook_impl(
        out_dir=out_dir, mode=mode, marathon_state=marathon_state,
        write_agent_review_fn=write_agent_review, apply_agent_review_policy_fn=apply_agent_review_policy,
    )


def _load_source_run(task_id: str, selector_run_id: str | None) -> tuple[Path, dict[str, Any], dict[str, Any] | None]:
    return _load_source_run_impl(
        task_id, selector_run_id, latest_index_path=_pipeline_latest_index_path(task_id),
        resolve_existing_out_dir_fn=resolve_existing_out_dir,
        load_existing_summary_fn=_load_existing_summary, load_marathon_state_fn=load_marathon_state,
    )


def _validate_entry_gates(
    args: argparse.Namespace, task_id: str
) -> tuple[int | None, dict[str, Any] | None, dict[str, Any], str, Any]:
    import _b_route_chapter6_gate as _ch6_gate

    if _ch6_gate.STRICT_TASK_ID_RE.fullmatch(str(task_id)) is None:
        print("[sc-review-pipeline] ERROR: --task-id must be an ASCII positive integer.")
        return 2, None, {}, "", None
    b_route_gate_res: dict[str, Any] | None = None
    if not args.abort:
        b_route_gate_res = _ch6_gate.enforce_internal_script_gate(
            repo_root(), task_id, consumer="run_review_pipeline",
        )
        if not b_route_gate_res.get("ok"):
            if not b_route_gate_res.get("legacy_a_passthrough") and _maybe_block_on_disguised_defect(
                task_id, fix_through=str(getattr(args, "fix_through", "") or "P1"),
            ):
                return 12, b_route_gate_res, {}, "", None
            print(_ch6_gate.format_gate_block_message("sc-review-pipeline", b_route_gate_res))
            return 12, b_route_gate_res, {}, "", None
    readiness_ok, readiness_payload, readiness_reason = load_task_readiness(repo_root(), task_id)
    if not readiness_ok and not args.abort:
        print(
            "[sc-review-pipeline] ERROR: chapter5_readiness: "
            + readiness_reason
            + "; return to Chapter 5 before Review."
        )
        return 12, b_route_gate_res, readiness_payload, readiness_reason, None
    if bool(args.allow_overwrite) and bool(args.force_new_run_id):
        print("[sc-review-pipeline] ERROR: --allow-overwrite and --force-new-run-id are mutually exclusive.")
        return 2, b_route_gate_res, readiness_payload, readiness_reason, None
    if sum(bool(x) for x in (args.resume, args.abort, args.fork)) > 1:
        print("[sc-review-pipeline] ERROR: --resume, --abort, and --fork are mutually exclusive.")
        return 2, b_route_gate_res, readiness_payload, readiness_reason, None
    handoff = None
    if not args.abort:
        handoff = validate_handoff(
            args.frozen_context, args.impact_report, args.revision,
            repo_root=repo_root(), consumer="review", binding_evidence=args.binding_evidence,
        )
        if not handoff.ok:
            print(f"[sc-review-pipeline] ERROR: {handoff.code}: {handoff.reason}")
            return handoff.exit_code, b_route_gate_res, readiness_payload, readiness_reason, handoff
    return None, b_route_gate_res, readiness_payload, readiness_reason, handoff


def main() -> int:
    script_start_monotonic = time.monotonic()
    args = build_parser().parse_args()
    task_id = _task_root_id(args.task_id)
    if not task_id:
        print("[sc-review-pipeline] ERROR: invalid --task-id")
        return 2
    entry_rc, b_route_gate_res, readiness_payload, readiness_reason, handoff = _validate_entry_gates(args, task_id)
    if entry_rc is not None:
        return entry_rc
    requested_run_id = str(args.run_id or "").strip() or uuid.uuid4().hex
    init_rc, run_ctx = initialize_pipeline_run(
        args=args, task_id=task_id, requested_run_id=requested_run_id, pipe_mod=_PIPE_PROXY,
    )
    if init_rc is not None:
        return init_rc
    if args.abort:
        return handle_abort_request(
            args=args, run_ctx=run_ctx, task_id=task_id, readiness_reason=readiness_reason, pipe_mod=_PIPE_PROXY,
        )
    ev_rc, chapter5_evidence_path = persist_chapter5_evidence(
        args=args, task_id=task_id, out_dir=run_ctx["out_dir"], summary=run_ctx["summary"],
        readiness_payload=readiness_payload, pipe_mod=_PIPE_PROXY,
    )
    if ev_rc is not None:
        return ev_rc
    ho_rc = persist_handoff_identity(
        args=args, out_dir=run_ctx["out_dir"], handoff=handoff,
        source_handoff_identity=run_ctx["source_handoff_identity"],
    )
    if ho_rc is not None:
        return ho_rc
    setup_rc, session_bundle = setup_pipeline_session_and_context(
        args=args, run_ctx=run_ctx, task_id=task_id, chapter5_evidence_path=chapter5_evidence_path,
        readiness_payload=readiness_payload, script_start_monotonic=script_start_monotonic, pipe_mod=_PIPE_PROXY,
    )
    if setup_rc is not None:
        return setup_rc
    return run_with_chapter6_recovery_guard(
        args=args, b_route_gate_res=b_route_gate_res, task_id=task_id,
        run_ctx=run_ctx, session_bundle=session_bundle, pipe_mod=_PIPE_PROXY,
    )


if __name__ == "__main__":
    raise SystemExit(main())
