"""Defect routing durable defect history."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _observe_run_paths_and_review_findings(_owner, ctx, review, status, reason, inferred_changed_paths, latest_review_findings):
    if status == "ok" and not reason.startswith("rerun_blocked:"):
        inferred_changed_paths = []
        latest_review_findings = []

    if isinstance(ctx.get("changed_paths"), list):
        inferred_changed_paths = [_owner._norm_rel(str(p)) for p in ctx["changed_paths"] if str(p).strip()]
    elif isinstance((ctx.get("git") or {}).get("status_short"), list):
        parsed_paths: list[str] = []
        for line in ctx["git"]["status_short"]:
            if isinstance(line, str) and len(line.strip()) > 2:
                parts = line.strip().split(None, 1)
                if len(parts) == 2:
                    raw_tail = parts[1].strip()
                    if " -> " in raw_tail:
                        old_seg, new_seg = raw_tail.split(" -> ", 1)
                        for seg in (old_seg, new_seg):
                            nseg = _owner._norm_rel(seg.strip().strip('"'))
                            if nseg and nseg not in parsed_paths:
                                parsed_paths.append(nseg)
                    else:
                        nseg = _owner._norm_rel(raw_tail.strip('"'))
                        if nseg and nseg not in parsed_paths:
                            parsed_paths.append(nseg)
        if parsed_paths:
            inferred_changed_paths = parsed_paths

    if isinstance(review.get("findings"), list):
        latest_review_findings = [f for f in review["findings"] if isinstance(f, dict)]
    return inferred_changed_paths, latest_review_findings


def _project_recurrence_and_rework(
    _owner, durable_signals, history, signature_counts, latest_sig, latest_status,
    latest_failed_step, durable_llm_calls, needs_fix_runs, latest_review_findings,
    inferred_changed_paths,
):
    max_sig_count = max(signature_counts.values(), default=0)
    recurring_sig = ""
    if latest_sig and signature_counts.get(latest_sig, 0) >= 2:
        recurring_sig = latest_sig
    elif max_sig_count >= 2:
        recurring_sig = max(signature_counts.items(), key=lambda kv: kv[1])[0]

    same_family_streak = int(durable_signals.get("same_family_streak") or 0)
    recurrence_count = max(same_family_streak, signature_counts.get(recurring_sig, 0) if recurring_sig else 0)
    recurrence_detected = bool(
        recurrence_count >= 2
        or "repeat_deterministic_failure" in list(durable_signals.get("active_stop_loss_signals") or [])
    )
    rework_count = (
        int(durable_signals.get("failed_runs") or 0)
        + int(durable_signals.get("total_resume_count") or 0)
        + needs_fix_runs
    )

    return {
        "history": history,
        "latest_status": latest_status,
        "latest_failed_step": latest_failed_step,
        "latest_review_findings": latest_review_findings,
        "inferred_changed_paths": inferred_changed_paths,
        "recurrence_detected": recurrence_detected,
        "recurrence_count": recurrence_count,
        "recurring_failure_signature": recurring_sig,
        "durable_model_invocation_count": durable_llm_calls,
        "rework_count": rework_count,
    }


def _collect_durable_history_and_recurrence(
    _owner, root_path: Path, tid: int, durable_signals: dict[str, Any], *,
    run_dir_path: Path | None,
) -> dict[str, Any]:
    """Build durable failure history, recurrence signature, and measured rework/model telemetry."""
    run_dirs = list(durable_signals.get("durable_run_dirs") or [])
    if run_dir_path is not None and run_dir_path.is_dir():
        rel_cur = _owner.ch6_recovery._repo_rel(root_path, run_dir_path)
        if rel_cur not in run_dirs:
            run_dirs.append(rel_cur)

    history: list[dict[str, Any]] = []
    signature_counts: dict[str, int] = {}
    latest_sig = ""
    latest_status = "unknown"
    latest_failed_step = ""
    durable_llm_calls = 0
    needs_fix_runs = 0
    latest_review_findings: list[dict[str, Any]] = []
    inferred_changed_paths: list[str] = []

    for rel_dir in run_dirs:
        dpath = root_path / rel_dir
        summary = _owner.ch6_recovery._safe_read_json(dpath / "summary.json") or {}
        ctx = _owner.ch6_recovery._safe_read_json(dpath / "execution-context.json") or {}
        review = _owner.ch6_recovery._safe_read_json(dpath / "agent-review.json") or {}
        status = str(summary.get("status") or ctx.get("status") or "").strip().lower()
        reason = str(summary.get("reason") or "").strip()
        failed_step = str(summary.get("failed_step") or ctx.get("failed_step") or "").strip()
        cmd = str(summary.get("cmd") or ctx.get("cmd") or "").strip()
        if "needs-fix" in rel_dir or "needs-fix" in cmd:
            needs_fix_runs += 1
        for step in summary.get("steps") or []:
            if isinstance(step, dict):
                sname = str(step.get("name") or "").lower()
                if "llm" in sname or sname in {"sc-llm-review", "agent-review", "needs-fix-round"}:
                    durable_llm_calls += 1
                if not failed_step and str(step.get("status") or "").lower() == "fail":
                    failed_step = str(step.get("name") or "").strip()

        inferred_changed_paths, latest_review_findings = _observe_run_paths_and_review_findings(_owner,
            ctx, review, status, reason, inferred_changed_paths, latest_review_findings,
        )

        latest_status = status or latest_status
        latest_failed_step = failed_step or latest_failed_step
        is_fail = status in {"fail", "stopped", "blocked", "indeterminate"} or reason.startswith("rerun_blocked:")
        sig = ""
        if is_fail:
            sig = f"{failed_step or 'unknown'}|{reason or status}"
            signature_counts[sig] = signature_counts.get(sig, 0) + 1
            latest_sig = sig
        history.append(
            {
                "run_dir": rel_dir,
                "run_id": str(summary.get("run_id") or ctx.get("run_id") or ""),
                "status": status or "unknown",
                "reason": reason,
                "failed_step": failed_step,
                "signature": sig,
            }
        )

    return _project_recurrence_and_rework(_owner,
        durable_signals, history, signature_counts, latest_sig, latest_status, latest_failed_step,
        durable_llm_calls, needs_fix_runs, latest_review_findings, inferred_changed_paths,
    )
