#!/usr/bin/env python3
"""Pipeline step reuse lookup and artifact materialization helpers."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from _review_pipeline_common import build_step_map, normalize_profile_value, read_json


def _evaluate_candidate_git_scope(
    *,
    execution_context: dict[str, Any],
    git_fingerprint: dict[str, Any],
    include_sc_test_flag: bool = False,
    pipe_mod: Any,
) -> tuple[bool, dict[str, Any]]:
    current_head = str(git_fingerprint.get("head") or "").strip()
    current_status = sorted([str(line).rstrip() for line in (git_fingerprint.get("status_short") or []) if str(line).strip()])
    git_info = execution_context.get("git") if isinstance(execution_context.get("git"), dict) else {}
    previous_status = sorted([str(line).rstrip() for line in (git_info.get("status_short") or []) if str(line).strip()])
    exact_match = str(git_info.get("head") or "").strip() == current_head and previous_status == current_status
    if exact_match:
        scope: dict[str, Any] = {"deterministic_strategy": "reuse-latest", "changed_paths": [], "unsafe_paths": []}
        if include_sc_test_flag:
            scope["sc_test_reuse_allowed"] = True
        return True, scope
    return False, pipe_mod.classify_change_scope_between_snapshots(previous_git=git_info, current_git=git_fingerprint)


def _iter_reuse_candidates(
    *,
    out_dir: Path,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    skip_self: bool,
    require_summary: bool,
    pipe_mod: Any,
) -> list[tuple[Path, Path, dict[str, Any], dict[str, Any]]]:
    logs_root = pipe_mod.repo_root() / "logs" / "ci"
    if not logs_root.exists():
        return []
    out_resolved = out_dir.resolve()
    candidates = sorted(
        [item for item in logs_root.rglob(f"sc-review-pipeline-task-{task_id}-*") if item.is_dir()],
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )
    matched: list[tuple[Path, Path, dict[str, Any], dict[str, Any]]] = []
    for candidate in candidates:
        if skip_self and candidate.resolve() == out_resolved:
            continue
        summary_path = candidate / "summary.json"
        execution_context_path = candidate / "execution-context.json"
        if not summary_path.exists() or not execution_context_path.exists():
            continue
        summary = read_json(summary_path)
        execution_context = read_json(execution_context_path)
        if (require_summary and not summary) or not execution_context:
            continue
        if normalize_profile_value(execution_context.get("delivery_profile")) != delivery_profile:
            continue
        if normalize_profile_value(execution_context.get("security_profile")) != security_profile:
            continue
        matched.append((candidate, summary_path, summary, execution_context))
    return matched


def _materialize_reused_step(
    *,
    out_dir: Path,
    step_name: str,
    source_step: dict[str, Any],
    header: str,
    candidate: Path,
    summary_path: Path,
    change_scope: dict[str, Any],
    extra_lines: list[str] | None = None,
    pipe_mod: Any,
) -> dict[str, Any]:
    snapshot_dir, snapshot_summary = pipe_mod._snapshot_step_artifacts(
        step=source_step, out_dir=out_dir, step_name=step_name
    )
    log_path = out_dir / f"{step_name}.log"
    lines = [
        header,
        f"source_run_dir={candidate}",
        f"source_summary={summary_path}",
        f"change_scope_strategy={str(change_scope.get('deterministic_strategy') or '').strip()}",
        f"changed_paths={json.dumps(change_scope.get('changed_paths') or [], ensure_ascii=False)}",
        f"step_name={step_name}",
        f"reported_out_dir={snapshot_dir}",
        f"summary_file={snapshot_summary}",
        *(extra_lines or []),
    ]
    pipe_mod.write_text(log_path, "\n".join(lines) + "\n")
    return {
        "name": step_name,
        "cmd": list(source_step.get("cmd") or []),
        "rc": 0,
        "status": "ok",
        "log": str(log_path),
        "reported_out_dir": snapshot_dir,
        "summary_file": snapshot_summary,
    }


def find_reusable_sc_test_step(
    *, out_dir: Path, task_id: str, delivery_profile: str, security_profile: str,
    planned_cmd: list[str], git_fingerprint: dict[str, Any], pipe_mod: Any,
) -> dict[str, Any] | None:
    normalized_planned_cmd = pipe_mod._normalize_cmd_for_reuse(planned_cmd)
    for candidate, summary_path, summary, execution_context in _iter_reuse_candidates(
        out_dir=out_dir, task_id=task_id, delivery_profile=delivery_profile,
        security_profile=security_profile, skip_self=False, require_summary=True, pipe_mod=pipe_mod,
    ):
        exact_match, change_scope = _evaluate_candidate_git_scope(
            execution_context=execution_context, git_fingerprint=git_fingerprint,
            include_sc_test_flag=True, pipe_mod=pipe_mod,
        )
        if not exact_match and str(delivery_profile or "").strip().lower() == "standard":
            continue
        if not bool(change_scope.get("sc_test_reuse_allowed")):
            continue
        sc_test_step = build_step_map(summary).get("sc-test")
        if not isinstance(sc_test_step, dict) or str(sc_test_step.get("status") or "").strip().lower() != "ok":
            continue
        if pipe_mod._normalize_cmd_for_reuse(list(sc_test_step.get("cmd") or [])) != normalized_planned_cmd:
            continue
        source_dir_raw = str(sc_test_step.get("reported_out_dir") or "").strip()
        source_summary_raw = str(sc_test_step.get("summary_file") or "").strip()
        target_dir = out_dir / "child-artifacts" / "sc-test"
        if source_dir_raw and Path(source_dir_raw).is_dir():
            snapshot_dir, snapshot_summary = pipe_mod._snapshot_directory(source_dir=Path(source_dir_raw), target_dir=target_dir)
        elif source_summary_raw and Path(source_summary_raw).is_file():
            target_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(Path(source_summary_raw), target_dir / "summary.json")
            snapshot_dir, snapshot_summary = str(target_dir), str(target_dir / "summary.json")
        else:
            continue
        log_path = out_dir / "sc-test.log"
        header = (
            "[sc-review-pipeline] reused sc-test from matching git snapshot"
            if exact_match
            else "[sc-review-pipeline] reused sc-test after semantic-only git delta"
        )
        pipe_mod.write_text(
            log_path,
            "\n".join([
                header,
                f"source_run_dir={candidate}",
                f"source_summary={summary_path}",
                f"source_step_summary={source_summary_raw}",
                f"change_scope_strategy={str(change_scope.get('deterministic_strategy') or '').strip()}",
                f"changed_paths={json.dumps(change_scope.get('changed_paths') or [], ensure_ascii=False)}",
                f"SC_TEST status=ok out={snapshot_dir}",
            ]) + "\n",
        )
        return {
            "name": "sc-test", "cmd": planned_cmd, "rc": 0, "status": "ok",
            "log": str(log_path), "reported_out_dir": snapshot_dir, "summary_file": snapshot_summary,
        }
    return None


def find_reusable_clean_pipeline_steps(
    *, out_dir: Path, task_id: str, delivery_profile: str, security_profile: str,
    planned_steps: list[tuple[str, list[str], int, bool]], git_fingerprint: dict[str, Any], pipe_mod: Any,
) -> list[dict[str, Any]] | None:
    normalized_planned = {
        step_name: pipe_mod._normalize_cmd_for_reuse(cmd)
        for step_name, cmd, _timeout_sec, skipped in planned_steps if not skipped
    }
    if not normalized_planned:
        return None
    for candidate, summary_path, summary, execution_context in _iter_reuse_candidates(
        out_dir=out_dir, task_id=task_id, delivery_profile=delivery_profile,
        security_profile=security_profile, skip_self=True, require_summary=True, pipe_mod=pipe_mod,
    ):
        if str(summary.get("status") or "").strip().lower() != "ok":
            continue
        exact_match, change_scope = _evaluate_candidate_git_scope(
            execution_context=execution_context, git_fingerprint=git_fingerprint, pipe_mod=pipe_mod,
        )
        if not exact_match and str(change_scope.get("deterministic_strategy") or "").strip() != "reuse-latest":
            continue
        step_map = build_step_map(summary)
        llm_step = step_map.get("sc-llm-review")
        if not isinstance(llm_step, dict) or not pipe_mod._llm_step_is_clean(llm_step):
            continue
        header = (
            "[sc-review-pipeline] reused latest successful full pipeline"
            if exact_match
            else "[sc-review-pipeline] reused latest successful full pipeline after non-task doc delta"
        )
        reused_steps: list[dict[str, Any]] = []
        for step_name, planned_cmd in normalized_planned.items():
            source_step = step_map.get(step_name)
            if (
                not isinstance(source_step, dict)
                or str(source_step.get("status") or "").strip().lower() != "ok"
                or pipe_mod._normalize_cmd_for_reuse(list(source_step.get("cmd") or [])) != planned_cmd
            ):
                reused_steps = []
                break
            reused_steps.append(_materialize_reused_step(
                out_dir=out_dir, step_name=step_name, source_step=source_step, header=header,
                candidate=candidate, summary_path=summary_path, change_scope=change_scope, pipe_mod=pipe_mod,
            ))
        if reused_steps:
            return reused_steps
    return None


def find_reusable_deterministic_steps_from_llm_only_failure(
    *, out_dir: Path, task_id: str, delivery_profile: str, security_profile: str,
    planned_steps: list[tuple[str, list[str], int, bool]], git_fingerprint: dict[str, Any], pipe_mod: Any,
) -> list[dict[str, Any]] | None:
    planned_map = {
        step_name: pipe_mod._normalize_cmd_for_reuse(cmd)
        for step_name, cmd, _timeout_sec, skipped in planned_steps
        if not skipped and step_name in {"sc-test", "sc-acceptance-check"}
    }
    if set(planned_map) != {"sc-test", "sc-acceptance-check"}:
        return None
    for candidate, summary_path, summary, execution_context in _iter_reuse_candidates(
        out_dir=out_dir, task_id=task_id, delivery_profile=delivery_profile,
        security_profile=security_profile, skip_self=True, require_summary=True, pipe_mod=pipe_mod,
    ):
        exact_match, change_scope = _evaluate_candidate_git_scope(
            execution_context=execution_context, git_fingerprint=git_fingerprint, pipe_mod=pipe_mod,
        )
        if not exact_match and str(delivery_profile or "").strip().lower() == "standard":
            continue
        if not exact_match and str(change_scope.get("deterministic_strategy") or "").strip() != "reuse-latest":
            continue
        step_map = build_step_map(summary)
        llm_step = step_map.get("sc-llm-review")
        if not isinstance(llm_step, dict):
            continue
        if str(llm_step.get("status") or "").strip().lower() == "ok" and pipe_mod._llm_step_is_clean(llm_step):
            continue
        header = (
            "[sc-review-pipeline] reused deterministic steps from prior llm-only failure"
            if exact_match
            else "[sc-review-pipeline] reused deterministic steps after task-semantic/doc delta; llm will rerun"
        )
        extra = [f"llm_step_status={str(llm_step.get('status') or '').strip()}"]
        reused_steps: list[dict[str, Any]] = []
        for step_name, planned_cmd in planned_map.items():
            source_step = step_map.get(step_name)
            if (
                not isinstance(source_step, dict)
                or str(source_step.get("status") or "").strip().lower() != "ok"
                or pipe_mod._normalize_cmd_for_reuse(list(source_step.get("cmd") or [])) != planned_cmd
            ):
                reused_steps = []
                break
            reused_steps.append(_materialize_reused_step(
                out_dir=out_dir, step_name=step_name, source_step=source_step, header=header,
                candidate=candidate, summary_path=summary_path, change_scope=change_scope,
                extra_lines=extra, pipe_mod=pipe_mod,
            ))
        if reused_steps:
            return reused_steps
    return None


def find_reusable_successful_acceptance_step(
    *, out_dir: Path, task_id: str, delivery_profile: str, security_profile: str,
    planned_cmd: list[str], git_fingerprint: dict[str, Any], pipe_mod: Any,
) -> dict[str, Any] | None:
    normalized_planned_cmd = pipe_mod._normalize_cmd_for_reuse(planned_cmd)
    for candidate, summary_path, summary, execution_context in _iter_reuse_candidates(
        out_dir=out_dir, task_id=task_id, delivery_profile=delivery_profile,
        security_profile=security_profile, skip_self=True, require_summary=False, pipe_mod=pipe_mod,
    ):
        exact_match, change_scope = _evaluate_candidate_git_scope(
            execution_context=execution_context, git_fingerprint=git_fingerprint, pipe_mod=pipe_mod,
        )
        if not exact_match and str(change_scope.get("deterministic_strategy") or "").strip() != "reuse-latest":
            continue
        source_step = build_step_map(summary).get("sc-acceptance-check")
        if not isinstance(source_step, dict) or str(source_step.get("status") or "").strip().lower() != "ok":
            continue
        source_cmd = list(source_step.get("cmd") or [])
        source_summary_path = pipe_mod._resolve_summary_path(str(source_step.get("summary_file") or "").strip())
        if pipe_mod._normalize_cmd_for_reuse(source_cmd) != normalized_planned_cmd:
            if not pipe_mod._acceptance_summary_covers_planned_groups(
                summary_path=source_summary_path, planned_cmd=planned_cmd
            ):
                continue
        snapshot_dir, snapshot_summary = pipe_mod._snapshot_step_artifacts(
            step=source_step, out_dir=out_dir, step_name="sc-acceptance-check"
        )
        log_path = out_dir / "sc-acceptance-preflight.log"
        header = (
            "[sc-review-pipeline] skipped acceptance preflight because matching acceptance already succeeded"
            if exact_match
            else "[sc-review-pipeline] skipped acceptance preflight after semantic/doc delta because matching acceptance already succeeded"
        )
        pipe_mod.write_text(
            log_path,
            "\n".join([
                header,
                f"source_run_dir={candidate}",
                f"source_summary={summary_path}",
                f"change_scope_strategy={str(change_scope.get('deterministic_strategy') or '').strip()}",
                f"changed_paths={json.dumps(change_scope.get('changed_paths') or [], ensure_ascii=False)}",
                f"reported_out_dir={snapshot_dir}",
                f"summary_file={snapshot_summary}",
            ]) + "\n",
        )
        return {
            "name": "sc-acceptance-check", "cmd": source_cmd, "rc": 0, "status": "ok",
            "log": str(log_path), "reported_out_dir": snapshot_dir, "summary_file": snapshot_summary,
        }
    return None


def bind_reuse_helpers(pipe_mod: Any) -> dict[str, Any]:
    return {
        "_find_reusable_sc_test_step": lambda **kw: find_reusable_sc_test_step(**kw, pipe_mod=pipe_mod),
        "_find_reusable_clean_pipeline_steps": lambda **kw: find_reusable_clean_pipeline_steps(**kw, pipe_mod=pipe_mod),
        "_find_reusable_deterministic_steps_from_llm_only_failure": lambda **kw: find_reusable_deterministic_steps_from_llm_only_failure(
            **kw, pipe_mod=pipe_mod
        ),
        "_find_reusable_successful_acceptance_step": lambda **kw: find_reusable_successful_acceptance_step(
            **kw, pipe_mod=pipe_mod
        ),
    }
