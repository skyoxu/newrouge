#!/usr/bin/env python3
"""Attempt reservation, active-time/request budget, and interruption recovery helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _estimated_requests(
    state: dict[str, Any], runner_info: dict[str, Any], *, label: str | None = None,
) -> int | None:
    if runner_info.get("request_accounting") != "exact_per_runner_invocation":
        return None
    # One invocation-level reservation. Batched runners receive the remaining
    # allowance and enforce it immediately before every transport dispatch.
    return 1


def _attempt_request_allowance(
    cap: Any,
    state: dict[str, Any],
    runner_info: dict[str, Any],
    *,
    max_requests: int | None = None,
) -> int | None:
    if runner_info.get("request_accounting") != "exact_per_runner_invocation":
        return None
    budget = cap._budget(state)
    remaining = (
        int(budget["request_limit"])
        - int(budget.get("model_requests_observed") or 0)
        - int(budget.get("model_requests_reserved") or 0)
    )
    if remaining < 1:
        raise ValueError(
            f"Capability planning model request budget exhausted: "
            f"{budget.get('model_requests_observed', 0)}+{budget.get('model_requests_reserved', 0)}"
            f">={budget['request_limit']}"
        )
    # A runner without the per-dispatch budget contract cannot safely spend
    # the whole remaining allowance. Reserve one invocation conservatively;
    # an unknown outcome remains reserved after interruption.
    if runner_info.get("supports_request_budget") is not True:
        return 1
    return min(remaining, max_requests) if max_requests is not None else remaining


def _remaining_attempt_budget(
    cap: Any,
    state: dict[str, Any],
    *,
    label: str | None,
    timeout_sec: int,
    runner_info: dict[str, Any],
    synthesis_timeout_sec: int = 0,
) -> int:
    budget = cap._budget(state)
    total_remaining = (
        float(budget["total_budget_sec"])
        - float(budget.get("activity_sec") or 0.0)
        - float(budget.get("activity_reserved_sec") or 0.0)
    )
    if total_remaining <= 0:
        raise ValueError("Capability planning total active-time budget exhausted")
    remaining = total_remaining
    if label is not None:
        by_candidate = budget.setdefault("candidate_activity_sec", {})
        candidate_remaining = (
            float(budget["candidate_budget_sec"])
            + float(synthesis_timeout_sec)
            - float(by_candidate.get(label) or 0.0)
            - float((budget.get("candidate_reserved_sec") or {}).get(label) or 0.0)
        )
        if candidate_remaining <= 0:
            raise ValueError(f"{label} active-time budget exhausted")
        remaining = min(remaining, candidate_remaining)
    cap._attempt_request_allowance(state, runner_info)
    if int(remaining) < 1 or int(timeout_sec) < 1:
        raise ValueError("Capability planning active-time budget cannot fund another invocation")
    return min(int(timeout_sec) + int(synthesis_timeout_sec), int(remaining))


def _record_runner_activity(
    cap: Any,
    state: dict[str, Any],
    *,
    label: str | None,
    elapsed_sec: float,
    receipt: dict[str, Any] | None,
    activity_key: str | None = None,
    request_count: int | None = None,
) -> None:
    budget = cap._budget(state)
    budget["activity_sec"] = float(budget.get("activity_sec") or 0.0) + float(elapsed_sec)
    if label is not None:
        by_candidate = budget.setdefault("candidate_activity_sec", {})
        by_candidate[label] = float(by_candidate.get(label) or 0.0) + float(elapsed_sec)
    else:
        key = f"{activity_key or 'review'}_activity_sec"
        budget[key] = float(budget.get(key) or 0.0) + float(elapsed_sec)
    if request_count is not None:
        budget["model_requests_observed"] = (
            int(budget.get("model_requests_observed") or 0) + max(0, request_count)
        )
    elif isinstance(receipt, dict) and receipt.get("request_count_observable") is True:
        budget["model_requests_observed"] = (
            int(budget.get("model_requests_observed") or 0)
            + int(receipt.get("model_request_count") or 0)
        )
    else:
        budget["request_count_complete"] = False


def _begin_attempt(
    cap: Any,
    run_path: Path,
    state: dict[str, Any],
    attempts: list[dict[str, Any]],
    *,
    label: str | None,
    timeout_sec: int,
    runner_info: dict[str, Any],
    metadata: dict[str, Any] | None = None,
    activity_key: str | None = None,
    request_reservation: int | None = None,
) -> dict[str, Any]:
    """Reserve before starting: process loss cannot erase an invocation or its cap."""
    reserved = float(timeout_sec)
    requests = (
        request_reservation
        if request_reservation is not None
        else cap._estimated_requests(state, runner_info, label=label)
    )
    row = {
        "attempt": len(attempts) + 1,
        "status": "running",
        "started_at_utc": cap.now(),
        "reserved_active_sec": reserved,
        "reserved_requests": requests,
        "candidate": label,
        "runner_contract_model": runner_info.get("model"),
    }
    if activity_key:
        row["activity_key"] = activity_key
    row.update(metadata or {})
    attempts.append(row)
    budget = cap._budget(state)
    budget["activity_reserved_sec"] = float(budget.get("activity_reserved_sec") or 0.0) + reserved
    if label is not None:
        by_candidate = budget.setdefault("candidate_reserved_sec", {})
        by_candidate[label] = float(by_candidate.get(label) or 0.0) + reserved
    budget["model_requests_reserved"] = int(budget.get("model_requests_reserved") or 0) + int(requests or 0)
    budget["runner_invocations"] = int(budget.get("runner_invocations") or 0) + 1
    cap.atomic_json(run_path, state)
    return row


def _finish_attempt(
    cap: Any,
    state: dict[str, Any],
    row: dict[str, Any],
    *,
    elapsed_sec: float,
    receipt: dict[str, Any] | None,
    request_count: int | None = None,
) -> None:
    budget = cap._budget(state)
    reserved = float(row["reserved_active_sec"])
    budget["activity_reserved_sec"] = max(0.0, float(budget.get("activity_reserved_sec") or 0.0) - reserved)
    label = row.get("candidate")
    if label is not None:
        by_candidate = budget.setdefault("candidate_reserved_sec", {})
        by_candidate[label] = max(0.0, float(by_candidate.get(label) or 0.0) - reserved)
    if request_count is not None or (isinstance(receipt, dict) and receipt.get("request_count_observable") is True):
        budget["model_requests_reserved"] = max(
            0, int(budget.get("model_requests_reserved") or 0) - int(row.get("reserved_requests") or 0)
        )
    else:
        # No receipt means the child may have dispatched one or more requests.
        # Keep the reservation outstanding: it is the conservative cap for an
        # unobservable dispatch, not an observed request count.
        budget["request_count_complete"] = False
    # A killed/hung child can outlive the runner timeout while process-tree
    # cleanup completes. Never charge wall-clock cleanup time against the
    # persisted active-time budget; the reservation is the authoritative cap.
    accounted = min(max(0.0, float(elapsed_sec)), reserved)
    cap._record_runner_activity(
        state, label=label, elapsed_sec=accounted, receipt=receipt,
        activity_key=row.get("activity_key"), request_count=request_count,
    )
    row.update(finished_at_utc=cap.now(), elapsed_active_sec=accounted, reservation_settled=True)


def _runner_request_count(
    cap: Any,
    workspace: Path,
    receipt: dict[str, Any] | None,
    runner_info: dict[str, Any],
    request_budget: int | None = None,
) -> int | None:
    if runner_info.get("supports_request_budget") is True:
        report = cap.load_json(workspace / cap.REPORT_NAME, None)
        if (
            isinstance(report, dict)
            and report.get("request_count_complete") is True
            and isinstance(report.get("model_request_count"), int)
        ):
            count = int(report["model_request_count"])
            if count >= 0 and (request_budget is None or count <= request_budget):
                return count
    if isinstance(receipt, dict) and receipt.get("request_count_observable") is True:
        return max(0, int(receipt.get("model_request_count") or 0))
    return None


def _recover_interrupted_attempts(cap: Any, run_path: Path, state: dict[str, Any]) -> None:
    attempts = list(state.get("review_attempts") or [])
    attempts.extend(a for r in (state.get("candidate_attempts") or {}).values() for a in r.get("attempts", []))
    attempts.extend(state.get("alignment_attempts") or [])
    changed = False
    for row in attempts:
        if row.get("status") != "running":
            continue
        runner = state.get("runner") if isinstance(state.get("runner"), dict) else {}
        workspace = row.get("request_budget_report_workspace")
        if runner.get("supports_request_budget") is True and workspace:
            report = cap.load_json(Path(workspace) / "runner-input-integrity.json", None)
            if isinstance(report, dict) and report.get("request_count_complete") is True:
                count = int(report.get("model_request_count") or 0)
                reserved = int(row.get("reserved_requests") or 0)
                if 0 <= count <= reserved:
                    budget = cap._budget(state)
                    budget["model_requests_reserved"] = max(
                        0, int(budget.get("model_requests_reserved") or 0) - reserved
                    )
                    budget["model_requests_observed"] = int(
                        budget.get("model_requests_observed") or 0
                    ) + count
                    row["settled_request_count"] = count
                    row["request_count_recovered_from_runner_report"] = True
                else:
                    cap._budget(state)["request_count_complete"] = False
            else:
                cap._budget(state)["request_count_complete"] = False
        else:
            cap._budget(state)["request_count_complete"] = False
        row.update(
            status="interrupted",
            error="process_lost_before_settlement",
            reservation_note="Unknown active time remains reserved; it is not observed cost or paused wall time.",
        )
        changed = True
    if changed:
        cap.atomic_json(run_path, state)
