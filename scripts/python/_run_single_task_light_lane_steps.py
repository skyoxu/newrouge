"""Build and retry light-lane steps under their existing timeout policies."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _assessment_steps(delivery_profile):
    return [
        (
            "coverage",
            [
                "py",
                "-3",
                "scripts/sc/llm_check_subtasks_coverage.py",
                "--task-id",
                "{id}",
                "--strict-view-selection",
                "--delivery-profile",
                delivery_profile,
            ],
        ),
        (
            "semantic_gate",
            [
                "py",
                "-3",
                "scripts/sc/llm_semantic_gate_all.py",
                "--task-ids",
                "{id}",
                "--max-needs-fix",
                "0",
                "--max-unknown",
                "3",
                "--delivery-profile",
                delivery_profile,
            ],
        ),
        (
            "fill_refs_dry",
            [
                "py",
                "-3",
                "scripts/sc/llm_fill_acceptance_refs.py",
                "--task-id",
                "{id}",
            ],
        ),
        (
            "fill_refs_write",
            [
                "py",
                "-3",
                "scripts/sc/llm_fill_acceptance_refs.py",
                "--task-id",
                "{id}",
                "--write",
            ],
        ),
        (
            "fill_refs_verify",
            [
                "py",
                "-3",
                "scripts/sc/llm_fill_acceptance_refs.py",
                "--task-id",
                "{id}",
            ],
        ),
    ]


def _run_step_with_retry(m,
    *,
    root: Path,
    cmd: list[str],
    step_name: str,
    delivery_profile: str,
    explicit_timeout_sec: int | None,
    llm_timeout_sec: int | None,
) -> tuple[int, str, str, dict[str, Any]]:
    timeout_sec = m._resolve_step_timeout_sec(
        step_name,
        delivery_profile=delivery_profile,
        explicit_timeout_sec=explicit_timeout_sec,
        llm_timeout_sec=llm_timeout_sec,
        root=root,
    )
    rc, stdout, stderr = m._run_step(root, cmd, timeout_sec=timeout_sec)
    attempts: list[dict[str, Any]] = [
        {
            "attempt": 1,
            "rc": int(rc),
            "timeout_sec": int(timeout_sec),
            "cmd": list(cmd),
            "stdout": stdout,
            "stderr": stderr,
        }
    ]

    if int(rc) == 124 and step_name in m._RETRYABLE_TIMEOUT_STEPS:
        retry_cmd = list(cmd)
        retry_inner_timeout = llm_timeout_sec
        if m._step_supports_inner_timeout(step_name):
            retry_inner_timeout = m._retry_inner_timeout_sec(
                step_name,
                delivery_profile=delivery_profile,
                llm_timeout_sec=llm_timeout_sec,
                root=root,
            )
            retry_cmd = m._replace_or_append_timeout_arg(retry_cmd, timeout_sec=retry_inner_timeout)
        retry_wrapper_timeout = max(
            int(timeout_sec),
            m._resolve_step_timeout_sec(
                step_name,
                delivery_profile=delivery_profile,
                explicit_timeout_sec=None,
                llm_timeout_sec=retry_inner_timeout,
                root=root,
            ),
        )
        rc, stdout, stderr = m._run_step(root, retry_cmd, timeout_sec=retry_wrapper_timeout)
        attempts.append(
            {
                "attempt": 2,
                "rc": int(rc),
                "timeout_sec": int(retry_wrapper_timeout),
                "cmd": list(retry_cmd),
                "stdout": stdout,
                "stderr": stderr,
            }
        )

    metadata = {
        "retry_count": max(0, len(attempts) - 1),
        "retry_rcs": [int(item["rc"]) for item in attempts],
        "attempt_count": len(attempts),
        "attempts": attempts,
    }
    return int(rc), stdout, stderr, metadata


def _steps(m,
    *,
    align_apply: bool,
    delivery_profile: str,
    llm_timeout_sec: int | None,
    max_rewrite_change_ratio: float = 0.0,
) -> list[tuple[str, list[str]]]:
    align_cmd = [
        "py",
        "-3",
        "scripts/sc/llm_align_acceptance_semantics.py",
        "--task-ids",
        "{id}",
        "--strict-task-selection",
        "--delivery-profile",
        delivery_profile,
    ]
    if llm_timeout_sec is not None:
        align_cmd.extend(["--timeout-sec", str(int(llm_timeout_sec))])
    if float(max_rewrite_change_ratio or 0.0) > 0.0:
        align_cmd.extend(["--max-rewrite-change-ratio", str(float(max_rewrite_change_ratio))])
    if align_apply:
        align_cmd.append("--apply")

    steps: list[tuple[str, list[str]]] = [
        (
            "preflight_extract_guard",
            [
                "py",
                "-3",
                "scripts/python/preflight_acceptance_extract_guard.py",
                "--task-id",
                "{id}",
            ],
        ),
        (
            "extract",
            [
                "py",
                "-3",
                "scripts/sc/llm_extract_task_obligations.py",
                "--task-id",
                "{id}",
                "--delivery-profile",
                delivery_profile,
                "--reuse-last-ok",
                "--explain-reuse-miss",
            ],
        ),
        ("align", align_cmd),
        *_assessment_steps(delivery_profile),
    ]
    if llm_timeout_sec is not None:
        llm_timeout_parts = ["--timeout-sec", str(int(llm_timeout_sec))]
        step_names = {"extract", "coverage", "semantic_gate", "fill_refs_dry", "fill_refs_write", "fill_refs_verify"}
        steps = [
            (name, command + llm_timeout_parts if name in step_names else command)
            for name, command in steps
        ]
    return steps


def _resolve_fill_refs_mode(m, mode: str, *, selected_count: int) -> str:
    if str(mode) == "auto":
        return "none" if int(selected_count) > 1 else "write-verify"
    return str(mode)


def _apply_fill_refs_mode(m,
    steps: list[tuple[str, list[str]]],
    *,
    fill_refs_mode: str,
) -> list[tuple[str, list[str]]]:
    if fill_refs_mode == "write-verify":
        return list(steps)
    if fill_refs_mode == "dry":
        return [(name, cmd) for name, cmd in steps if name not in {"fill_refs_write", "fill_refs_verify"}]
    if fill_refs_mode == "none":
        return [(name, cmd) for name, cmd in steps if name not in m._FILL_REF_STEP_NAMES]
    return list(steps)


def _resolve_downstream_on_extract_fail(m, policy: str, *, selected_count: int) -> str:
    if str(policy) == "auto":
        return "skip-soft" if int(selected_count) > 1 else "continue"
    return str(policy)


def _resolve_downstream_on_extract_family_fail(m, policy: str, *, extract_fail_family: str) -> str:
    family = str(extract_fail_family or "").strip().lower()
    value = str(policy or "").strip().lower()
    if not family or value in {"", "off", "continue"}:
        return ""
    if value in {"skip-soft", "skip-all"}:
        return value
    if value != "auto":
        return ""
    if family in m._EXTRACT_FAIL_FAMILY_AUTO_SKIP_ALL:
        return "skip-all"
    if family in m._EXTRACT_FAIL_FAMILY_AUTO_SKIP_SOFT:
        return "skip-soft"
    return ""


def _resolve_batch_lane(m, mode: str, *, selected_count: int) -> str:
    if str(mode) == "auto":
        return "extract-first" if int(selected_count) > 1 else "standard"
    return str(mode)
