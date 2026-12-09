"""Derive lane routing, explanation, and recovery choices."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _recommend_route(base_command, categories, processed_tasks, failed_tasks, rerun, llm_timeout_sec, backed_off_timeout):
    preferred_lane = "run-5.1"
    recommended_action = "continue"
    recommended_command = base_command
    forbidden_commands: list[str] = []
    latest_reason = "lane_clean"
    blocked_by = ""
    artifact_integrity = ""
    residual_recording = "no"

    if processed_tasks <= 0:
        preferred_lane = "inspect-first"
        recommended_action = "inspect"
        recommended_command = ""
        latest_reason = "no_processed_tasks"
        blocked_by = "n/a"
    elif failed_tasks <= 0:
        preferred_lane = "run-5.1"
        recommended_action = "continue"
        latest_reason = "lane_clean"
    elif "timeout" in categories:
        preferred_lane = "timeout-backoff-then-rerun"
        recommended_action = "rerun"
        recommended_command = rerun(backed_off_timeout())
        forbidden_commands = [base_command]
        latest_reason = "extract_timeout"
    elif categories and categories <= {"model-fail"}:
        preferred_lane = "retry-extract-only"
        recommended_action = "rerun"
        recommended_command = rerun(llm_timeout_sec)
        latest_reason = "extract_model_fail"
    elif categories and categories <= {"coverage-gap", "semantic-needs-fix"}:
        preferred_lane = "retry-soft-steps-only"
        recommended_action = "rerun"
        recommended_command = rerun(llm_timeout_sec)
        latest_reason = "soft_steps_failed"
    elif categories and categories <= {"preflight-gap"}:
        preferred_lane = "inspect-first"
        recommended_action = "inspect"
        recommended_command = ""
        latest_reason = "preflight_gap"
        blocked_by = "deterministic_failure"
    elif failed_tasks > 0:
        preferred_lane = "inspect-first"
        recommended_action = "inspect"
        recommended_command = ""
        latest_reason = "mixed_failure_families"
        blocked_by = "recent_failure_summary"

    return {
        "preferred_lane": preferred_lane,
        "recommended_action": recommended_action,
        "recommended_command": recommended_command,
        "forbidden_commands": forbidden_commands,
        "latest_reason": latest_reason,
        "blocked_by": blocked_by,
        "artifact_integrity": artifact_integrity,
        "residual_recording": residual_recording,
    }


def _build_wrapper_command(m,
    *,
    selected: list[int],
    delivery_profile: str,
    align_apply: bool,
    fill_refs_after_extract_fail: str,
    fill_refs_mode: str,
    downstream_on_extract_fail: str,
    downstream_on_extract_family_fail: str,
    batch_lane: str,
    wrapper_timeout_sec: int | None,
    llm_timeout_sec: int | None,
    resume_failed_task_from: str | None = None,
) -> str:
    cmd: list[str] = [
        "py",
        "-3",
        "scripts/python/run_single_task_light_lane.py",
        "--task-ids",
        ",".join(str(task_id) for task_id in selected),
        "--delivery-profile",
        str(delivery_profile),
        "--fill-refs-after-extract-fail",
        str(fill_refs_after_extract_fail),
        "--fill-refs-mode",
        str(fill_refs_mode),
        "--downstream-on-extract-fail",
        str(downstream_on_extract_fail),
        "--downstream-on-extract-family-fail",
        str(downstream_on_extract_family_fail),
        "--batch-lane",
        str(batch_lane),
    ]
    if not bool(align_apply):
        cmd.append("--no-align-apply")
    if wrapper_timeout_sec is not None:
        cmd.extend(["--timeout-sec", str(int(wrapper_timeout_sec))])
    if llm_timeout_sec is not None:
        cmd.extend(["--llm-timeout-sec", str(int(llm_timeout_sec))])
    if str(resume_failed_task_from or "").strip():
        cmd.extend(["--resume-failed-task-from", str(resume_failed_task_from)])
    return " ".join(cmd)


def _boosted_llm_timeout_sec(m,
    *,
    root: Path,
    delivery_profile: str,
    llm_timeout_sec: int | None,
) -> int:
    base_timeout = int(llm_timeout_sec) if llm_timeout_sec is not None else m._profile_step_llm_timeout_sec(
        root,
        step_name="extract",
        delivery_profile=delivery_profile,
    )
    return max(1, int(base_timeout)) + m._RETRY_TIMEOUT_BOOST_SEC


def _derive_route_contract(m,
    summary: dict[str, Any],
    *,
    selected: list[int],
    delivery_profile: str,
    align_apply: bool,
    fill_refs_after_extract_fail: str,
    fill_refs_mode: str,
    downstream_on_extract_fail: str,
    downstream_on_extract_family_fail: str,
    batch_lane: str,
    wrapper_timeout_sec: int | None,
    llm_timeout_sec: int | None,
    root: Path,
) -> dict[str, Any]:
    base_command = m._build_wrapper_command(
        selected=selected,
        delivery_profile=delivery_profile,
        align_apply=align_apply,
        fill_refs_after_extract_fail=fill_refs_after_extract_fail,
        fill_refs_mode=fill_refs_mode,
        downstream_on_extract_fail=downstream_on_extract_fail,
        downstream_on_extract_family_fail=downstream_on_extract_family_fail,
        batch_lane=batch_lane,
        wrapper_timeout_sec=wrapper_timeout_sec,
        llm_timeout_sec=llm_timeout_sec,
    )
    failure_category_counts = summary.get("failure_category_counts") if isinstance(summary.get("failure_category_counts"), dict) else {}
    categories = {str(key).strip() for key, value in failure_category_counts.items() if str(key).strip() and int(value or 0) > 0}
    processed_tasks = int(summary.get("processed_tasks") or 0)
    failed_tasks = int(summary.get("failed_tasks") or 0)

    def rerun(timeout):
        return m._build_wrapper_command(
            selected=selected, delivery_profile=delivery_profile, align_apply=align_apply,
            fill_refs_after_extract_fail=fill_refs_after_extract_fail, fill_refs_mode=fill_refs_mode,
            downstream_on_extract_fail=downstream_on_extract_fail,
            downstream_on_extract_family_fail=downstream_on_extract_family_fail,
            batch_lane=batch_lane, wrapper_timeout_sec=wrapper_timeout_sec,
            llm_timeout_sec=timeout, resume_failed_task_from="first-failed-step",
        )

    def backed_off_timeout():
        return m._boosted_llm_timeout_sec(root=root, delivery_profile=delivery_profile, llm_timeout_sec=llm_timeout_sec)

    return _recommend_route(base_command, categories, processed_tasks, failed_tasks, rerun, llm_timeout_sec, backed_off_timeout)


def _derive_route_explanation(m, route_contract: dict[str, Any]) -> str:
    reason = str(route_contract.get("latest_reason") or "").strip().lower()
    if reason == "lane_clean":
        return "Current summary is clean; continue with the normal 5.1 lane."
    if reason == "extract_timeout":
        return "Extract timed out; rerun failed tasks from the first failed step with a larger LLM timeout."
    if reason == "extract_model_fail":
        return "Only model-family extract failures were observed; rerun failed tasks from the first failed step."
    if reason == "soft_steps_failed":
        return "Only coverage or semantic soft steps failed; rerun failed tasks from the first failed step."
    if reason == "preflight_gap":
        return "Deterministic acceptance preflight failed; inspect task views and refs before rerunning 5.1."
    if reason == "mixed_failure_families":
        return "Mixed failure families were observed; inspect the latest summary before spending more LLM cost."
    if reason == "no_processed_tasks":
        return "No task has been processed yet."
    return "Inspect the latest summary before deciding whether to rerun 5.1."


def _refresh_route_contract(m,
    summary: dict[str, Any],
    *,
    root: Path,
    selected: list[int],
    delivery_profile: str,
    align_apply: bool,
    fill_refs_after_extract_fail: str,
    fill_refs_mode: str,
    downstream_on_extract_fail: str,
    downstream_on_extract_family_fail: str,
    batch_lane: str,
    wrapper_timeout_sec: int | None,
    llm_timeout_sec: int | None,
    planning_mode: bool = False,
) -> dict[str, Any]:
    if planning_mode:
        route_contract = {
            "preferred_lane": "run-5.1",
            "recommended_action": "continue",
            "recommended_command": m._build_wrapper_command(
                selected=selected,
                delivery_profile=delivery_profile,
                align_apply=align_apply,
                fill_refs_after_extract_fail=fill_refs_after_extract_fail,
                fill_refs_mode=fill_refs_mode,
                downstream_on_extract_fail=downstream_on_extract_fail,
                downstream_on_extract_family_fail=downstream_on_extract_family_fail,
                batch_lane=batch_lane,
                wrapper_timeout_sec=wrapper_timeout_sec,
                llm_timeout_sec=llm_timeout_sec,
            ),
            "forbidden_commands": [],
            "latest_reason": "self_check",
            "blocked_by": "n/a",
            "artifact_integrity": "",
            "residual_recording": "no",
        }
    else:
        route_contract = m._derive_route_contract(
            summary,
            selected=selected,
            delivery_profile=delivery_profile,
            align_apply=align_apply,
            fill_refs_after_extract_fail=fill_refs_after_extract_fail,
            fill_refs_mode=fill_refs_mode,
            downstream_on_extract_fail=downstream_on_extract_fail,
            downstream_on_extract_family_fail=downstream_on_extract_family_fail,
            batch_lane=batch_lane,
            wrapper_timeout_sec=wrapper_timeout_sec,
            llm_timeout_sec=llm_timeout_sec,
            root=root,
        )
    summary["preferred_lane"] = str(route_contract.get("preferred_lane") or "").strip()
    summary["recommended_action"] = str(route_contract.get("recommended_action") or "").strip()
    summary["recommended_command"] = str(route_contract.get("recommended_command") or "").strip()
    summary["forbidden_commands"] = [
        str(item).strip()
        for item in list(route_contract.get("forbidden_commands") or [])
        if str(item).strip()
    ]
    summary["latest_reason"] = str(route_contract.get("latest_reason") or "").strip()
    summary["blocked_by"] = str(route_contract.get("blocked_by") or "").strip()
    summary["artifact_integrity"] = str(route_contract.get("artifact_integrity") or "").strip()
    summary["residual_recording"] = str(route_contract.get("residual_recording") or "").strip() or "no"
    summary["recommended_action_why"] = m._derive_route_explanation(route_contract)
    return route_contract


def _skip_reason_for_step_after_extract_fail(m,
    step_name: str,
    *,
    fill_refs_after_extract_fail: str,
    downstream_on_extract_fail: str,
    downstream_on_extract_family_fail: str,
    extract_fail_family: str,
) -> str:
    family_policy = m._resolve_downstream_on_extract_family_fail(
        downstream_on_extract_family_fail,
        extract_fail_family=extract_fail_family,
    )
    if family_policy == "skip-all" and step_name != "extract":
        return "extract_failed_family_policy_skip_all"
    if family_policy == "skip-soft" and step_name in m._SKIP_SOFT_STEP_NAMES:
        return "extract_failed_family_policy_skip_soft"
    if downstream_on_extract_fail == "skip-all" and step_name != "extract":
        return "extract_failed_downstream_policy_skip_all"
    if downstream_on_extract_fail == "skip-soft" and step_name in m._SKIP_SOFT_STEP_NAMES:
        return "extract_failed_downstream_policy_skip_soft"
    if step_name in m._FILL_REF_STEP_NAMES and str(fill_refs_after_extract_fail) == "skip":
        return "extract_failed_fill_refs_policy"
    return ""
