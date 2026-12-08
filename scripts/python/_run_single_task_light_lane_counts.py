"""Summarize task outcomes, durations, and observed failure families."""

from __future__ import annotations

from pathlib import Path
from typing import Any


class _RunCounts:
    def __init__(self):
        self.failed_step_counts: dict[str, int] = {}
        self.timeout_step_counts: dict[str, int] = {}
        self.failure_category_counts: dict[str, int] = {}
        self.failure_category_task_ids: dict[str, list[int]] = {}
        self.failure_category_by_task: dict[str, str] = {}
        self.extract_fail_bucket_counts: dict[str, int] = {}
        self.extract_fail_bucket_task_ids: dict[str, list[int]] = {}
        self.extract_fail_bucket_by_task: dict[str, str] = {}
        self.extract_fail_signature_counts: dict[str, int] = {}
        self.extract_fail_signature_task_ids: dict[str, list[int]] = {}
        self.extract_fail_signature_by_task: dict[str, str] = {}
        self.extract_fail_family_counts: dict[str, int] = {}
        self.extract_fail_family_task_ids: dict[str, list[int]] = {}
        self.extract_fail_family_by_task: dict[str, str] = {}
        self.prompt_trimmed_task_ids: list[int] = []
        self.semantic_gate_budget_hits: list[dict[str, Any]] = []
        self.skipped_step_counts: dict[str, int] = {}
        self.skipped_step_reason_counts: dict[str, int] = {}
        self.step_duration_totals: dict[str, float] = {}
        self.step_duration_counts: dict[str, int] = {}
        self.slowest_tasks: list[dict[str, Any]] = []
        self.passed_tasks = 0
        self.failed_tasks = 0


def _count_task_steps(m, counts, row, task_raw):
    task_duration_total = 0.0
    for step in row.get("steps", []) or []:
        if not isinstance(step, dict):
            continue
        step_name = str(step.get("step") or "").strip()
        try:
            duration_sec = float(step.get("duration_sec")) if step.get("duration_sec") is not None else None
        except Exception:
            duration_sec = None
        if step_name and duration_sec is not None and duration_sec >= 0:
            counts.step_duration_totals[step_name] = counts.step_duration_totals.get(step_name, 0.0) + duration_sec
            counts.step_duration_counts[step_name] = counts.step_duration_counts.get(step_name, 0) + 1
            task_duration_total += duration_sec
        if bool(step.get("skipped")):
            key = step_name
            reason = str(step.get("skip_reason") or "").strip()
            if key:
                counts.skipped_step_counts[key] = counts.skipped_step_counts.get(key, 0) + 1
            if reason:
                counts.skipped_step_reason_counts[reason] = counts.skipped_step_reason_counts.get(reason, 0) + 1
        if int(step.get("rc") or 0) == 124:
            key = step_name
            if key:
                counts.timeout_step_counts[key] = counts.timeout_step_counts.get(key, 0) + 1
        if step_name == "semantic_gate":
            inner_summary = step.get("inner_summary")
            if isinstance(inner_summary, dict) and bool(inner_summary.get("prompt_trimmed")) and task_raw.isdigit():
                task_id = int(task_raw)
                if task_id not in counts.prompt_trimmed_task_ids:
                    counts.prompt_trimmed_task_ids.append(task_id)
                    counts.semantic_gate_budget_hits.append(
                        {
                            "task_id": task_id,
                            "prompt_trimmed": True,
                            "task_brief_budget": inner_summary.get("task_brief_budget"),
                            "prompt_chars": inner_summary.get("prompt_chars"),
                        }
                    )

        if step_name == "extract" and int(step.get("rc") or 0) != 0 and task_raw.isdigit():
            _count_extract_failure(m, counts, step, task_raw)
    return task_duration_total


def _count_extract_failure(m, counts, step, task_raw):
    bucket = m._classify_extract_fail_bucket(step)
    if bucket:
        counts.extract_fail_bucket_counts[bucket] = counts.extract_fail_bucket_counts.get(bucket, 0) + 1
        counts.extract_fail_bucket_task_ids.setdefault(bucket, []).append(int(task_raw))
        counts.extract_fail_bucket_by_task[task_raw] = bucket
    signature = m._extract_fail_signature(step)
    if signature:
        counts.extract_fail_signature_counts[signature] = counts.extract_fail_signature_counts.get(signature, 0) + 1
        counts.extract_fail_signature_task_ids.setdefault(signature, []).append(int(task_raw))
        counts.extract_fail_signature_by_task[task_raw] = signature
        family = m._extract_fail_signature_family(signature)
        if family:
            counts.extract_fail_family_counts[family] = counts.extract_fail_family_counts.get(family, 0) + 1
            counts.extract_fail_family_task_ids.setdefault(family, []).append(int(task_raw))
            counts.extract_fail_family_by_task[task_raw] = family



def _count_task_result(m, counts, row, task_raw, task_duration_total):
    if bool(row.get("ok")):
        counts.passed_tasks += 1
    else:
        counts.failed_tasks += 1
        category = m._classify_failed_task(row)
        if category and task_raw.isdigit():
            counts.failure_category_counts[category] = counts.failure_category_counts.get(category, 0) + 1
            counts.failure_category_task_ids.setdefault(category, []).append(int(task_raw))
            counts.failure_category_by_task[task_raw] = category
        for step in row.get("failed_steps", []) or []:
            key = str(step).strip()
            if not key:
                continue
            counts.failed_step_counts[key] = counts.failed_step_counts.get(key, 0) + 1
    if task_raw.isdigit() and task_duration_total > 0:
        counts.slowest_tasks.append(
            {
                "task_id": int(task_raw),
                "duration_sec": round(task_duration_total, 3),
                "first_failed_step": str(row.get("first_failed_step") or "").strip(),
                "ok": bool(row.get("ok")),
            }
        )


def _update_summary_counts(m, counts, summary, results):
    summary["processed_tasks"] = len(results)
    summary["passed_tasks"] = counts.passed_tasks
    summary["failed_tasks"] = counts.failed_tasks
    summary["failed_step_counts"] = counts.failed_step_counts
    summary["timeout_step_counts"] = counts.timeout_step_counts
    summary["failure_category_counts"] = counts.failure_category_counts
    summary["failure_category_task_ids"] = counts.failure_category_task_ids
    summary["failure_category_by_task"] = counts.failure_category_by_task
    summary["extract_fail_bucket_counts"] = counts.extract_fail_bucket_counts
    summary["extract_fail_bucket_task_ids"] = counts.extract_fail_bucket_task_ids
    summary["extract_fail_bucket_by_task"] = counts.extract_fail_bucket_by_task
    summary["extract_fail_signature_counts"] = counts.extract_fail_signature_counts
    summary["extract_fail_signature_task_ids"] = counts.extract_fail_signature_task_ids
    summary["extract_fail_signature_by_task"] = counts.extract_fail_signature_by_task
    summary["extract_fail_family_counts"] = counts.extract_fail_family_counts
    summary["extract_fail_family_task_ids"] = counts.extract_fail_family_task_ids
    summary["extract_fail_family_by_task"] = counts.extract_fail_family_by_task
    summary["extract_fail_top_signatures"] = [
        {
            "signature": signature,
            "count": int(count),
            "task_ids": list(counts.extract_fail_signature_task_ids.get(signature) or []),
        }
        for signature, count in sorted(
            counts.extract_fail_signature_counts.items(),
            key=lambda item: (-int(item[1]), str(item[0])),
        )[:10]
    ]
    summary["extract_fail_top_families"] = [
        {
            "family": family,
            "count": int(count),
            "task_ids": list(counts.extract_fail_family_task_ids.get(family) or []),
        }
        for family, count in sorted(
            counts.extract_fail_family_counts.items(),
            key=lambda item: (-int(item[1]), str(item[0])),
        )[:10]
    ]
    summary["prompt_trimmed_task_ids"] = counts.prompt_trimmed_task_ids
    summary["prompt_trimmed_count"] = len(counts.prompt_trimmed_task_ids)
    summary["semantic_gate_budget_hits"] = counts.semantic_gate_budget_hits
    summary["skipped_step_counts"] = counts.skipped_step_counts
    summary["skipped_step_reason_counts"] = counts.skipped_step_reason_counts
    summary["step_duration_totals"] = {
        key: round(value, 3) for key, value in sorted(counts.step_duration_totals.items(), key=lambda item: item[0])
    }
    summary["step_duration_avg"] = {
        key: round(counts.step_duration_totals[key] / max(1, int(counts.step_duration_counts.get(key) or 1)), 3)
        for key in sorted(counts.step_duration_totals)
    }
    summary["step_duration_task_counts"] = {
        key: int(counts.step_duration_counts.get(key) or 0) for key in sorted(counts.step_duration_counts)
    }
    summary["slowest_tasks"] = sorted(
        counts.slowest_tasks,
        key=lambda item: (-float(item.get("duration_sec") or 0.0), int(item.get("task_id") or 0)),
    )[:10]
    next_action = m._derive_summary_next_action(summary)
    summary["recommended_next_action"] = str(next_action.get("action") or "")
    summary["recommended_next_action_why"] = str(next_action.get("why") or "")


def _index_results(m, results: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    indexed: dict[int, dict[str, Any]] = {}
    for row in results:
        task_raw = str(row.get("task_id") or "").strip()
        if task_raw.isdigit():
            indexed[int(task_raw)] = row
    return indexed


def _rebuild_counts(m, summary: dict[str, Any]) -> None:
    results = [row for row in summary.get("results", []) if isinstance(row, dict)]
    counts = _RunCounts()
    for row in results:
        task_raw = str(row.get("task_id") or "").strip()
        duration = _count_task_steps(m, counts, row, task_raw)
        _count_task_result(m, counts, row, task_raw, duration)
    _update_summary_counts(m, counts, summary, results)


def _derive_summary_next_action(m, summary: dict[str, Any]) -> dict[str, str]:
    if int(summary.get("failed_tasks") or 0) <= 0:
        return {
            "action": "continue-next-selected-slice",
            "why": "Current 5.1 slice is clean; continue to the next selected task range or lane.",
        }
    extract_buckets = summary.get("extract_fail_bucket_counts") if isinstance(summary.get("extract_fail_bucket_counts"), dict) else {}
    failure_categories = summary.get("failure_category_counts") if isinstance(summary.get("failure_category_counts"), dict) else {}
    timeout_steps = summary.get("timeout_step_counts") if isinstance(summary.get("timeout_step_counts"), dict) else {}
    failed_step_counts = summary.get("failed_step_counts") if isinstance(summary.get("failed_step_counts"), dict) else {}
    top_family = ""
    top_families = summary.get("extract_fail_top_families")
    if isinstance(top_families, list) and top_families:
        first = top_families[0]
        if isinstance(first, dict):
            top_family = str(first.get("family") or "").strip()
    if int(extract_buckets.get("hard_uncovered") or 0) > 0:
        return {
            "action": "fix-acceptance-then-rerun-extract",
            "why": "Extract reported hard uncovered obligations; complete required acceptance/refs before rerunning downstream steps.",
        }
    if int(timeout_steps.get("extract") or 0) > 0:
        return {
            "action": "retry-extract-only-with-timeout-backoff",
            "why": "Extract timed out; retry extract first with a larger timeout or smaller task slice before spending more downstream work.",
        }
    if int(failure_categories.get("coverage-gap") or 0) > 0:
        return {
            "action": "fix-coverage-then-rerun-coverage",
            "why": "Coverage gaps were detected; add or align task coverage before rerunning semantic checks.",
        }
    if int(failure_categories.get("semantic-needs-fix") or 0) > 0:
        return {
            "action": "fix-semantic-findings-then-rerun-soft-steps",
            "why": "Semantic gate returned needs-fix; repair the flagged task text or refs, then rerun from the first soft failure.",
        }
    if top_family:
        return {
            "action": "inspect-dominant-extract-family",
            "why": f"Most failures cluster under extract family '{top_family}'; inspect that family first and rerun only the affected slice.",
        }
    if int(failed_step_counts.get("align") or 0) > 0:
        return {
            "action": "resume-from-align",
            "why": "Align is the first failing deterministic step; rerun from align instead of replaying the whole slice.",
        }
    return {
        "action": "inspect-failed-tasks",
        "why": "Failures are mixed; inspect the failed task rows before choosing a narrower rerun strategy.",
    }


def _select_task_ids(m, root: Path, args: argparse.Namespace) -> list[int]:
    all_ids = m._load_master_task_ids(root)
    if not all_ids:
        return []
    if str(args.task_ids).strip():
        selected = [task_id for task_id in m._parse_task_ids_csv(args.task_ids) if task_id in set(all_ids)]
    else:
        in_progress = m._load_in_progress_task_ids(root)
        if in_progress:
            selected = in_progress
        else:
            start = max(1, int(args.task_id_start))
            end = int(args.task_id_end) if int(args.task_id_end) > 0 else max(all_ids)
            selected = [task_id for task_id in all_ids if start <= task_id <= end]
    if int(args.max_tasks) > 0:
        selected = selected[: int(args.max_tasks)]
    return selected
