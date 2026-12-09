"""Check resume scope and retain successful work."""

from __future__ import annotations

from typing import Any


def _build_resume_scope(m,
    *,
    selected: list[int],
    delivery_profile: str,
    align_apply: bool,
    fill_refs_after_extract_fail: str,
    downstream_on_extract_fail: str,
    downstream_on_extract_family_fail: str,
    fill_refs_mode: str,
    batch_lane: str,
    max_rewrite_change_ratio: float = 0.0,
) -> dict[str, Any]:
    step_names = [
        name
        for name, _ in m._apply_fill_refs_mode(
            m._steps(
                align_apply=align_apply,
                delivery_profile=delivery_profile,
                llm_timeout_sec=None,
                max_rewrite_change_ratio=float(max_rewrite_change_ratio or 0.0),
            ),
            fill_refs_mode=fill_refs_mode,
        )
    ]
    return {
        "task_ids": [int(task_id) for task_id in selected],
        "delivery_profile": str(delivery_profile),
        "align_apply": bool(align_apply),
        "fill_refs_after_extract_fail": str(fill_refs_after_extract_fail),
        "downstream_on_extract_fail": str(downstream_on_extract_fail),
        "downstream_on_extract_family_fail": str(downstream_on_extract_family_fail),
        "fill_refs_mode": str(fill_refs_mode),
        "batch_lane": str(batch_lane),
        "max_rewrite_change_ratio": float(max_rewrite_change_ratio or 0.0),
        "step_names": step_names,
    }


def _summary_scope_matches(m, summary: dict[str, Any], scope: dict[str, Any]) -> bool:
    current = summary.get("resume_scope")
    if not isinstance(current, dict):
        return False
    normalized_current = dict(current)
    normalized_scope = dict(scope)
    normalized_current.setdefault("max_rewrite_change_ratio", 0.0)
    normalized_scope.setdefault("max_rewrite_change_ratio", 0.0)
    return normalized_current == normalized_scope


def _row_is_complete(m, row: dict[str, Any] | None, *, step_names: list[str]) -> bool:
    if not isinstance(row, dict) or not bool(row.get("ok")):
        return False
    steps = row.get("steps")
    if not isinstance(steps, list):
        return False
    actual_names = [str(item.get("step")) for item in steps if isinstance(item, dict)]
    return actual_names == list(step_names)


def _prepare_failed_row_resume(m,
    row: dict[str, Any] | None,
    *,
    step_names: list[str],
    resume_failed_task_from: str,
) -> tuple[dict[str, dict[str, Any]], int, str, list[str]]:
    if resume_failed_task_from != "first-failed-step" or not isinstance(row, dict) or bool(row.get("ok")):
        return {}, 0, "", []

    first_failed_step = str(row.get("first_failed_step") or "").strip()
    if not first_failed_step:
        for item in row.get("failed_steps", []) or []:
            first_failed_step = str(item).strip()
            if first_failed_step:
                break
    if not first_failed_step or first_failed_step not in step_names:
        return {}, 0, "", []

    resume_index = step_names.index(first_failed_step)
    if resume_index <= 0:
        return {}, 0, "", []

    prior_names = list(step_names[:resume_index])
    steps = row.get("steps")
    if not isinstance(steps, list):
        return {}, 0, "", []

    existing_by_name: dict[str, dict[str, Any]] = {}
    for step in steps:
        if not isinstance(step, dict):
            continue
        name = str(step.get("step") or "").strip()
        if name and name not in existing_by_name:
            existing_by_name[name] = dict(step)

    prefix: dict[str, dict[str, Any]] = {}
    for name in prior_names:
        existing = existing_by_name.get(name)
        existing_rc = None if not isinstance(existing, dict) else existing.get("rc")
        if not isinstance(existing, dict) or existing_rc is None or int(existing_rc) != 0:
            return {}, 0, "", []
        prefix[name] = existing
    return prefix, resume_index, first_failed_step, prior_names


def _existing_step_map(m, row: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    if not isinstance(row, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for step in row.get("steps", []) or []:
        if not isinstance(step, dict):
            continue
        name = str(step.get("step") or "").strip()
        if name:
            out[name] = dict(step)
    return out


def _prepare_phase_resume(m,
    row: dict[str, Any] | None,
    *,
    target_step_names: list[str],
) -> tuple[dict[str, dict[str, Any]], int, list[str], str]:
    existing_map = m._existing_step_map(row)
    preserved: dict[str, dict[str, Any]] = {}
    reused: list[str] = []
    for name, step in existing_map.items():
        if name not in target_step_names:
            preserved[name] = dict(step)
    start_idx = 0
    for idx, name in enumerate(target_step_names):
        step = existing_map.get(name)
        if isinstance(step, dict) and not bool(step.get("skipped")) and int(step.get("rc") or 0) == 0:
            preserved[name] = dict(step)
            reused.append(name)
            start_idx = idx + 1
            continue
        break
    resumed_from = target_step_names[start_idx] if reused and start_idx < len(target_step_names) else ""
    return preserved, start_idx, reused, resumed_from


def _make_skipped_step(m, step_name: str, *, skip_reason: str) -> dict[str, Any]:
    return {
        "step": step_name,
        "skipped": True,
        "skip_reason": skip_reason,
    }


def _collect_failed_steps(m, step_map: dict[str, dict[str, Any]], *, ordered_step_names: list[str]) -> list[str]:
    failed: list[str] = []
    for name in ordered_step_names:
        step = step_map.get(name)
        if not isinstance(step, dict) or bool(step.get("skipped")):
            continue
        if int(step.get("rc") or 0) != 0:
            failed.append(name)
    return failed
