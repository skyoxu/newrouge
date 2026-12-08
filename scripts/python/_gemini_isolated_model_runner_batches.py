"""Evidence batch execution and resume helpers for Gemini isolated model runner."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

import _b_route_codec as codec

_DETERMINISTIC_BUDGET_ERRORS = (
    "capability_batch_analysis_output_budget_exceeded",
    "runner_context_budget_exceeded",
    "runner_input_too_large",
    "model_request_budget_exhausted",
)


def _validate_and_admit(
    state: Any,
    label: str,
    batch: dict[str, Any],
    parsed: Any,
) -> tuple[str, int, dict[str, Any]]:
    parent = state.parent
    api = parent.api
    if label.startswith("task-views-"):
        task_number = int(label.rsplit("-", 1)[1]) - 1
        validated = api._validate_batch_analysis(parsed, batch, state.task_chunks[task_number])
    else:
        batch_number = int(label.rsplit("-", 1)[1]) - 1
        validated = api._validate_batch_analysis(
            parsed,
            batch,
            {} if state.task_chunks else state.task_view_rows_by_batch[batch_number],
        )
    reconciliation = parent._take_task_view_reconciliation(validated)
    packed, actual_tokens = api._admit_analysis_for_synthesis(
        validated,
        max_bytes=state.max_bytes,
        max_input_tokens=state.max_input_tokens,
    )
    normalized = json.dumps(packed, ensure_ascii=False, separators=(",", ":"))
    return normalized, actual_tokens, reconciliation


def _resume_cached_batch(
    state: Any,
    label: str,
    batch: dict[str, Any],
    target: Path,
    report: dict[str, object],
) -> tuple[str, int]:
    if (
        not target.is_file()
        or label not in state.previous_accepted
        or state.previous_requests.get(label) != report.get("request_sha256")
    ):
        raise ValueError(f"capability_evidence_resume_identity_mismatch:{label}")
    try:
        cached = codec.strict_json_loads(target.read_text(encoding="utf-8"))
        normalized, actual_tokens, _reconciliation = _validate_and_admit(state, label, batch, cached)
        state.batch_attempts.append({"label": label, "attempts": 0, "status": "reused"})
        return normalized, actual_tokens
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError(f"capability_evidence_resume_invalid:{label}:{exc}") from exc


def _handle_batch_attempt_error(
    state: Any,
    *,
    label: str,
    attempt: int,
    batch_retry_limit: int,
    exc: Exception,
    retry_errors: list[dict[str, str]],
) -> None:
    parent = state.parent
    err_type = parent._error_type(exc)
    retry_errors.append({"error_type": err_type, "error": str(exc)[:500]})
    parent._persist_batch_integrity(
        state.workspace,
        coverage=state.coverage,
        task_view_coverage=state.task_view_coverage,
        requests=state.reports,
        batch_attempts=state.batch_attempts
        + [
            {
                "label": label,
                "attempts": attempt,
                "status": "rejected",
                "error": str(exc)[:500],
                "error_type": err_type,
            }
        ],
        status="running",
        model_invoked=True,
        error=exc,
        model_request_count=state.model_request_count,
    )
    deterministic_budget_error = any(kind in str(exc) for kind in _DETERMINISTIC_BUDGET_ERRORS)
    if attempt >= batch_retry_limit + 1 or deterministic_budget_error:
        state.batch_attempts.append(
            {
                "label": label,
                "attempts": attempt,
                "status": "failed",
                "error": str(exc)[:500],
                "error_type": err_type,
            }
        )
        parent._persist_batch_integrity(
            state.workspace,
            coverage=state.coverage,
            task_view_coverage=state.task_view_coverage,
            requests=state.reports,
            batch_attempts=state.batch_attempts,
            status="blocked" if "model_request_budget_exhausted" in str(exc) else "failed",
            model_invoked=True,
            error=exc,
            model_request_count=state.model_request_count,
        )
        if deterministic_budget_error:
            raise exc
        raise ValueError(
            f"capability_batch_analysis_retry_exhausted:{label}:attempts={attempt}:"
            f"{type(exc).__name__}:{exc}"
        ) from exc


def _execute_single_attempt(
    state: Any,
    *,
    executable: str,
    label: str,
    attempt: int,
    request_text: str,
    batch: dict[str, Any],
    schema_path: Path,
    target: Path,
    remaining: int,
    retry_errors: list[dict[str, str]],
    measured_fn: Callable[[Any, str, Path | None], str],
    reserve_fn: Callable[[Any], None],
) -> tuple[str, int]:
    parent = state.parent
    task_rows = (
        state.task_chunks[int(label.rsplit("-", 1)[1]) - 1]
        if label.startswith("task-views-")
        else None
    )
    report = parent.measure_request(
        measured_fn(parent, request_text, schema_path),
        max_bytes=state.max_bytes,
        max_input_tokens=state.max_input_tokens,
        reserved_tokens=parent.api._analysis_output_budget(batch, task_rows),
    )
    state.reports.append({"label": label, "attempt": attempt, **report})
    reserve_fn(state)
    parent._persist_batch_integrity(
        state.workspace,
        coverage=state.coverage,
        task_view_coverage=state.task_view_coverage,
        requests=state.reports,
        batch_attempts=state.batch_attempts,
        status="running",
        model_invoked=True,
        model_request_count=state.model_request_count,
    )
    raw = parent._run_gemini_turn(
        executable,
        state.workspace,
        prompt=request_text,
        output=target,
        schema_path=schema_path,
        timeout_sec=remaining,
        exact_model=state.exact_model,
        system_instruction=state.system_instruction,
        default_reasoning_effort=state.default_reasoning_effort,
    )
    normalized, actual_tokens, reconciliation = _validate_and_admit(
        state,
        label,
        batch,
        codec.strict_json_loads(raw),
    )
    attempt_record: dict[str, object] = {"label": label, "attempts": attempt, "status": "accepted"}
    if retry_errors:
        attempt_record["retry_errors"] = retry_errors
    if any(reconciliation.values()):
        attempt_record["task_view_reconciliation"] = reconciliation
    state.batch_attempts.append(attempt_record)
    parent._persist_batch_integrity(
        state.workspace,
        coverage=state.coverage,
        task_view_coverage=state.task_view_coverage,
        requests=state.reports,
        batch_attempts=state.batch_attempts,
        status="running",
        model_invoked=True,
        model_request_count=state.model_request_count,
    )
    return normalized, actual_tokens


def _run_single_batch_attempts(
    state: Any,
    *,
    executable: str,
    deadline: float,
    label: str,
    text: str,
    batch: dict[str, Any],
    schema_path: Path,
    target: Path,
    batch_retry_limit: int,
    measured_fn: Callable[[Any, str, Path | None], str],
    reserve_fn: Callable[[Any], None],
) -> tuple[str, int]:
    last_error: Exception | None = None
    retry_errors: list[dict[str, str]] = []
    for attempt in range(1, batch_retry_limit + 2):
        remaining = int(deadline - state.parent.time.monotonic())
        if remaining <= 0:
            raise TimeoutError("isolated model active-time budget exhausted")
        request_text = (
            text
            if attempt == 1
            else (
                text
                + "\n\nBATCH CORRECTION RETRY:\n"
                "The previous response for this batch failed local validation. "
                "Return the complete batch JSON again, preserving every authoritative row "
                "and correcting only this deterministic error:\n"
                f"- {last_error}\n"
            )
        )
        try:
            return _execute_single_attempt(
                state,
                executable=executable,
                label=label,
                attempt=attempt,
                request_text=request_text,
                batch=batch,
                schema_path=schema_path,
                target=target,
                remaining=remaining,
                retry_errors=retry_errors,
                measured_fn=measured_fn,
                reserve_fn=reserve_fn,
            )
        except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            last_error = exc
            _handle_batch_attempt_error(
                state,
                label=label,
                attempt=attempt,
                batch_retry_limit=batch_retry_limit,
                exc=exc,
                retry_errors=retry_errors,
            )
    raise ValueError(f"capability_batch_analysis_retry_exhausted:{label}")


def execute_batches(
    state: Any,
    batch_specs: list[tuple[str, str, dict[str, Any], Path, dict[str, object]]],
    *,
    executable: str,
    timeout_sec: int,
    resume_evidence: bool,
    batch_retry_limit: int,
    measured_fn: Callable[[Any, str, Path | None], str],
    reserve_fn: Callable[[Any], None],
) -> tuple[list[tuple[str, str]], list[tuple[str, int]]]:
    deadline = state.parent.time.monotonic() + timeout_sec
    analyses: list[tuple[str, str]] = []
    actual_analysis_budgets: list[tuple[str, int]] = []
    for label, text, batch, schema_path, report in batch_specs:
        if int(deadline - state.parent.time.monotonic()) <= 0:
            raise TimeoutError("isolated model active-time budget exhausted")
        target = state.workspace / "batch-analyses" / f"{label}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        if resume_evidence:
            normalized, actual_tokens = _resume_cached_batch(state, label, batch, target, report)
        else:
            normalized, actual_tokens = _run_single_batch_attempts(
                state,
                executable=executable,
                deadline=deadline,
                label=label,
                text=text,
                batch=batch,
                schema_path=schema_path,
                target=target,
                batch_retry_limit=batch_retry_limit,
                measured_fn=measured_fn,
                reserve_fn=reserve_fn,
            )
        analyses.append((label, normalized))
        actual_analysis_budgets.append((label, actual_tokens))
    return analyses, actual_analysis_budgets
