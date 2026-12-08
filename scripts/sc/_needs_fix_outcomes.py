#!/usr/bin/env python3
"""Step execution, finding signatures, verdicts, and summary reporting for sc-needs-fix-fast."""

from __future__ import annotations

import hashlib
import re
import shutil
from functools import wraps
from pathlib import Path
from typing import Any


def _bind(fn: Any, nf: Any) -> Any:
    @wraps(fn)
    def _wrapped(*args: Any, **kwargs: Any) -> Any:
        return fn(*args, nf=nf, **kwargs)

    return _wrapped


def run_step(
    *,
    name: str,
    cmd: list[str],
    out_dir: Path,
    timeout_sec: int,
    script_start: float,
    budget_min: int,
    nf: Any,
) -> dict[str, Any]:
    remaining_before = nf.remain_sec(script_start, budget_min)
    if remaining_before <= 0:
        return {
            "name": name,
            "status": "timeout",
            "rc": 124,
            "duration_sec": 0,
            "remaining_before_sec": 0,
            "log_file": "",
            "summary_file": "",
            "reported_out_dir": "",
            "error": "time_budget_exhausted_before_step",
        }
    effective_timeout = min(timeout_sec, remaining_before)
    started = nf.time.monotonic()
    rc, stdout = nf.run_cmd(cmd, cwd=nf.repo_root(), timeout_sec=max(1, effective_timeout))
    duration = round(nf.time.monotonic() - started, 3)

    log_file = out_dir / f"{name}.log"
    nf.write_text(log_file, stdout)
    reported_out_dir = nf.parse_out_dir(stdout)
    summary_file = (reported_out_dir / "summary.json") if reported_out_dir else None
    return {
        "name": name,
        "status": "ok" if rc == 0 else "fail",
        "rc": int(rc),
        "duration_sec": duration,
        "remaining_before_sec": int(remaining_before),
        "remaining_after_sec": int(nf.remain_sec(script_start, budget_min)),
        "cmd": cmd,
        "log_file": str(log_file),
        "reported_out_dir": str(reported_out_dir) if reported_out_dir else "",
        "summary_file": str(summary_file) if summary_file and summary_file.exists() else "",
    }


def copy_llm_round_artifacts(source_dir: Path, out_dir: Path, round_no: int) -> None:
    round_dir = out_dir / f"round-{round_no}"
    round_dir.mkdir(parents=True, exist_ok=True)
    artifact_names = [
        "summary.json",
        "review-code-reviewer.md",
        "review-security-auditor.md",
        "review-test-automator.md",
        "review-semantic-equivalence-auditor.md",
    ]
    for name in artifact_names:
        src = source_dir / name
        if src.exists():
            shutil.copy2(src, round_dir / name)


def majority_verdict(votes: list[str]) -> str:
    ok = sum(1 for v in votes if v == "OK")
    nf_count = sum(1 for v in votes if v == "Needs Fix")
    if nf_count > ok:
        return "Needs Fix"
    if ok > nf_count:
        return "OK"
    if nf_count > 0:
        return "Needs Fix"
    return "Unknown"


def _normalize_signature_text(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().split())


def _review_output_finding_signature(output_path: Path) -> list[dict[str, str]]:
    if not output_path.exists():
        return []
    try:
        lines = output_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return []
    findings: list[dict[str, str]] = []
    current_claim = ""
    required_action = ""
    anchor = ""
    for raw in lines:
        line = str(raw or "").strip()
        lower = line.lower()
        if not line:
            continue
        if re.match(r"^(?:[-*]\s*)?p[0-4]\b", line, flags=re.IGNORECASE):
            current_claim = _normalize_signature_text(line)
        elif lower.startswith(("claim:", "- claim:", "message:", "- message:")):
            current_claim = _normalize_signature_text(line.split(":", 1)[1] if ":" in line else line)
        elif lower.startswith(("required action:", "- required action:", "suggested fix:", "- suggested fix:")):
            required_action = _normalize_signature_text(line.split(":", 1)[1] if ":" in line else line)
        if "acc:t" in lower or "requirement" in lower or "adr-" in lower:
            anchor = _normalize_signature_text(line)
        if current_claim and (required_action or anchor):
            raw_id = "\n".join([current_claim, anchor, required_action])
            findings.append({
                "finding_id": "finding-" + hashlib.sha256(raw_id.encode("utf-8")).hexdigest()[:16],
                "claim": current_claim,
                "anchor": anchor,
                "required_action": required_action,
            })
            current_claim, required_action, anchor = "", "", ""
    if current_claim:
        findings.append({
            "finding_id": "finding-" + hashlib.sha256(current_claim.encode("utf-8")).hexdigest()[:16],
            "claim": current_claim,
            "anchor": anchor,
            "required_action": required_action,
        })
    return findings


def _round_needs_fix_signature(round_result: dict[str, Any], *, nf: Any) -> list[dict[str, str]]:
    summary_file = str(round_result.get("summary_file") or "").strip()
    if summary_file:
        summary = nf.read_json(Path(summary_file))
        signature: list[dict[str, str]] = []
        for result in summary.get("results") or []:
            if not isinstance(result, dict):
                continue
            details = result.get("details") if isinstance(result.get("details"), dict) else {}
            if nf.normalize_verdict(str(details.get("verdict") or "")) != "Needs Fix":
                continue
            contract = details.get("review_contract") if isinstance(details.get("review_contract"), dict) else {}
            structured = contract.get("findings") if isinstance(contract.get("findings"), list) else []
            for finding in structured:
                if not isinstance(finding, dict):
                    continue
                refs = finding.get("authority_refs") if isinstance(finding.get("authority_refs"), list) else []
                signature.append({
                    "finding_id": _normalize_signature_text(finding.get("finding_id")),
                    "claim": _normalize_signature_text(finding.get("claim")),
                    "anchor": _normalize_signature_text("|".join(str(item) for item in refs)),
                    "required_action": _normalize_signature_text(finding.get("required_action")),
                })
            if structured:
                continue
            output_path = str(result.get("output_path") or "").strip()
            if output_path:
                path = Path(output_path) if Path(output_path).is_absolute() else (nf.repo_root() / output_path)
                signature.extend(nf._review_output_finding_signature(path))
        if signature:
            return sorted(signature, key=lambda item: (item["finding_id"], item["claim"], item["required_action"]))

    verdicts = round_result.get("verdicts") if isinstance(round_result.get("verdicts"), dict) else {}
    return [
        {"finding_id": f"legacy-{agent}-needs-fix", "claim": agent, "anchor": "", "required_action": "needs-fix"}
        for agent in sorted(verdicts.keys())
        if nf.normalize_verdict(verdicts.get(agent)) == "Needs Fix"
    ]


def _round_verdict(verdicts: dict[str, str], *, rc: int, nf: Any) -> str:
    normalized = {nf.normalize_verdict(str(value or "")) for value in verdicts.values()}
    if "Needs Fix" in normalized:
        return "Needs Fix"
    if rc == 0 and normalized and normalized.issubset({"OK"}):
        return "OK"
    return "Unknown"


def _derive_final_status(*, final_verdicts: dict[str, str], rounds: list[dict[str, Any]]) -> tuple[str, str]:
    final_needs_fix = sorted([agent for agent, verdict in final_verdicts.items() if verdict == "Needs Fix"])
    final_unknown = sorted([agent for agent, verdict in final_verdicts.items() if verdict == "Unknown"])
    if final_needs_fix:
        return "needs-fix", "llm_review_needs_fix_remaining"
    if final_unknown:
        return "indeterminate", "llm_review_verdict_unknown"
    if any(int(round_item.get("rc") or 0) != 0 for round_item in rounds):
        return "indeterminate", "llm_review_round_failed"
    return "ok", "llm_review_clean"


def _normalized_timeline_phase(name: str) -> str:
    step_name = str(name or "").strip()
    return "pipeline-llm-round" if step_name.startswith("pipeline-llm-round-") else step_name


def _build_timeline_bottleneck_summary(*, timeline: list[dict[str, Any]], rounds: list[dict[str, Any]]) -> dict[str, Any]:
    totals: dict[str, float] = {}
    counts: dict[str, int] = {}
    failure_kind_counts: dict[str, int] = {}
    for item in timeline:
        if not isinstance(item, dict):
            continue
        phase = _normalized_timeline_phase(str(item.get("name") or ""))
        duration_raw = item.get("duration_sec")
        if not phase or not isinstance(duration_raw, (int, float)) or isinstance(duration_raw, bool):
            continue
        duration = round(max(0.0, float(duration_raw)), 3)
        totals[phase] = round(totals.get(phase, 0.0) + duration, 3)
        counts[phase] = counts.get(phase, 0) + 1
    for item in rounds:
        if isinstance(item, dict) and str(item.get("failure_kind") or "").strip():
            kind = str(item.get("failure_kind")).strip()
            failure_kind_counts[kind] = failure_kind_counts.get(kind, 0) + 1
    if not totals and not failure_kind_counts:
        return {}
    payload: dict[str, Any] = {
        "round_failure_kind_counts": {k: failure_kind_counts[k] for k in sorted(failure_kind_counts)},
    }
    if totals:
        payload["step_duration_totals"] = {k: totals[k] for k in sorted(totals)}
        payload["step_duration_counts"] = {k: counts[k] for k in sorted(counts)}
        payload["step_duration_avg"] = {k: round(totals[k] / max(1, counts.get(k, 1)), 3) for k in sorted(totals)}
        payload["dominant_cost_phase"] = max(sorted(totals.items()), key=lambda item: (item[1], item[0]))[0]
    return payload


def _derive_summary_recommendation(summary: dict[str, Any]) -> tuple[str, str]:
    status = str(summary.get("status") or "").strip().lower()
    reason = str(summary.get("reason") or "").strip().lower()
    route_preflight = summary.get("route_preflight") if isinstance(summary.get("route_preflight"), dict) else {}
    preferred_lane = str(route_preflight.get("preferred_lane") or "").strip().lower()
    args_payload = summary.get("args") if isinstance(summary.get("args"), dict) else {}
    final_unknown = [str(item).strip() for item in list(summary.get("final_unknown_agents") or []) if str(item).strip()]
    final_needs_fix = [str(item).strip() for item in list(summary.get("final_needs_fix_agents") or []) if str(item).strip()]
    stop_loss = summary.get("stop_loss") if isinstance(summary.get("stop_loss"), dict) else {}

    if reason == "latest_pipeline_already_clean" or status == "ok":
        return "continue", "The latest full pipeline is already clean for the current change scope; no extra 6.8 rerun is needed."
    if reason == "no_anchor_fix_for_previous_llm_unknown":
        return "inspect", "The previous reviewer result was Unknown and this change did not hit the reviewer anchors; inspect the current sidecars before spending more budget."
    if preferred_lane == "inspect-first" or reason == "chapter6_route_inspect_first":
        return "inspect", "Chapter 6 route says inspect first; do not pay for a new 6.8 run until the current evidence is reviewed."
    if preferred_lane == "fix-deterministic" or reason == "chapter6_route_fix_deterministic":
        return "fix-and-resume", "Chapter 6 route says a deterministic issue still blocks progress; fix that root cause before continuing 6.8."
    if preferred_lane == "record-residual" or reason == "chapter6_route_record_residual":
        return "record-residual", "Chapter 6 route says the remaining findings should be recorded as residual debt instead of paying for another 6.8 run."
    if reason == "repeated_needs_fix_no_progress" or bool(stop_loss.get("triggered")):
        return "record-residual", "Repeated Needs Fix rounds made no progress; record the remaining findings instead of looping another 6.8 run."
    if final_unknown:
        if bool(args_payload.get("final_pass")):
            return "inspect", "The final pass still ended with Unknown reviewers; inspect the latest reviewer artifacts before deciding on any further rerun."
        return "final-pass", "Reviewer closure still has Unknown agents; if this is the last task-level cleanup, run one strict final pass next."
    if final_needs_fix:
        return "record-residual", "Concrete Needs Fix findings remain after the narrow closure run; fix them directly or record them as residual debt."
    if status == "indeterminate":
        return "inspect", "The narrow closure run ended indeterminate; inspect route, reviewer, and timeout evidence before rerunning."
    return "inspect", "Inspect the latest narrow closure artifacts before deciding whether to rerun or close the task."


def _write_summary(out_dir: Path, summary: dict[str, Any], *, b_route_active: bool = False, nf: Any) -> None:
    recommended_action, recommended_action_why = nf._derive_summary_recommendation(summary)
    summary["recommended_action"] = recommended_action
    summary["recommended_action_why"] = recommended_action_why
    if b_route_active:
        summary["runtime_verified"] = False
        summary["default_b_enabled"] = False
    nf.write_json(out_dir / "summary.json", summary)


def _finalize_closure_summary(
    *,
    args: Any,
    agents: list[str],
    run_agents: list[str],
    initial_agent_source: str,
    participating_agents: set[str],
    profile_floor_decision: dict[str, Any],
    deterministic_plan: dict[str, Any],
    route_payload: dict[str, Any],
    override_history: list[dict[str, Any]],
    prediction_history: list[dict[str, Any]],
    timeline: list[dict[str, Any]],
    rounds: list[dict[str, Any]],
    stop_loss: dict[str, Any],
    votes: dict[str, list[str]],
    script_start: float,
    out_dir: Path,
    b_route_active: bool,
    nf: Any,
) -> int:
    final_verdicts = {
        agent: (nf.majority_verdict(votes.get(agent, [])) if votes.get(agent) else ("OK" if agent not in participating_agents else "Unknown"))
        for agent in agents
    }
    final_needs_fix = sorted([a for a, v in final_verdicts.items() if v == "Needs Fix"])
    final_unknown = sorted([a for a, v in final_verdicts.items() if v == "Unknown"])
    status, reason = nf._derive_final_status(final_verdicts=final_verdicts, rounds=rounds)
    if bool(stop_loss.get("triggered")) and status == "needs-fix":
        reason = "repeated_needs_fix_no_progress"
    summary: dict[str, Any] = {
        "cmd": "sc-needs-fix-fast",
        "task_id": str(args.task_id),
        "status": status,
        "reason": reason,
        "out_dir": str(out_dir),
        "elapsed_sec": nf.elapsed_sec(script_start),
        "time_budget_min": int(args.time_budget_min),
        "args": {
            "delivery_profile": str(args.delivery_profile),
            "agents": agents,
            "initial_run_agents": list(run_agents if not rounds else rounds[0].get("agents") or []),
            "initial_run_agents_source": initial_agent_source,
            "participating_agents": sorted(participating_agents),
            "max_rounds": int(args.max_rounds),
            "rerun_failing_only": bool(args.rerun_failing_only),
            "security_profile": str(args.security_profile),
            "review_template": str(args.review_template),
            "base": str(args.base),
            "diff_mode": str(args.diff_mode),
            "final_pass": bool(args.final_pass),
            "skip_sc_test": bool(args.skip_sc_test),
            "min_llm_budget_min": int(args.min_llm_budget_min),
        },
        "profile_floor": profile_floor_decision,
        "deterministic_plan": deterministic_plan,
        "route_preflight": route_payload if not bool(args.final_pass) else {},
        "agent_timeout_override_history": override_history,
        "llm_budget_prediction_history": prediction_history,
        "timeline": timeline,
        "rounds": rounds,
        "stop_loss": stop_loss,
        "votes": votes,
        "final_verdicts": final_verdicts,
        "final_needs_fix_agents": final_needs_fix,
        "final_unknown_agents": final_unknown,
    }
    summary.update(nf._build_timeline_bottleneck_summary(timeline=timeline, rounds=rounds))
    nf._write_summary(out_dir, summary, b_route_active=b_route_active)
    print(f"SC_NEEDS_FIX_FAST status={status} out={out_dir}")
    return 0 if status == "ok" else 1


def bind_outcome_helpers(nf: Any) -> dict[str, Any]:
    return {
        "run_step": _bind(run_step, nf),
        "copy_llm_round_artifacts": copy_llm_round_artifacts,
        "majority_verdict": majority_verdict,
        "_normalize_signature_text": _normalize_signature_text,
        "_review_output_finding_signature": _review_output_finding_signature,
        "_round_needs_fix_signature": _bind(_round_needs_fix_signature, nf),
        "_round_verdict": _bind(_round_verdict, nf),
        "_derive_final_status": _derive_final_status,
        "_normalized_timeline_phase": _normalized_timeline_phase,
        "_build_timeline_bottleneck_summary": _build_timeline_bottleneck_summary,
        "_derive_summary_recommendation": _derive_summary_recommendation,
        "_write_summary": _bind(_write_summary, nf),
        "_finalize_closure_summary": _bind(_finalize_closure_summary, nf),
    }
