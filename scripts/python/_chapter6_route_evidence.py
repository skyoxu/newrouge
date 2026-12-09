"""Read route evidence and classify residual findings."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _contains_repo_noise_token(m, value: Any) -> bool:
    text = str(value or "").strip().lower()
    if not text:
        return False
    return any(token in text for token in m._REPO_NOISE_TOKENS)


def _resolve_path(m, root: Path, raw_value: str) -> Path | None:
    value = str(raw_value or "").strip()
    if not value:
        return None
    path = Path(value)
    if not path.is_absolute():
        path = root / path
    return path.resolve()


def _read_json(m, path: Path | None) -> dict[str, Any]:
    if path is None or not path.exists():
        return {}
    try:
        payload = m.codec.strict_json_loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _load_execution_context(m, root: Path, payload: dict[str, Any]) -> dict[str, Any]:
    inspection = payload.get("inspection") if isinstance(payload.get("inspection"), dict) else {}
    paths = inspection.get("paths") if isinstance(inspection.get("paths"), dict) else {}
    execution_context_path = m._resolve_path(root, str(paths.get("execution_context") or ""))
    return m._read_json(execution_context_path)


def _load_agent_review(m, root: Path, payload: dict[str, Any]) -> dict[str, Any]:
    inspection = payload.get("inspection") if isinstance(payload.get("inspection"), dict) else {}
    paths = inspection.get("paths") if isinstance(inspection.get("paths"), dict) else {}
    out_dir = m._resolve_path(root, str(paths.get("out_dir") or ""))
    if out_dir is None:
        return {}
    return m._read_json(out_dir / "agent-review.json")


def _load_low_priority_findings(m, root: Path, payload: dict[str, Any]) -> list[dict[str, str]]:
    inspection = payload.get("inspection") if isinstance(payload.get("inspection"), dict) else {}
    paths = inspection.get("paths") if isinstance(inspection.get("paths"), dict) else {}
    out_dir = m._resolve_path(root, str(paths.get("out_dir") or ""))
    if out_dir is None:
        return []
    low_priority = m._read_json(out_dir / "llm-review-low-priority-findings.json")
    findings = low_priority.get("findings")
    if not isinstance(findings, list):
        return []
    out: list[dict[str, str]] = []
    for item in findings:
        if not isinstance(item, dict):
            continue
        severity = str(item.get("severity") or "").strip().upper()
        message = str(item.get("message") or "").strip()
        agent = str(item.get("agent") or "").strip() or "unknown-agent"
        source_path = str(item.get("source_path") or "").strip()
        finding_id = str(item.get("finding_id") or "").strip()
        if severity and message:
            out.append(
                {
                    "finding_id": finding_id,
                    "severity": severity,
                    "message": message,
                    "agent": agent,
                    "source_path": source_path,
                }
            )
    return out


def _derive_change_scope(m, execution_context: dict[str, Any]) -> dict[str, Any]:
    previous_git = execution_context.get("git") if isinstance(execution_context.get("git"), dict) else {}
    current_git = m.current_git_fingerprint()
    if not previous_git:
        return {"changed_paths": list(current_git.get("status_short") or [])}
    return m.classify_change_scope_between_snapshots(previous_git=previous_git, current_git=current_git)


def _classify_repo_noise(m, payload: dict[str, Any]) -> tuple[str, str]:
    inspection = payload.get("inspection") if isinstance(payload.get("inspection"), dict) else {}
    failure = inspection.get("failure") if isinstance(inspection.get("failure"), dict) else {}
    latest_summary_signals = payload.get("latest_summary_signals") if isinstance(payload.get("latest_summary_signals"), dict) else {}
    chapter6_hints = payload.get("chapter6_hints") if isinstance(payload.get("chapter6_hints"), dict) else {}
    recent_failure_summary = payload.get("recent_failure_summary") if isinstance(payload.get("recent_failure_summary"), dict) else {}
    failure_code = str(failure.get("code") or "").strip().lower()
    latest_reason = str(latest_summary_signals.get("reason") or "").strip().lower()
    blocked_by = str(chapter6_hints.get("blocked_by") or "").strip().lower()

    if latest_reason.startswith("rerun_blocked:chapter6_route_repo_noise_stop"):
        return "repo-noise", "prior chapter6-route already classified this run as repo-noise"
    if blocked_by == "recent_failure_summary":
        latest_family = str(recent_failure_summary.get("latest_failure_family") or "").strip()
        recommendation_basis = str(recent_failure_summary.get("recommendation_basis") or "").strip()
        if m._contains_repo_noise_token(latest_family) or m._contains_repo_noise_token(recommendation_basis):
            return "repo-noise", "recent failure family repeats a repo-noise signature"

    message_parts = [
        str(failure_code or ""),
        str(failure.get("message") or ""),
        " ".join(str(item) for item in list(inspection.get("validation_errors") or [])),
        " ".join(str(item) for item in list(inspection.get("missing_artifacts") or [])),
        str(latest_summary_signals.get("reason") or ""),
        str(recent_failure_summary.get("latest_failure_family") or ""),
        str(recent_failure_summary.get("recommendation_basis") or ""),
    ]
    combined = " ".join(part.lower() for part in message_parts if part).strip()
    if m._contains_repo_noise_token(combined):
        return "repo-noise", "high-confidence lock/transport/process contention signal detected"
    return "task-issue", ""


def _residual_reason_from_agent_review(m, agent_review: dict[str, Any], *, fix_through: str) -> tuple[bool, str]:
    findings = agent_review.get("findings")
    if not isinstance(findings, list) or not findings:
        return False, "no_agent_review_findings"
    severities = {
        m.normalize_finding_severity(item.get("severity"))
        for item in findings
        if isinstance(item, dict)
    }
    threshold = str(fix_through or "P1").strip().upper()
    threshold_rank = {"P1": 1, "P2": 2, "P3": 3}.get(threshold, 1)
    if any(
        severity in {"P0", "P1", "P2", "P3", "P4"}
        and int(severity[1]) <= threshold_rank
        for severity in severities
    ):
        return False, "must_fix_severity_finding_present"
    for item in findings:
        if not isinstance(item, dict):
            continue
        category = str(item.get("category") or "").strip().lower()
        owner_step = str(item.get("owner_step") or "").strip().lower()
        message = str(item.get("message") or "").strip().lower()
        if category in m._P1_FLOOR_CATEGORIES or owner_step in m._P1_FLOOR_OWNER_STEPS:
            return False, "p1_floor_finding_present"
        if "artifact_integrity" in message or "planned-only" in message or "acceptance refs" in message:
            return False, "p1_floor_finding_present"
    if any(
        severity in {"P2", "P3", "P4"} and int(severity[1]) > threshold_rank
        for severity in severities
    ):
        return True, "only_deferrable_findings_remain"
    return False, "no_low_priority_findings"


def _summarize_low_priority_findings(m, findings: list[dict[str, str]]) -> str:
    if not findings:
        return "No low priority findings were captured."
    parts: list[str] = []
    for item in findings[:5]:
        severity = str(item.get("severity") or "").strip()
        agent = str(item.get("agent") or "").strip()
        message = str(item.get("message") or "").strip()
        if severity and agent:
            parts.append(f"{severity} [{agent}] {message}")
        elif severity:
            parts.append(f"{severity} {message}")
        else:
            parts.append(message)
    if len(findings) > 5:
        parts.append(f"... and {len(findings) - 5} more")
    return "; ".join(parts)


def _record_residual_docs(m, *, root: Path, payload: dict[str, Any], low_priority_findings: list[dict[str, str]]) -> dict[str, Any]:
    task_id = str(payload.get("task_id") or "").strip()
    run_id = str(payload.get("run_id") or "").strip()
    result = m.update_technical_debt_register(
        doc_path=root / "docs" / "technical-debt.md",
        task_id=task_id,
        run_id=run_id,
        findings=low_priority_findings,
        delivery_profile=str(payload.get("delivery_profile") or "fast-ship"),
    )
    return {
        "eligible": True,
        "reason": "recorded",
        "performed": True,
        "register_path": "docs/technical-debt.md",
        "register_status": str(result.get("status") or ""),
    }
