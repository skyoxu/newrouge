#!/usr/bin/env python3
"""Pipeline inspection, git snapshot, and reviewer selection helpers for sc-needs-fix-fast."""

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


def normalize_verdict(value: str | None) -> str:
    raw = (value or "").strip().lower()
    if raw in {"ok", "pass", "passed"}:
        return "OK"
    if raw in {"needs fix", "needs_fix", "need fix", "fail", "failed"}:
        return "Needs Fix"
    return "Unknown"


def resolve_configured_agents(raw_agents: str, *, nf: Any) -> list[str]:
    """Resolve 6.8 execution to deterministic reviewers plus one model reviewer."""
    resolved = [
        str(agent).strip()
        for agent in nf.resolve_llm_review_agents(str(raw_agents or "").strip(), "warn")
        if str(agent).strip()
    ]
    deterministic = [agent for agent in resolved if agent in nf.DETERMINISTIC_AGENTS]
    if any(agent not in nf.DETERMINISTIC_AGENTS for agent in resolved) or not deterministic:
        deterministic.append("code-reviewer")
    return list(dict.fromkeys(deterministic))


def parse_out_dir(stdout: str, *, nf: Any) -> Path | None:
    for line in reversed(stdout.splitlines()):
        m = nf.OUT_RE.search(line)
        if not m:
            continue
        candidate = m.group(1).strip().strip("\"'").strip()
        if candidate:
            p = Path(candidate)
            if p.exists():
                return p
    return None


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def format_agent_timeout_overrides(overrides: dict[str, int]) -> str:
    return ",".join(f"{agent}={int(seconds)}" for agent, seconds in overrides.items() if int(seconds) > 0)


def _iter_latest_pipeline_indices(task_id: str, *, nf: Any) -> list[Path]:
    logs_root = nf.repo_root() / "logs" / "ci"
    if not logs_root.exists():
        return []
    return sorted(
        [item for item in logs_root.rglob(f"sc-review-pipeline-task-{task_id}/latest.json") if item.is_file()],
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )


def resolve_latest_pipeline_payload(task_id: str, *, nf: Any) -> dict[str, Any]:
    for latest_index in nf._iter_latest_pipeline_indices(task_id):
        payload = nf.read_json(latest_index)
        if payload:
            return payload
    return {}


def parse_llm_verdicts(summary_path: Path, *, nf: Any) -> dict[str, str]:
    payload = nf.read_json(summary_path)
    out: dict[str, str] = {}
    review_completed = str(payload.get("completion_status") or "").strip().lower() == "completed"
    for row in payload.get("results", []):
        if not isinstance(row, dict):
            continue
        agent = str(row.get("agent") or "").strip()
        if not agent:
            continue
        details = row.get("details") if isinstance(row.get("details"), dict) else {}
        contract = details.get("review_contract") if isinstance(details.get("review_contract"), dict) else {}
        contract_completed = str(contract.get("completion_status") or "").strip().lower() == "completed"
        contract_errors = details.get("review_contract_errors") if isinstance(details.get("review_contract_errors"), list) else []
        verdict = (
            nf.normalize_verdict(str(details.get("verdict") or ""))
            if review_completed and contract_completed and not contract_errors
            else "Unknown"
        )
        out[agent] = verdict
    return out


def _llm_summary_unknown_only(*, llm_step: dict[str, Any], nf: Any) -> bool:
    summary_file = str(llm_step.get("summary_file") or "").strip()
    if not summary_file:
        rc = int(llm_step.get("rc") or 0)
        status = str(llm_step.get("status") or "").strip().lower()
        return status != "ok" or rc != 0
    summary_path = Path(summary_file)
    if not summary_path.exists():
        rc = int(llm_step.get("rc") or 0)
        status = str(llm_step.get("status") or "").strip().lower()
        return status != "ok" or rc != 0
    payload = nf.read_json(summary_path)
    results = payload.get("results") if isinstance(payload.get("results"), list) else []
    if not results:
        return True
    saw_unknown = False
    for row in results:
        if not isinstance(row, dict):
            continue
        details = row.get("details") if isinstance(row.get("details"), dict) else {}
        verdict = nf.normalize_verdict(str(details.get("verdict") or ""))
        if verdict == "Needs Fix":
            return False
        status = str(row.get("status") or "").strip().lower()
        rc = int(row.get("rc") or 0)
        if verdict == "Unknown" or status != "ok" or rc != 0:
            saw_unknown = True
    step_status = str(llm_step.get("status") or "").strip().lower()
    step_rc = int(llm_step.get("rc") or 0)
    return saw_unknown or step_status != "ok" or step_rc != 0


def _changed_paths_hit_reviewer_anchors(changed_paths: list[str], *, nf: Any) -> bool:
    for raw in changed_paths:
        path = str(raw or "").strip().replace("\\", "/").lower()
        if not path:
            continue
        if path in nf.REVIEWER_ANCHOR_EXACT:
            return True
        if any(path.startswith(prefix) for prefix in nf.REVIEWER_ANCHOR_PREFIXES):
            return True
    return False


def current_git_fingerprint(*, nf: Any) -> dict[str, Any]:
    rc_head, out_head = nf.run_cmd(["git", "rev-parse", "HEAD"], cwd=nf.repo_root(), timeout_sec=30)
    rc_status, out_status = nf.run_cmd(["git", "status", "--short"], cwd=nf.repo_root(), timeout_sec=30)
    return {
        "head": out_head.strip() if rc_head == 0 else "",
        "status_short": sorted([line.rstrip() for line in out_status.splitlines() if line.strip()]) if rc_status == 0 else [],
    }


def find_pipeline_step_dict(summary_payload: dict[str, Any], step_name: str) -> dict[str, Any]:
    for step in summary_payload.get("steps", []):
        if not isinstance(step, dict):
            continue
        if str(step.get("name") or "").strip() == step_name:
            return step
    return {}


def _step_status(summary: dict[str, Any], step_name: str, *, nf: Any) -> str:
    step = nf.find_pipeline_step_dict(summary, step_name)
    return str(step.get("status") or "").strip().lower()


def find_pipeline_step(pipeline_summary_path: Path, step_name: str, *, nf: Any) -> dict[str, Any]:
    payload = nf.read_json(pipeline_summary_path)
    return nf.find_pipeline_step_dict(payload, step_name)


def _git_snapshot_matches(execution_context: dict[str, Any], *, nf: Any) -> bool:
    git_info = execution_context.get("git") if isinstance(execution_context.get("git"), dict) else {}
    previous = {
        "head": str(git_info.get("head") or "").strip(),
        "status_short": sorted([str(line).rstrip() for line in (git_info.get("status_short") or []) if str(line).strip()]),
    }
    current = nf.current_git_fingerprint()
    return previous == current


def _resolve_latest_pipeline_files(task_id: str, *, nf: Any) -> tuple[dict[str, Any], Path | None, Path | None, Path | None]:
    latest_payload = nf.resolve_latest_pipeline_payload(task_id)
    latest_out_raw = str(latest_payload.get("latest_out_dir") or "").strip()
    summary_raw = str(latest_payload.get("summary_path") or "").strip()
    exec_raw = str(latest_payload.get("execution_context_path") or "").strip()
    latest_out_dir = Path(latest_out_raw).resolve() if latest_out_raw else None
    summary_file = Path(summary_raw).resolve() if summary_raw else None
    execution_context_file = Path(exec_raw).resolve() if exec_raw else None
    return latest_payload, latest_out_dir, summary_file, execution_context_file


def _ordered_agent_subset(configured_agents: list[str], candidate_agents: set[str]) -> list[str]:
    return [agent for agent in configured_agents if agent in candidate_agents]


def prefer_targeted_agents_by_change_scope(
    *,
    configured_agents: list[str],
    current_agents: list[str],
    current_source: str,
    change_scope: dict[str, Any] | None,
) -> tuple[list[str], str]:
    """Narrow 6.8 by surface without switching model reviewer identity."""
    _ = configured_agents
    if str(current_source or "").strip() != "configured-defaults":
        return list(current_agents), current_source
    scope = change_scope if isinstance(change_scope, dict) else {}
    changed_paths = [
        str(item or "").strip().replace("\\", "/").lower()
        for item in list(scope.get("changed_paths") or [])
        if str(item or "").strip()
    ]
    if not changed_paths:
        return list(current_agents), current_source
    return list(current_agents), "change-scope-targeted"


def _extract_agents_from_agent_review(agent_review_payload: dict[str, Any], configured_agents: list[str], *, nf: Any) -> list[str]:
    candidate_agents: set[str] = set()
    findings = agent_review_payload.get("findings")
    if not isinstance(findings, list):
        return []
    for finding in findings:
        if not isinstance(finding, dict):
            continue
        category = str(finding.get("category") or "").strip()
        owner_step = str(finding.get("owner_step") or "").strip()
        if category != "llm-review" and owner_step != "sc-llm-review":
            continue
        finding_id = str(finding.get("finding_id") or "").strip()
        for agent in configured_agents:
            if finding_id.startswith(f"llm-{agent}-"):
                candidate_agents.add(agent)
    return nf._ordered_agent_subset(configured_agents, candidate_agents)


def _extract_agents_from_llm_summary(llm_summary_payload: dict[str, Any], configured_agents: list[str], *, nf: Any) -> list[str]:
    candidate_agents: set[str] = set()
    configured_set = set(configured_agents)
    for row in llm_summary_payload.get("results", []):
        if not isinstance(row, dict):
            continue
        agent = str(row.get("agent") or "").strip()
        if not agent or agent not in configured_set:
            continue
        details = row.get("details") if isinstance(row.get("details"), dict) else {}
        verdict = nf.normalize_verdict(str(details.get("verdict") or ""))
        status = str(row.get("status") or "").strip().lower()
        rc = int(row.get("rc") or 0)
        if verdict != "OK" or rc != 0 or status != "ok":
            candidate_agents.add(agent)
    return nf._ordered_agent_subset(configured_agents, candidate_agents)


def infer_initial_run_agents(task_id: str, configured_agents: list[str], *, nf: Any) -> tuple[list[str], str]:
    latest_payload, latest_out_dir, summary_file, _exec_ctx = nf._resolve_latest_pipeline_files(task_id)
    if not latest_payload or latest_out_dir is None or summary_file is None:
        return list(configured_agents), "configured-defaults"
    agent_review_path = latest_out_dir / "agent-review.json"
    if agent_review_path.exists():
        hit_agents = nf._extract_agents_from_agent_review(nf.read_json(agent_review_path), configured_agents)
        if hit_agents:
            return hit_agents, "previous-agent-review"
    summary_payload = nf.read_json(summary_file)
    llm_step = nf.find_pipeline_step_dict(summary_payload, "sc-llm-review")
    llm_summary_raw = str(llm_step.get("summary_file") or "").strip()
    llm_summary_path = Path(llm_summary_raw).resolve() if llm_summary_raw else None
    if llm_summary_path and llm_summary_path.exists():
        hit_agents = nf._extract_agents_from_llm_summary(nf.read_json(llm_summary_path), configured_agents)
        if hit_agents:
            return hit_agents, "previous-llm-summary"
    return list(configured_agents), "configured-defaults"


def prefer_precise_llm_summary_agents(
    *,
    task_id: str,
    delivery_profile: str,
    diff_mode: str,
    configured_agents: list[str],
    current_agents: list[str],
    current_source: str,
    nf: Any,
) -> tuple[list[str], str]:
    if str(delivery_profile or "").strip().lower() not in {"fast-ship", "playable-ea"}:
        return list(current_agents), current_source
    if str(diff_mode or "").strip().lower() != "summary" or not current_agents:
        return list(current_agents), current_source
    _latest_payload, _latest_out_dir, summary_file, _exec_ctx = nf._resolve_latest_pipeline_files(task_id)
    if summary_file is None or not summary_file.exists():
        return list(current_agents), current_source
    llm_step = nf.find_pipeline_step_dict(nf.read_json(summary_file), "sc-llm-review")
    llm_summary_raw = str(llm_step.get("summary_file") or "").strip()
    llm_summary_path = Path(llm_summary_raw).resolve() if llm_summary_raw else None
    if llm_summary_path is None or not llm_summary_path.exists():
        return list(current_agents), current_source
    precise_agents = nf._extract_agents_from_llm_summary(nf.read_json(llm_summary_path), configured_agents)
    precise_subset = [agent for agent in precise_agents if agent in set(current_agents)]
    if not precise_subset or len(precise_subset) >= len(current_agents):
        return list(current_agents), current_source
    return precise_subset, "previous-llm-summary-precise"


def bind_inspect_helpers(nf: Any) -> dict[str, Any]:
    return {
        "normalize_verdict": normalize_verdict,
        "resolve_configured_agents": _bind(resolve_configured_agents, nf),
        "parse_out_dir": _bind(parse_out_dir, nf),
        "read_json": read_json,
        "format_agent_timeout_overrides": format_agent_timeout_overrides,
        "_iter_latest_pipeline_indices": _bind(_iter_latest_pipeline_indices, nf),
        "resolve_latest_pipeline_payload": _bind(resolve_latest_pipeline_payload, nf),
        "parse_llm_verdicts": _bind(parse_llm_verdicts, nf),
        "_llm_summary_unknown_only": _bind(_llm_summary_unknown_only, nf),
        "_changed_paths_hit_reviewer_anchors": _bind(_changed_paths_hit_reviewer_anchors, nf),
        "current_git_fingerprint": _bind(current_git_fingerprint, nf),
        "find_pipeline_step_dict": find_pipeline_step_dict,
        "_step_status": _bind(_step_status, nf),
        "find_pipeline_step": _bind(find_pipeline_step, nf),
        "_git_snapshot_matches": _bind(_git_snapshot_matches, nf),
        "_resolve_latest_pipeline_files": _bind(_resolve_latest_pipeline_files, nf),
        "_ordered_agent_subset": _ordered_agent_subset,
        "prefer_targeted_agents_by_change_scope": prefer_targeted_agents_by_change_scope,
        "_extract_agents_from_agent_review": _bind(_extract_agents_from_agent_review, nf),
        "_extract_agents_from_llm_summary": _bind(_extract_agents_from_llm_summary, nf),
        "infer_initial_run_agents": _bind(infer_initial_run_agents, nf),
        "prefer_precise_llm_summary_agents": _bind(prefer_precise_llm_summary_agents, nf),
    }
