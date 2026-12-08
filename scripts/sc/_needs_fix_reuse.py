#!/usr/bin/env python3
"""Deterministic reuse, clean-skip, and unknown stop-loss helpers for sc-needs-fix-fast."""

from __future__ import annotations

import json
from functools import wraps
from pathlib import Path
from typing import Any


def _bind(fn: Any, nf: Any) -> Any:
    @wraps(fn)
    def _wrapped(*args: Any, **kwargs: Any) -> Any:
        return fn(*args, nf=nf, **kwargs)

    return _wrapped


def _compute_git_delta_scope(execution_context: dict[str, Any], *, nf: Any) -> tuple[bool, dict[str, Any]]:
    current_git = nf.current_git_fingerprint()
    previous_git = execution_context.get("git") if isinstance(execution_context.get("git"), dict) else {}
    previous_status = sorted([str(line).rstrip() for line in (previous_git.get("status_short") or []) if str(line).strip()])
    current_status = sorted([str(line).rstrip() for line in (current_git.get("status_short") or []) if str(line).strip()])
    exact_git_match = (
        str(previous_git.get("head") or "").strip() == str(current_git.get("head") or "").strip()
        and previous_status == current_status
    )
    change_scope = (
        {"deterministic_strategy": "reuse-latest", "changed_paths": [], "unsafe_paths": []}
        if exact_git_match
        else nf.classify_change_scope_between_snapshots(previous_git=previous_git, current_git=current_git)
    )
    return exact_git_match, change_scope


def _load_valid_pipeline_reuse_inputs(
    *,
    task_id: str,
    delivery_profile: str | None,
    security_profile: str,
    nf: Any,
) -> tuple[dict[str, Any], Path, Path, Path, dict[str, Any], dict[str, Any]] | None:
    latest_payload, latest_out_dir, summary_file, execution_context_file = nf._resolve_latest_pipeline_files(task_id)
    if str(latest_payload.get("status") or "").strip().lower() != "ok":
        return None
    if latest_out_dir is None or not latest_out_dir.exists():
        return None
    if summary_file is None or not summary_file.exists():
        return None
    if execution_context_file is None or not execution_context_file.exists():
        return None
    summary = nf.read_json(summary_file)
    execution_context = nf.read_json(execution_context_file)
    if str(summary.get("status") or "").strip().lower() != "ok":
        return None
    if delivery_profile is not None and str(execution_context.get("delivery_profile") or "").strip().lower() != str(delivery_profile).strip().lower():
        return None
    if str(execution_context.get("security_profile") or "").strip().lower() != str(security_profile).strip().lower():
        return None
    return latest_payload, latest_out_dir, summary_file, execution_context_file, summary, execution_context


def _write_reused_deterministic_step(
    *,
    task_id: str,
    latest_payload: dict[str, Any],
    latest_out_dir: Path,
    summary_file: Path,
    execution_context_file: Path,
    exact_git_match: bool,
    change_scope: dict[str, Any],
    planned_cmd: list[str],
    out_dir: Path,
    script_start: float,
    budget_min: int,
    nf: Any,
) -> dict[str, Any]:
    remaining_before = nf.remain_sec(script_start, budget_min)
    log_file = out_dir / "pipeline-deterministic.log"
    header = (
        "[needs-fix-fast] reused latest deterministic pipeline artifacts"
        if exact_git_match
        else "[needs-fix-fast] reused latest deterministic pipeline artifacts after docs-only delta"
    )
    nf.write_text(
        log_file,
        "\n".join(
            [
                header,
                f"task_id={task_id}",
                f"run_id={str(latest_payload.get('run_id') or '').strip()}",
                f"summary_file={summary_file}",
                f"execution_context_file={execution_context_file}",
                f"change_scope_strategy={str(change_scope.get('deterministic_strategy') or '').strip()}",
                f"changed_paths={json.dumps(change_scope.get('changed_paths') or [], ensure_ascii=False)}",
                f"SC_REVIEW_PIPELINE status=ok out={latest_out_dir}",
            ]
        )
        + "\n",
    )
    return {
        "name": "pipeline-deterministic",
        "status": "reused",
        "rc": 0,
        "duration_sec": 0.0,
        "remaining_before_sec": int(max(0, remaining_before)),
        "remaining_after_sec": int(nf.remain_sec(script_start, budget_min)),
        "cmd": planned_cmd,
        "log_file": str(log_file),
        "reported_out_dir": str(latest_out_dir),
        "summary_file": str(summary_file),
        "reused_run_id": str(latest_payload.get("run_id") or "").strip(),
        "reuse_reason": "latest_successful_deterministic_pipeline"
        if exact_git_match
        else "latest_successful_deterministic_pipeline_docs_only_delta",
    }


def try_reuse_latest_deterministic_step(
    *,
    task_id: str,
    delivery_profile: str | None = None,
    security_profile: str,
    skip_sc_test: bool,
    planned_cmd: list[str],
    out_dir: Path,
    script_start: float,
    budget_min: int,
    nf: Any,
) -> dict[str, Any] | None:
    loaded = _load_valid_pipeline_reuse_inputs(
        task_id=task_id, delivery_profile=delivery_profile, security_profile=security_profile, nf=nf
    )
    if loaded is None:
        return None
    latest_payload, latest_out_dir, summary_file, execution_context_file, summary, execution_context = loaded

    current_git = nf.current_git_fingerprint()
    exact_git_match = nf._git_snapshot_matches(execution_context)
    change_scope = (
        {"deterministic_strategy": "reuse-latest", "changed_paths": []}
        if exact_git_match
        else nf.classify_change_scope_between_snapshots(
            previous_git=execution_context.get("git") if isinstance(execution_context.get("git"), dict) else {},
            current_git=current_git,
        )
    )
    if not exact_git_match and str(delivery_profile or "").strip().lower() == "standard":
        return None
    if not exact_git_match and str(change_scope.get("deterministic_strategy") or "").strip() != "reuse-latest":
        return None
    if nf._step_status(summary, "sc-acceptance-check") != "ok":
        return None
    test_status = nf._step_status(summary, "sc-test")
    if skip_sc_test and test_status not in {"", "ok", "skipped"}:
        return None
    if not skip_sc_test and test_status != "ok":
        return None
    return _write_reused_deterministic_step(
        task_id=task_id, latest_payload=latest_payload, latest_out_dir=latest_out_dir,
        summary_file=summary_file, execution_context_file=execution_context_file,
        exact_git_match=exact_git_match, change_scope=change_scope, planned_cmd=planned_cmd,
        out_dir=out_dir, script_start=script_start, budget_min=budget_min, nf=nf,
    )


def _load_clean_pipeline_candidate(
    *,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    nf: Any,
) -> tuple[dict[str, Any], Path, Path, Path, dict[str, Any]] | None:
    latest_payload = nf.resolve_latest_pipeline_payload(task_id)
    latest_out_dir = Path(str(latest_payload.get("latest_out_dir") or "").strip()) if latest_payload else None
    summary_file = Path(str(latest_payload.get("summary_path") or "").strip()) if latest_payload else None
    execution_context_file = Path(str(latest_payload.get("execution_context_path") or "").strip()) if latest_payload else None
    if not latest_out_dir or not latest_out_dir.exists() or not summary_file or not summary_file.exists() or not execution_context_file or not execution_context_file.exists():
        return None
    summary = nf.read_json(summary_file)
    execution_context = nf.read_json(execution_context_file)
    if not summary or not execution_context or str(summary.get("status") or "").strip().lower() != "ok":
        return None
    if str(execution_context.get("delivery_profile") or "").strip().lower() != str(delivery_profile).strip().lower():
        return None
    if str(execution_context.get("security_profile") or "").strip().lower() != str(security_profile).strip().lower():
        return None
    if nf._step_status(summary, "sc-test") != "ok" or nf._step_status(summary, "sc-acceptance-check") != "ok" or nf._step_status(summary, "sc-llm-review") != "ok":
        return None
    llm_step = nf.find_pipeline_step_dict(summary, "sc-llm-review")
    llm_summary_raw = str(llm_step.get("summary_file") or "").strip()
    llm_summary_path = Path(llm_summary_raw).resolve() if llm_summary_raw else None
    if llm_summary_path is None or not llm_summary_path.exists():
        return None
    verdicts = nf.parse_llm_verdicts(llm_summary_path)
    if not verdicts or any(verdict != "OK" for verdict in verdicts.values()):
        return None
    agent_review = nf.read_json(latest_out_dir / "agent-review.json")
    if str(agent_review.get("review_verdict") or "").strip().lower() in {"needs-fix", "block"}:
        return None
    return latest_payload, latest_out_dir, summary_file, execution_context_file, execution_context


def try_skip_when_latest_pipeline_already_clean(
    *,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    out_dir: Path,
    script_start: float,
    budget_min: int,
    nf: Any,
) -> dict[str, Any] | None:
    candidate = _load_clean_pipeline_candidate(
        task_id=task_id, delivery_profile=delivery_profile, security_profile=security_profile, nf=nf
    )
    if candidate is None:
        return None
    latest_payload, latest_out_dir, summary_file, execution_context_file, execution_context = candidate
    exact_git_match, change_scope = _compute_git_delta_scope(execution_context, nf=nf)
    if not exact_git_match and str(change_scope.get("deterministic_strategy") or "").strip() != "reuse-latest":
        return None

    remaining_before = nf.remain_sec(script_start, budget_min)
    log_file = out_dir / "pipeline-clean-skip.log"
    header = (
        "[needs-fix-fast] latest pipeline already clean; skipping rerun"
        if exact_git_match
        else "[needs-fix-fast] latest pipeline already clean after non-task doc delta; skipping rerun"
    )
    nf.write_text(
        log_file,
        "\n".join(
            [
                header,
                f"task_id={task_id}",
                f"run_id={str(latest_payload.get('run_id') or '').strip()}",
                f"summary_file={summary_file}",
                f"execution_context_file={execution_context_file}",
                f"change_scope_strategy={str(change_scope.get('deterministic_strategy') or '').strip()}",
                f"changed_paths={json.dumps(change_scope.get('changed_paths') or [], ensure_ascii=False)}",
                f"SC_NEEDS_FIX_FAST status=ok out={out_dir}",
            ]
        )
        + "\n",
    )
    return {
        "name": "pipeline-clean-skip",
        "status": "reused",
        "rc": 0,
        "duration_sec": 0.0,
        "remaining_before_sec": int(max(0, remaining_before)),
        "remaining_after_sec": int(nf.remain_sec(script_start, budget_min)),
        "cmd": [],
        "log_file": str(log_file),
        "reported_out_dir": str(latest_out_dir),
        "summary_file": str(summary_file),
        "reused_run_id": str(latest_payload.get("run_id") or "").strip(),
        "reuse_reason": "latest_pipeline_already_clean" if exact_git_match else "latest_pipeline_already_clean_docs_only_delta",
        "change_scope": change_scope,
    }


def try_stop_when_latest_llm_unknown_without_anchor_fix(
    *,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    out_dir: Path,
    script_start: float,
    budget_min: int,
    nf: Any,
) -> dict[str, Any] | None:
    latest_payload, latest_out_dir, summary_file, execution_context_file = nf._resolve_latest_pipeline_files(task_id)
    if latest_out_dir is None or summary_file is None or execution_context_file is None:
        return None
    if not latest_out_dir.exists() or not summary_file.exists() or not execution_context_file.exists():
        return None
    summary = nf.read_json(summary_file)
    execution_context = nf.read_json(execution_context_file)
    if not summary or not execution_context:
        return None
    if str(execution_context.get("delivery_profile") or "").strip().lower() != str(delivery_profile).strip().lower():
        return None
    if str(execution_context.get("security_profile") or "").strip().lower() != str(security_profile).strip().lower():
        return None
    if nf._step_status(summary, "sc-test") != "ok" or nf._step_status(summary, "sc-acceptance-check") != "ok":
        return None
    llm_step = nf.find_pipeline_step_dict(summary, "sc-llm-review")
    if not llm_step or not nf._llm_summary_unknown_only(llm_step=llm_step):
        return None
    _exact_git_match, change_scope = _compute_git_delta_scope(execution_context, nf=nf)
    changed_paths = [str(item or "").strip() for item in list(change_scope.get("changed_paths") or []) if str(item or "").strip()]
    if nf._changed_paths_hit_reviewer_anchors(changed_paths):
        return None
    remaining_before = nf.remain_sec(script_start, budget_min)
    log_file = out_dir / "llm-unknown-stop-loss.log"
    nf.write_text(
        log_file,
        "\n".join(
            [
                "[needs-fix-fast] latest pipeline only reported llm unknown/timeout and current edits do not hit reviewer anchors; stop before rerun",
                f"task_id={task_id}",
                f"run_id={str(latest_payload.get('run_id') or '').strip()}",
                f"summary_file={summary_file}",
                f"execution_context_file={execution_context_file}",
                f"changed_paths={json.dumps(changed_paths, ensure_ascii=False)}",
                "SC_NEEDS_FIX_FAST status=indeterminate",
            ]
        )
        + "\n",
    )
    return {
        "name": "pipeline-llm-unknown-stop-loss",
        "status": "reused",
        "rc": 0,
        "duration_sec": 0.0,
        "remaining_before_sec": int(max(0, remaining_before)),
        "remaining_after_sec": int(nf.remain_sec(script_start, budget_min)),
        "cmd": [],
        "log_file": str(log_file),
        "reported_out_dir": str(latest_out_dir),
        "summary_file": str(summary_file),
        "reused_run_id": str(latest_payload.get("run_id") or "").strip(),
        "reuse_reason": "latest_llm_unknown_without_anchor_fix",
        "change_scope": change_scope,
    }


def bind_reuse_helpers(nf: Any) -> dict[str, Any]:
    return {
        "try_reuse_latest_deterministic_step": _bind(try_reuse_latest_deterministic_step, nf),
        "try_skip_when_latest_pipeline_already_clean": _bind(try_skip_when_latest_pipeline_already_clean, nf),
        "try_stop_when_latest_llm_unknown_without_anchor_fix": _bind(try_stop_when_latest_llm_unknown_without_anchor_fix, nf),
    }
