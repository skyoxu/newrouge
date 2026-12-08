#!/usr/bin/env python3
"""Summary metadata, artifact snapshots, preflight checks, and approval helpers."""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any

from _review_pipeline_common import (
    ACCEPTANCE_PRECHECK_STEP_GROUPS,
    REUSE_MODES,
    read_json,
    utc_now_iso,
)


def normalize_cmd_for_reuse(cmd: list[str]) -> list[str]:
    out: list[str] = []
    idx = 0
    while idx < len(cmd):
        token = str(cmd[idx])
        if token == "--run-id":
            idx += 2
            continue
        out.append(token)
        idx += 1
    return out


def extract_acceptance_only_groups(cmd: list[str]) -> list[str]:
    for idx, token in enumerate(cmd):
        if str(token) == "--only" and idx + 1 < len(cmd):
            return [part.strip() for part in str(cmd[idx + 1]).split(",") if part.strip()]
    return []


def acceptance_summary_covers_planned_groups(*, summary_path: Path | None, planned_cmd: list[str]) -> bool:
    planned_groups = extract_acceptance_only_groups(planned_cmd)
    if not planned_groups or summary_path is None or not summary_path.exists():
        return False
    payload = read_json(summary_path)
    if str(payload.get("status") or "").strip().lower() != "ok":
        return False
    steps = payload.get("steps") if isinstance(payload.get("steps"), list) else []
    step_map = {
        str(step.get("name") or "").strip(): step
        for step in steps
        if isinstance(step, dict) and str(step.get("name") or "").strip()
    }
    required_steps: list[str] = []
    for group in planned_groups:
        required_steps.extend(ACCEPTANCE_PRECHECK_STEP_GROUPS.get(group) or [])
    for step_name in required_steps:
        step = step_map.get(step_name)
        if not isinstance(step, dict):
            return False
        if str(step.get("status") or "").strip().lower() != "ok" or int(step.get("rc") or 0) != 0:
            return False
    return True


def snapshot_directory(*, source_dir: Path, target_dir: Path) -> tuple[str, str]:
    if target_dir.exists():
        shutil.rmtree(target_dir)
    shutil.copytree(source_dir, target_dir)
    summary_path = target_dir / "summary.json"
    return str(target_dir), str(summary_path) if summary_path.exists() else ""


def snapshot_step_artifacts(*, step: dict[str, Any], out_dir: Path, step_name: str) -> tuple[str, str]:
    source_dir_raw = str(step.get("reported_out_dir") or "").strip()
    source_summary_raw = str(step.get("summary_file") or "").strip()
    target_dir = out_dir / "child-artifacts" / step_name
    if source_dir_raw and Path(source_dir_raw).is_dir():
        return snapshot_directory(source_dir=Path(source_dir_raw), target_dir=target_dir)
    if source_summary_raw and Path(source_summary_raw).is_file():
        target_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(source_summary_raw), target_dir / "summary.json")
        return str(target_dir), str(target_dir / "summary.json")
    return "", ""


def derive_summary_reason(summary: dict[str, Any], *, pipe_mod: Any) -> str:
    explicit_reason = str(summary.get("reason") or "").strip()
    if explicit_reason.startswith("rerun_blocked:"):
        return explicit_reason
    status = str(summary.get("status") or "").strip().lower()
    run_type = pipe_mod._derive_pipeline_run_type(summary)
    if run_type == "planned-only" and str(summary.get("finished_at_utc") or "").strip():
        return "planned_only_incomplete"
    steps = summary.get("steps") if isinstance(summary.get("steps"), list) else []
    failed_step = next(
        (
            str(step.get("name") or "").strip()
            for step in steps
            if isinstance(step, dict) and str(step.get("status") or "").strip().lower() == "fail"
        ),
        "",
    )
    if status == "fail":
        return f"step_failed:{failed_step}" if failed_step else "pipeline_failed"
    if any(isinstance(step, dict) and str(step.get("status") or "").strip().lower() == "planned" for step in steps):
        return "in_progress"
    return "pipeline_clean"


def set_reuse_mode(summary: dict[str, Any], mode: str) -> None:
    current = str(summary.get("reuse_mode") or "none").strip().lower() or "none"
    next_mode = str(mode or "").strip().lower()
    if next_mode not in REUSE_MODES:
        next_mode = "none"
    if current == "none":
        summary["reuse_mode"] = next_mode
        return
    if current == next_mode:
        summary["reuse_mode"] = current
        return
    summary["reuse_mode"] = "mixed-reuse"


def collect_pipeline_step_duration_summary(summary: dict[str, Any]) -> dict[str, Any]:
    steps = summary.get("steps") if isinstance(summary.get("steps"), list) else []
    totals: dict[str, float] = {}
    counts: dict[str, int] = {}
    for step in steps:
        if not isinstance(step, dict):
            continue
        step_name = str(step.get("name") or "").strip()
        duration_raw = step.get("duration_sec")
        if not step_name or not isinstance(duration_raw, (int, float)) or isinstance(duration_raw, bool):
            continue
        duration = round(max(0.0, float(duration_raw)), 3)
        totals[step_name] = round(totals.get(step_name, 0.0) + duration, 3)
        counts[step_name] = counts.get(step_name, 0) + 1
    if not totals:
        return {}
    avg = {key: round(totals[key] / max(1, counts.get(key, 1)), 3) for key in sorted(totals)}
    dominant = max(sorted(totals.items()), key=lambda item: (item[1], item[0]))[0]
    return {
        "step_duration_totals": {key: totals[key] for key in sorted(totals)},
        "step_duration_avg": avg,
        "dominant_cost_phase": dominant,
    }


def first_failed_step_name(summary: dict[str, Any]) -> str:
    steps = summary.get("steps") if isinstance(summary.get("steps"), list) else []
    for step in steps:
        if isinstance(step, dict) and str(step.get("status") or "").strip().lower() == "fail":
            step_name = str(step.get("name") or "").strip()
            if step_name:
                return step_name
    return ""


def derive_summary_recommendation(summary: dict[str, Any]) -> tuple[str, str]:
    status = str(summary.get("status") or "").strip().lower()
    reason = str(summary.get("reason") or "").strip().lower()
    failed_step = first_failed_step_name(summary)

    if reason in {"pipeline_clean", "pipeline_ok"} or status == "ok":
        return "continue", "Pipeline is green; continue the task or move to the next planned step."
    if reason == "planned_only_incomplete":
        return "rerun", "The latest bundle is planned-only evidence, not a completed producer run; start a fresh real run before continuing Chapter 6."
    if reason.startswith(("rerun_blocked:chapter6_route_run_6_8", "rerun_blocked:deterministic_green_llm_not_clean", "rerun_blocked:repeat_review_needs_fix")):
        return "needs-fix-fast", "Deterministic evidence is already green; continue with the narrow Needs Fix closure path instead of reopening a full rerun."
    if reason.startswith("rerun_blocked:chapter6_route_fix_deterministic"):
        return "fix-and-resume", "Chapter 6 routing says a deterministic root cause still blocks progress; fix that first, then resume."
    if reason.startswith((
        "rerun_blocked:chapter6_route_inspect_first",
        "rerun_blocked:chapter6_route_repo_noise_stop",
        "rerun_blocked:repeat_deterministic_failure",
        "rerun_blocked:dirty_worktree_",
        "rerun_blocked:profile_drift_change_scope_ceiling",
    )):
        return "inspect", "The latest run is blocked by a rerun guard or repo-noise classification; inspect the current artifacts before paying for another rerun."
    if reason == "in_progress" or status == "running":
        return "resume", "The pipeline is still in progress; resume or inspect the latest run instead of starting a fresh one."
    if reason.startswith("step_failed:") or failed_step:
        step_label = failed_step or str(reason.split(":", 1)[1] if ":" in reason else "").strip()
        if step_label:
            return "fix-and-resume", f"The pipeline failed at {step_label}; fix that deterministic root cause first, then resume."
        return "fix-and-resume", "The pipeline failed at a deterministic step; fix that root cause first, then resume."
    if status == "aborted":
        return "inspect", "The run was aborted; inspect the latest bundle and decide whether to resume or rerun."
    return "rerun", "The latest pipeline bundle is not clean; inspect the failure and rerun the appropriate task entrypoint."


def refresh_summary_meta(summary: dict[str, Any], *, script_start_monotonic: float, pipe_mod: Any) -> None:
    if not str(summary.get("started_at_utc") or "").strip():
        summary["started_at_utc"] = utc_now_iso()
    run_type = pipe_mod._derive_pipeline_run_type(summary)
    summary["run_type"] = run_type
    if run_type == "planned-only" and str(summary.get("finished_at_utc") or "").strip():
        summary["status"] = "fail"
    summary["elapsed_sec"] = int(max(0.0, time.monotonic() - script_start_monotonic))
    summary["reason"] = derive_summary_reason(summary, pipe_mod=pipe_mod)
    current_reuse = str(summary.get("reuse_mode") or "none").strip().lower() or "none"
    summary["reuse_mode"] = current_reuse if current_reuse in REUSE_MODES else "none"
    duration_summary = collect_pipeline_step_duration_summary(summary)
    if duration_summary:
        summary.update(duration_summary)
    else:
        summary.pop("step_duration_totals", None)
        summary.pop("step_duration_avg", None)
        summary.pop("dominant_cost_phase", None)
    recommended_action, recommended_action_why = derive_summary_recommendation(summary)
    summary["recommended_action"] = recommended_action
    summary["recommended_action_why"] = recommended_action_why


def run_cli_capability_preflight(
    *,
    out_dir: Path,
    step_name: str,
    cmd: list[str],
    timeout_sec: int = 120,
    pipe_mod: Any,
) -> dict[str, Any] | None:
    if len(cmd) < 4:
        return None
    script = str(cmd[3]).replace("\\", "/")
    if script not in {"scripts/sc/test.py", "scripts/sc/acceptance_check.py", "scripts/sc/llm_review.py"}:
        return None
    from _util import repo_root, run_cmd

    preflight_cmd = [*cmd, "--self-check"]
    rc, out = run_cmd(preflight_cmd, cwd=repo_root(), timeout_sec=timeout_sec)
    log_path = out_dir / f"cli-preflight-{step_name}.log"
    pipe_mod.write_text(log_path, out)
    if rc == 0:
        return None
    return {
        "name": step_name,
        "cmd": preflight_cmd,
        "rc": rc,
        "status": "fail",
        "log": str(log_path),
        "reported_out_dir": "",
        "summary_file": "",
    }


def latest_tdd_stage_summary(*, task_id: str, stage: str, pipe_mod: Any) -> tuple[Path | None, dict[str, Any]]:
    logs_root = pipe_mod.repo_root() / "logs" / "ci"
    if not logs_root.exists():
        return None, {}
    candidates = sorted(logs_root.glob("*/sc-build-tdd/summary.json"), key=lambda item: item.stat().st_mtime, reverse=True)
    for candidate in candidates:
        payload = read_json(candidate)
        task_meta = payload.get("task") if isinstance(payload.get("task"), dict) else {}
        payload_task_id = str(task_meta.get("task_id") or payload.get("task_id") or "").strip()
        if payload_task_id == str(task_id).strip() and str(payload.get("stage") or "").strip() == stage:
            return candidate, payload
    return None, {}


def run_review_prerequisite_check(*, out_dir: Path, task_id: str, pipe_mod: Any) -> dict[str, Any] | None:
    summary_path, payload = pipe_mod._latest_tdd_stage_summary(task_id=task_id, stage="refactor")
    if summary_path is not None and str(payload.get("status") or "").strip() == "ok":
        return None
    log_path = out_dir / "sc-build-tdd-refactor-preflight.log"
    reason = "missing_refactor_summary" if summary_path is None else "refactor_stage_not_ok"
    lines = [
        f"SC_REVIEW_PREREQUISITE status=fail reason={reason}",
        f"summary_path: {summary_path}" if summary_path is not None else "summary_path: (missing)",
    ]
    if summary_path is not None:
        lines.append(f"status: {str(payload.get('status') or '').strip() or '(missing)'}")
    lines.append("error: latest refactor-stage sc-build-tdd summary must exist and be ok before running review pipeline")
    pipe_mod.write_text(log_path, "\n".join(lines) + "\n")
    return {
        "name": "sc-build-tdd-refactor-preflight",
        "cmd": ["internal:review_prerequisite_check"],
        "rc": 1,
        "status": "fail",
        "log": str(log_path),
        "reported_out_dir": "",
        "summary_file": str(summary_path) if summary_path is not None else "",
    }


def approval_block_message(*, action: str, approval: dict[str, Any]) -> str:
    status = str(approval.get("status") or "").strip().lower()
    if action == "resume" and status == "pending":
        return "fork approval is pending; pause recovery until approval is approved or denied."
    if action == "resume" and status == "approved":
        return "fork approval is approved; resume is blocked, use --fork."
    if action == "fork" and status == "denied":
        return "fork approval was denied; fork is blocked, use --resume instead."
    if action in {"resume", "fork"} and status in {"invalid", "mismatched"}:
        return "approval sidecars are invalid or mismatched; inspect the approval artifacts before continuing."
    if action == "fork" and status == "pending":
        return "fork approval is pending; wait for approval before using --fork."
    return ""


def enforce_approval_contract(
    *,
    action: str,
    source_out_dir: Path,
    source_execution_context: dict[str, Any] | None,
    pipe_mod: Any,
) -> tuple[bool, str]:
    execution_approval: dict[str, Any] = {}
    if isinstance(source_execution_context, dict) and isinstance(source_execution_context.get("approval"), dict):
        execution_approval = source_execution_context.get("approval") or {}
    approval = pipe_mod.resolve_approval_state(out_dir=source_out_dir, approval_state=execution_approval)
    if str(approval.get("required_action") or "").strip().lower() != "fork":
        return False, ""
    status = str(approval.get("status") or "").strip().lower()
    if action == "resume" and status in {"pending", "approved", "invalid", "mismatched"}:
        return True, approval_block_message(action=action, approval=approval)
    if action == "fork" and status in {"pending", "denied", "invalid", "mismatched"}:
        return True, approval_block_message(action=action, approval=approval)
    return False, ""


def maybe_block_on_disguised_defect(
    task_id: str,
    *,
    run_dir: Path | None = None,
    recovery_result: dict[str, Any] | None = None,
    fix_through: str = "P1",
    pipe_mod: Any,
) -> bool:
    import _b_route_defect_routing as _defect_routing

    norm_ft = str(fix_through or "P1").strip().upper()
    if norm_ft not in {"P1", "P2", "P3"}:
        norm_ft = "P1"
    defect_res = _defect_routing.evaluate_defect_routing(
        pipe_mod.repo_root(),
        task_id,
        run_dir=run_dir,
        recovery_result=recovery_result,
        fix_through=norm_ft,
    )
    if defect_res.get("defect_class") == "disguised_definition_change":
        print(
            "[sc-review-pipeline] BLOCKED by b-route-defect-routing: "
            f"reason_code={defect_res.get('reason_code')} "
            f"return_stage={defect_res.get('return_stage')} "
            f"reason={defect_res.get('reason')}"
        )
        return True
    return False


def bind_summary_helpers(pipe_mod: Any) -> dict[str, Any]:
    return {
        "_normalize_cmd_for_reuse": normalize_cmd_for_reuse,
        "_extract_acceptance_only_groups": extract_acceptance_only_groups,
        "_acceptance_summary_covers_planned_groups": acceptance_summary_covers_planned_groups,
        "_snapshot_directory": snapshot_directory,
        "_snapshot_step_artifacts": snapshot_step_artifacts,
        "_derive_summary_reason": lambda summary: derive_summary_reason(summary, pipe_mod=pipe_mod),
        "_set_reuse_mode": set_reuse_mode,
        "_collect_pipeline_step_duration_summary": collect_pipeline_step_duration_summary,
        "_first_failed_step_name": first_failed_step_name,
        "_derive_summary_recommendation": derive_summary_recommendation,
        "_refresh_summary_meta": lambda summary, *, script_start_monotonic: refresh_summary_meta(
            summary, script_start_monotonic=script_start_monotonic, pipe_mod=pipe_mod
        ),
        "_run_cli_capability_preflight": lambda **kw: run_cli_capability_preflight(**kw, pipe_mod=pipe_mod),
        "_latest_tdd_stage_summary": lambda **kw: latest_tdd_stage_summary(**kw, pipe_mod=pipe_mod),
        "run_review_prerequisite_check": lambda **kw: run_review_prerequisite_check(**kw, pipe_mod=pipe_mod),
        "_approval_block_message": approval_block_message,
        "_enforce_approval_contract": lambda **kw: enforce_approval_contract(**kw, pipe_mod=pipe_mod),
        "_maybe_block_on_disguised_defect": lambda task_id, **kw: maybe_block_on_disguised_defect(
            task_id, **kw, pipe_mod=pipe_mod
        ),
    }
