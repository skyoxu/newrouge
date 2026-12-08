#!/usr/bin/env python3
"""Deterministic execution planning, minimal acceptance reuse, and Chapter 6 route preflight."""

from __future__ import annotations

import sys
from functools import wraps
from pathlib import Path
from typing import Any


def _bind(fn: Any, nf: Any) -> Any:
    @wraps(fn)
    def _wrapped(*args: Any, **kwargs: Any) -> Any:
        return fn(*args, nf=nf, **kwargs)

    return _wrapped


def resolve_deterministic_execution_plan(
    *,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    planned_cmd: list[str],
    nf: Any,
) -> dict[str, Any]:
    latest_payload, _latest_out_dir, summary_file, execution_context_file = nf._resolve_latest_pipeline_files(task_id)
    if not latest_payload or summary_file is None or execution_context_file is None:
        return {"mode": "full-pipeline", "cmd": list(planned_cmd), "change_scope": {}}
    summary = nf.read_json(summary_file)
    execution_context = nf.read_json(execution_context_file)
    if str(summary.get("status") or "").strip().lower() != "ok":
        return {"mode": "full-pipeline", "cmd": list(planned_cmd), "change_scope": {}}
    if str(execution_context.get("delivery_profile") or "").strip().lower() != str(delivery_profile).strip().lower():
        return {"mode": "full-pipeline", "cmd": list(planned_cmd), "change_scope": {}}
    if str(execution_context.get("security_profile") or "").strip().lower() != str(security_profile).strip().lower():
        return {"mode": "full-pipeline", "cmd": list(planned_cmd), "change_scope": {}}
    if nf._step_status(summary, "sc-acceptance-check") != "ok":
        return {"mode": "full-pipeline", "cmd": list(planned_cmd), "change_scope": {}}
    change_scope = nf.classify_change_scope_between_snapshots(
        previous_git=execution_context.get("git") if isinstance(execution_context.get("git"), dict) else {},
        current_git=nf.current_git_fingerprint(),
    )
    if str(change_scope.get("deterministic_strategy") or "").strip() != "minimal-acceptance":
        return {"mode": "full-pipeline", "cmd": list(planned_cmd), "change_scope": change_scope}
    if str(delivery_profile or "").strip().lower() == "standard":
        return {"mode": "full-pipeline", "cmd": list(planned_cmd), "change_scope": change_scope}
    only_steps = list(change_scope.get("acceptance_only_steps") or [])
    if not only_steps:
        return {"mode": "full-pipeline", "cmd": list(planned_cmd), "change_scope": change_scope}
    cmd = [
        "py",
        "-3",
        "scripts/sc/acceptance_check.py",
        "--task-id",
        str(task_id),
        "--out-per-task",
        "--delivery-profile",
        str(delivery_profile),
        "--security-profile",
        str(security_profile),
        "--only",
        ",".join(only_steps),
    ]
    return {"mode": "minimal-acceptance", "cmd": cmd, "change_scope": change_scope}


def _find_matching_minimal_acceptance_step(
    *,
    summary_path: Path,
    current_out_dir: Path,
    delivery_profile: str,
    security_profile: str,
    target_fingerprint: str,
    nf: Any,
) -> tuple[Path, Path] | None:
    if summary_path.parent.resolve() == current_out_dir:
        return None
    payload = nf.read_json(summary_path)
    args_payload = payload.get("args") if isinstance(payload.get("args"), dict) else {}
    plan_payload = payload.get("deterministic_plan") if isinstance(payload.get("deterministic_plan"), dict) else {}
    plan_scope = plan_payload.get("change_scope") if isinstance(plan_payload.get("change_scope"), dict) else {}
    if str(plan_payload.get("mode") or "").strip() != "minimal-acceptance":
        return None
    if str(args_payload.get("delivery_profile") or "").strip().lower() != str(delivery_profile).strip().lower():
        return None
    if str(args_payload.get("security_profile") or "").strip().lower() != str(security_profile).strip().lower():
        return None
    if str(plan_scope.get("change_fingerprint") or "").strip() != target_fingerprint:
        return None
    timeline = payload.get("timeline") if isinstance(payload.get("timeline"), list) else []
    det_step = next((row for row in timeline if isinstance(row, dict) and str(row.get("summary_file") or "").strip()), None)
    if not isinstance(det_step, dict):
        return None
    summary_raw = str(det_step.get("summary_file") or "").strip()
    out_raw = str(det_step.get("reported_out_dir") or "").strip()
    if not summary_raw or not out_raw:
        return None
    summary_file, reported_out_dir = Path(summary_raw), Path(out_raw)
    if not summary_file.exists() or not reported_out_dir.exists():
        return None
    return summary_file, reported_out_dir


def try_reuse_matching_minimal_acceptance_step(
    *,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    planned_cmd: list[str],
    out_dir: Path,
    change_scope: dict[str, Any],
    script_start: float,
    budget_min: int,
    nf: Any,
) -> dict[str, Any] | None:
    target_fingerprint = str(change_scope.get("change_fingerprint") or "").strip()
    logs_root = nf.repo_root() / "logs" / "ci"
    if not target_fingerprint or not logs_root.exists():
        return None
    current_out_dir = out_dir.resolve()
    candidates = sorted(
        [item for item in logs_root.rglob(f"sc-needs-fix-fast-task-{task_id}/summary.json") if item.is_file()],
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )
    for summary_path in candidates:
        matched = _find_matching_minimal_acceptance_step(
            summary_path=summary_path,
            current_out_dir=current_out_dir,
            delivery_profile=delivery_profile,
            security_profile=security_profile,
            target_fingerprint=target_fingerprint,
            nf=nf,
        )
        if matched is None:
            continue
        summary_file, reported_out_dir = matched
        remaining_before = nf.remain_sec(script_start, budget_min)
        log_file = out_dir / "pipeline-deterministic.log"
        nf.write_text(
            log_file,
            "\n".join(
                [
                    "[needs-fix-fast] reused minimal acceptance subset by change fingerprint",
                    f"task_id={task_id}",
                    f"summary_file={summary_file}",
                    f"source_needs_fix_summary={summary_path}",
                    f"change_fingerprint={target_fingerprint}",
                    f"SC_ACCEPTANCE status=ok out={reported_out_dir}",
                ]
            )
            + "\n",
        )
        return {
            "name": "pipeline-deterministic-minimal-acceptance",
            "status": "reused",
            "rc": 0,
            "duration_sec": 0.0,
            "remaining_before_sec": int(max(0, remaining_before)),
            "remaining_after_sec": int(nf.remain_sec(script_start, budget_min)),
            "cmd": list(planned_cmd),
            "log_file": str(log_file),
            "reported_out_dir": str(reported_out_dir),
            "summary_file": str(summary_file),
            "reuse_reason": "minimal_acceptance_change_fingerprint",
        }
    return None


def _run_chapter6_route_preflight(*, task_id: str, out_dir: Path, fix_through: str = "P1", nf: Any) -> dict[str, Any]:
    latest_payload = nf.resolve_latest_pipeline_payload(task_id)
    latest_out_dir_raw = str(latest_payload.get("latest_out_dir") or "").strip()
    if not latest_out_dir_raw:
        return {}
    agent_review_path = Path(latest_out_dir_raw) / "agent-review.json"
    if not agent_review_path.exists():
        return {}
    for candidate in (nf.repo_root() / "scripts" / "python", Path(__file__).resolve().parents[1] / "python"):
        if str(candidate) not in sys.path:
            sys.path.insert(0, str(candidate))
    from chapter6_route import route_chapter6  # noqa: WPS433

    _rc, payload = route_chapter6(
        repo_root=nf.repo_root(),
        task_id=str(task_id),
        record_residual=True,
        fix_through=str(fix_through or "P1"),
    )
    if not isinstance(payload, dict):
        return {}
    nf.write_json(out_dir / "chapter6-route.json", payload)
    return payload


def _build_chapter6_route_step(
    *,
    payload: dict[str, Any],
    script_start: float,
    budget_min: int,
    proceed: bool,
    nf: Any,
) -> dict[str, Any]:
    preferred_lane = str(payload.get("preferred_lane") or "").strip() or "inspect-first"
    remaining_before = nf.remain_sec(script_start, budget_min)
    return {
        "name": "chapter6-route-preflight",
        "status": "ok" if proceed else "blocked",
        "rc": 0 if proceed else 1,
        "duration_sec": 0.0,
        "remaining_before_sec": int(max(0, remaining_before)),
        "remaining_after_sec": int(nf.remain_sec(script_start, budget_min)),
        "cmd": ["py", "-3", "scripts/python/dev_cli.py", "chapter6-route", "--task-id", str(payload.get("task_id") or ""), "--recommendation-only"],
        "log_file": "",
        "reported_out_dir": "",
        "summary_file": "",
        "preferred_lane": preferred_lane,
        "recommended_command": str(payload.get("recommended_command") or "").strip(),
        "blocked_by": str(payload.get("blocked_by") or "").strip(),
        "repo_noise_classification": str(payload.get("repo_noise_classification") or "").strip(),
        "residual_recording": payload.get("residual_recording") if isinstance(payload.get("residual_recording"), dict) else {},
    }


def _chapter6_route_stop_outcome(payload: dict[str, Any]) -> tuple[str, str, int]:
    preferred_lane = str(payload.get("preferred_lane") or "").strip() or "inspect-first"
    if preferred_lane == "record-residual":
        return "ok", "chapter6_route_recorded_residual", 0
    if preferred_lane == "repo-noise-stop":
        return "indeterminate", "chapter6_route_repo_noise_stop", 1
    if preferred_lane == "fix-deterministic":
        return "indeterminate", "chapter6_route_fix_deterministic_first", 1
    if preferred_lane == "run-6.7":
        return "indeterminate", "chapter6_route_run_6_7_first", 1
    return "indeterminate", "chapter6_route_inspect_first", 1


def bind_plan_helpers(nf: Any) -> dict[str, Any]:
    return {
        "resolve_deterministic_execution_plan": _bind(resolve_deterministic_execution_plan, nf),
        "try_reuse_matching_minimal_acceptance_step": _bind(try_reuse_matching_minimal_acceptance_step, nf),
        "_run_chapter6_route_preflight": _bind(_run_chapter6_route_preflight, nf),
        "_build_chapter6_route_step": _bind(_build_chapter6_route_step, nf),
        "_chapter6_route_stop_outcome": _chapter6_route_stop_outcome,
    }
