#!/usr/bin/env python3
"""Common constants, JSON/git helpers, and profile/ceiling guards for run_review_pipeline."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ACCEPTANCE_PRECHECK_STEP_GROUPS: dict[str, list[str]] = {
    "adr": ["adr-compliance"],
    "links": ["task-links-validate", "task-test-refs", "acceptance-refs", "acceptance-anchors"],
    "subtasks": ["subtasks-coverage"],
    "overlay": ["validate-task-overlays"],
    "contracts": ["validate-contracts"],
    "arch": ["architecture-boundary"],
    "build": ["dotnet-build-warnaserror"],
}

REUSE_MODES = {
    "none",
    "full-clean-reuse",
    "deterministic-only-reuse",
    "sc-test-reuse",
    "mixed-reuse",
}

LLM_REVIEWER_NARROW_ALLOWED_PREFIXES = (
    ".taskmaster/",
    "examples/taskmaster/",
    "docs/architecture/",
    "docs/adr/",
    "docs/prd/",
    "execution-plans/",
    "decision-logs/",
    "scripts/sc/templates/llm_review/",
)

LLM_REVIEWER_NARROW_ALLOWED_EXACT = {
    "workflow.md",
    "workflow.example.md",
    "scripts/sc/run_review_pipeline.py",
    "scripts/sc/llm_review_needs_fix_fast.py",
    "scripts/sc/README.md",
}

DIRTY_WORKTREE_CHANGED_PATHS_CEILING = 20
DIRTY_WORKTREE_UNSAFE_PATHS_CEILING = 8
PROFILE_DRIFT_CHANGED_PATHS_CEILING = 8
PROFILE_DRIFT_UNSAFE_PATHS_CEILING = 1
TECHNICAL_DEBT_SYNC_ERROR_RC = 13


def current_git_fingerprint() -> dict[str, Any]:
    from _util import repo_root, run_cmd

    rc_head, out_head = run_cmd(["git", "rev-parse", "HEAD"], cwd=repo_root(), timeout_sec=30)
    rc_status, out_status = run_cmd(["git", "status", "--short"], cwd=repo_root(), timeout_sec=30)
    return {
        "head": out_head.strip() if rc_head == 0 else "",
        "status_short": sorted([line.rstrip() for line in out_status.splitlines() if line.strip()]) if rc_status == 0 else [],
    }


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def read_execution_context(out_dir: Path) -> dict[str, Any]:
    return read_json(out_dir / "execution-context.json")


def normalize_profile_value(value: str | None) -> str:
    return str(value or "").strip().lower()


def normalize_scope_paths(values: list[Any] | None) -> list[str]:
    normalized: list[str] = []
    for item in list(values or []):
        text = str(item or "").strip().replace("\\", "/")
        if text:
            normalized.append(text)
    return normalized


def resolve_pipeline_profiles(
    *,
    requested_delivery_profile: str | None,
    requested_security_profile: str | None,
    source_execution_context: dict[str, Any] | None,
    inherit_from_source: bool,
    allow_profile_reselect: bool = False,
    pipe_mod: Any,
) -> tuple[str, str]:
    source_context = source_execution_context if isinstance(source_execution_context, dict) else {}
    source_delivery_profile = normalize_profile_value(source_context.get("delivery_profile"))
    source_security_profile = normalize_profile_value(source_context.get("security_profile"))
    explicit_delivery_profile = (
        pipe_mod.resolve_delivery_profile(requested_delivery_profile) if requested_delivery_profile else ""
    )
    explicit_security_profile = normalize_profile_value(requested_security_profile)

    profile_locked = bool(source_delivery_profile) and (inherit_from_source or not allow_profile_reselect)
    security_locked = bool(source_security_profile) and (inherit_from_source or not allow_profile_reselect)

    if profile_locked:
        if explicit_delivery_profile and explicit_delivery_profile != source_delivery_profile:
            raise RuntimeError(
                f"delivery profile mismatch: source run uses {source_delivery_profile}, explicit request uses {explicit_delivery_profile}."
            )
        delivery_profile = source_delivery_profile
    else:
        delivery_profile = pipe_mod.resolve_delivery_profile(requested_delivery_profile)

    if security_locked:
        if explicit_security_profile and explicit_security_profile != source_security_profile:
            raise RuntimeError(
                f"security profile mismatch: source run uses {source_security_profile}, explicit request uses {explicit_security_profile}."
            )
        security_profile = source_security_profile
    else:
        security_profile = normalize_profile_value(
            requested_security_profile or pipe_mod.default_security_profile_for_delivery(delivery_profile)
        )
    return delivery_profile, security_profile


def derive_delivery_profile_floor_helper(
    *,
    delivery_profile: str,
    security_profile: str,
    change_scope: dict[str, Any] | None,
    explicit_security_profile: bool,
    pipe_mod: Any,
) -> dict[str, Any]:
    return pipe_mod.derive_delivery_profile_floor(
        delivery_profile=delivery_profile,
        security_profile=security_profile,
        change_scope=change_scope,
        explicit_security_profile=explicit_security_profile,
    )


def derive_profile_floor_change_scope(
    *,
    source_execution_context: dict[str, Any] | None,
    current_git: dict[str, Any],
    pipe_mod: Any,
) -> dict[str, Any]:
    source_context = source_execution_context if isinstance(source_execution_context, dict) else {}
    previous_git = source_context.get("git") if isinstance(source_context.get("git"), dict) else None
    if not isinstance(previous_git, dict):
        return {}
    return pipe_mod.classify_change_scope_between_snapshots(previous_git=previous_git, current_git=current_git)


def load_latest_task_execution_context(task_id: str, *, pipe_mod: Any) -> dict[str, Any] | None:
    try:
        out_dir, _summary, _state = pipe_mod._load_source_run(task_id, None)
    except Exception:
        return None
    execution_context = read_execution_context(out_dir)
    return execution_context if execution_context else None


def detect_latest_profile_drift(
    *,
    current_out_dir: Path,
    task_id: str,
    delivery_profile: str,
    security_profile: str,
    pipe_mod: Any,
) -> dict[str, Any] | None:
    logs_root = pipe_mod.repo_root() / "logs" / "ci"
    if not logs_root.exists():
        return None
    current_out_dir_resolved = current_out_dir.resolve()
    candidates = sorted(
        [item for item in logs_root.rglob(f"sc-review-pipeline-task-{task_id}-*") if item.is_dir()],
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )
    for candidate in candidates:
        if candidate.resolve() == current_out_dir_resolved:
            continue
        execution_context = read_execution_context(candidate)
        if not execution_context:
            continue
        previous_delivery_profile = normalize_profile_value(execution_context.get("delivery_profile"))
        previous_security_profile = normalize_profile_value(execution_context.get("security_profile"))
        if not previous_delivery_profile:
            continue
        if previous_delivery_profile == delivery_profile and previous_security_profile == security_profile:
            return None
        return {
            "kind": "profile_drift",
            "previous_run_id": str(execution_context.get("run_id") or "").strip(),
            "previous_out_dir": str(candidate),
            "previous_delivery_profile": previous_delivery_profile,
            "previous_security_profile": previous_security_profile,
            "current_delivery_profile": delivery_profile,
            "current_security_profile": security_profile,
        }
    return None


def derive_change_scope_ceiling_guard(
    *,
    change_scope: dict[str, Any] | None,
    profile_drift: dict[str, Any] | None,
) -> dict[str, Any] | None:
    scope = change_scope if isinstance(change_scope, dict) else {}
    changed_paths = normalize_scope_paths(list(scope.get("changed_paths") or []))
    unsafe_paths = normalize_scope_paths(list(scope.get("unsafe_paths") or []))
    if not changed_paths and not unsafe_paths:
        return None
    deterministic_strategy = str(scope.get("deterministic_strategy") or "").strip()
    if deterministic_strategy == "reuse-latest" and not unsafe_paths:
        return None

    profile_drift_present = isinstance(profile_drift, dict) and bool(profile_drift)
    kind = ""
    if len(unsafe_paths) > DIRTY_WORKTREE_UNSAFE_PATHS_CEILING:
        kind = "dirty_worktree_unsafe_paths_ceiling"
    elif len(changed_paths) > DIRTY_WORKTREE_CHANGED_PATHS_CEILING:
        kind = "dirty_worktree_changed_paths_ceiling"
    elif profile_drift_present and (
        len(unsafe_paths) >= PROFILE_DRIFT_UNSAFE_PATHS_CEILING or len(changed_paths) > PROFILE_DRIFT_CHANGED_PATHS_CEILING
    ):
        kind = "profile_drift_change_scope_ceiling"
    if not kind:
        return None

    return {
        "kind": kind,
        "blocked": True,
        "recommended_path": "inspect",
        "deterministic_strategy": deterministic_strategy,
        "changed_paths_count": len(changed_paths),
        "unsafe_paths_count": len(unsafe_paths),
        "allow_override_flag": "--allow-large-change-scope-rerun",
        "changed_paths_sample": changed_paths[:5],
        "unsafe_paths_sample": unsafe_paths[:5],
        "profile_drift_present": profile_drift_present,
        "ceilings": {
            "changed_paths": DIRTY_WORKTREE_CHANGED_PATHS_CEILING,
            "unsafe_paths": DIRTY_WORKTREE_UNSAFE_PATHS_CEILING,
            "profile_drift_changed_paths": PROFILE_DRIFT_CHANGED_PATHS_CEILING,
            "profile_drift_unsafe_paths": PROFILE_DRIFT_UNSAFE_PATHS_CEILING,
        },
    }


def derive_rerun_forbidden_payload(active_guard: dict[str, Any] | None) -> dict[str, Any] | None:
    guard = active_guard if isinstance(active_guard, dict) else {}
    if not bool(guard.get("blocked")):
        return None
    kind = str(guard.get("kind") or "").strip()
    if not kind:
        return None
    override_flag = str(guard.get("allow_override_flag") or "").strip()
    if not override_flag:
        if kind == "repeat_deterministic_failure":
            override_flag = "--allow-repeat-deterministic-failures"
        elif kind in {
            "dirty_worktree_unsafe_paths_ceiling",
            "dirty_worktree_changed_paths_ceiling",
            "profile_drift_change_scope_ceiling",
        }:
            override_flag = "--allow-large-change-scope-rerun"
        else:
            override_flag = "--allow-full-rerun"
    return {
        "blocked": True,
        "kind": kind,
        "recommended_path": str(guard.get("recommended_path") or "").strip(),
        "override_flag": override_flag,
    }


def normalize_llm_verdict(value: str | None) -> str:
    raw = str(value or "").strip().lower()
    if raw in {"ok", "pass", "passed"}:
        return "OK"
    if raw in {"needs fix", "needs_fix", "need fix", "fail", "failed"}:
        return "Needs Fix"
    return "Unknown"


def resolve_summary_path(raw_path: str, *, pipe_mod: Any) -> Path | None:
    raw_text = str(raw_path or "").strip()
    if not raw_text:
        return None
    candidate = Path(raw_text)
    if not candidate.is_absolute():
        candidate = (pipe_mod.repo_root() / candidate).resolve()
    return candidate if candidate.exists() else None


def llm_step_is_clean(step: dict[str, Any], *, pipe_mod: Any) -> bool:
    if str(step.get("status") or "").strip().lower() != "ok":
        return False
    summary_path = pipe_mod._resolve_summary_path(str(step.get("summary_file") or "").strip())
    if summary_path is None:
        return False
    payload = read_json(summary_path)
    results = payload.get("results") if isinstance(payload.get("results"), list) else []
    if not results:
        return False
    for row in results:
        if not isinstance(row, dict):
            return False
        status = str(row.get("status") or "").strip().lower()
        rc = int(row.get("rc") or 0)
        details = row.get("details") if isinstance(row.get("details"), dict) else {}
        verdict = normalize_llm_verdict(str(details.get("verdict") or ""))
        if rc != 0 or status != "ok" or verdict != "OK":
            return False
    return True


def build_step_map(summary: dict[str, Any]) -> dict[str, dict[str, Any]]:
    steps = summary.get("steps") if isinstance(summary.get("steps"), list) else []
    return {
        str(step.get("name") or "").strip(): step
        for step in steps
        if isinstance(step, dict) and str(step.get("name") or "").strip()
    }


def bind_common_helpers(pipe_mod: Any) -> dict[str, Any]:
    return {
        "current_git_fingerprint": current_git_fingerprint,
        "_utc_now_iso": utc_now_iso,
        "_read_json": read_json,
        "_read_execution_context": read_execution_context,
        "_normalize_profile_value": normalize_profile_value,
        "_normalize_scope_paths": normalize_scope_paths,
        "_resolve_pipeline_profiles": lambda **kw: resolve_pipeline_profiles(**kw, pipe_mod=pipe_mod),
        "_derive_delivery_profile_floor": lambda **kw: derive_delivery_profile_floor_helper(**kw, pipe_mod=pipe_mod),
        "_derive_profile_floor_change_scope": lambda **kw: derive_profile_floor_change_scope(**kw, pipe_mod=pipe_mod),
        "_load_latest_task_execution_context": lambda task_id: load_latest_task_execution_context(task_id, pipe_mod=pipe_mod),
        "_detect_latest_profile_drift": lambda **kw: detect_latest_profile_drift(**kw, pipe_mod=pipe_mod),
        "_derive_change_scope_ceiling_guard": derive_change_scope_ceiling_guard,
        "_derive_rerun_forbidden_payload": derive_rerun_forbidden_payload,
        "_normalize_llm_verdict": normalize_llm_verdict,
        "_resolve_summary_path": lambda raw_path: resolve_summary_path(raw_path, pipe_mod=pipe_mod),
        "_llm_step_is_clean": lambda step: llm_step_is_clean(step, pipe_mod=pipe_mod),
        "_build_step_map": build_step_map,
    }
