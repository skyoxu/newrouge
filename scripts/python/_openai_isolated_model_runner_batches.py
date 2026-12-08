"""Batch request preparation, preflight checks, and retry loop for OpenAI runner."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import _b_route_codec
from _planning_skill_common import load_json

_DETERMINISTIC_BUDGET_MARKERS = (
    "capability_batch_analysis_output_budget_exceeded",
    "model_request_budget_exhausted",
    "runner_context_budget_exceeded",
    "runner_input_too_large",
)


def prepare_batched_requests(
    m: Any,
    *,
    workspace: Path,
    base: str,
    batches: list[tuple[str, str]],
    task_chunks: list[dict[str, list[dict[str, Any]]]],
    task_view_rows_by_batch: list[dict[str, list[dict[str, Any]]]],
) -> list[tuple[str, str, dict[str, Any] | None, int, str, dict[str, Any], dict[str, list[dict[str, Any]]]]]:
    request_specs = m._independent_batch_requests(base=m._batch_context(base), batches=batches)
    batch_rows = load_json(m._batch_index_path(workspace), {}).get("batches", [])
    batch_payloads = [
        m.project_source_batch(workspace, load_json(workspace / "analysis-input" / row["path"], {}))
        for row in batch_rows
    ]
    if len(batch_payloads) != len(request_specs):
        raise ValueError("capability_batch_payload_count_mismatch")
    request_texts: list[
        tuple[str, str, dict[str, Any] | None, int, str, dict[str, Any], dict[str, list[dict[str, Any]]]]
    ] = []
    for index, ((label, text), payload) in enumerate(zip(request_specs, batch_payloads, strict=True)):
        batch_views = {} if task_chunks else task_view_rows_by_batch[index]
        batch_schema = m._batch_analysis_schema(payload, batch_views)
        request_texts.append((
            label, text, batch_schema, m._analysis_output_budget(payload, batch_views),
            "newrouge_capability_batch_analysis", payload, batch_views,
        ))
    for index, task_rows in enumerate(task_chunks, 1):
        payload = {"schema_version": "newrouge.capability-model-batch.v1", "batch_index": index, "blocks": [], "requirements": []}
        label = f"task-views-{index:03d}"
        task_schema = m._batch_analysis_schema(payload, task_rows)
        text = m.build_task_request(
            workspace, base=m._batch_context(base), rows=task_rows, label=label,
            measure_text=lambda value, ts=task_schema: m._measured_request_text(value, ts),
        )
        request_texts.append((
            label, text, task_schema, m._analysis_output_budget(payload, task_rows),
            "newrouge_capability_batch_analysis", payload, task_rows,
        ))
    return request_texts


def run_preflight_checks(
    m: Any,
    state: Any,
    persist_state: Any,
    *,
    request_texts: list[tuple[str, str, dict[str, Any] | None, int, str, dict[str, Any], dict[str, list[dict[str, Any]]]]],
    synthesis_text: str,
    schema: dict[str, Any] | None,
    analysis_budgets: list[tuple[str, int]],
    final_output_tokens: int,
) -> None:
    preflight_requests: list[dict[str, Any]] = []
    for label, text, batch_schema, output_tokens, _name, _payload, _task_views in request_texts:
        visible = m._measured_request_text(text, batch_schema)
        try:
            preflight_requests.append({
                "label": label,
                **m.measure_request(
                    visible, max_bytes=state.max_bytes,
                    max_input_tokens=state.max_input_tokens, reserved_tokens=output_tokens,
                ),
            })
        except (ValueError, OSError, RuntimeError, TimeoutError, json.JSONDecodeError) as exc:
            persist_state(m, state, status="blocked", model_invoked=False, error=exc, requests=preflight_requests)
            raise
    try:
        synthesis_plan = m._synthesis_plan(
            m._measured_request_text(synthesis_text, schema, schema_name="newrouge_capability_candidate"),
            analysis_budgets=analysis_budgets, max_bytes=state.max_bytes,
            max_input_tokens=state.max_input_tokens, reserved_tokens=final_output_tokens,
        )
        preflight_requests.append({"label": "synthesis-capacity", **m._plan_capacity_report(synthesis_plan)})
    except (ValueError, OSError, RuntimeError, TimeoutError, json.JSONDecodeError) as exc:
        persist_state(m, state, status="blocked", model_invoked=False, error=exc, requests=preflight_requests)
        raise
    state.request_integrity.extend(preflight_requests)
    persist_state(m, state, status="ready", model_invoked=False)


def _record_terminal_batch_failure(
    m: Any,
    state: Any,
    persist_state: Any,
    *,
    label: str,
    attempt: int,
    exc: BaseException,
    attempt_status: str = "failed",
    persist_status: str = "failed",
    error_type: str | None = None,
) -> None:
    state.batch_attempts.append({
        "label": label, "attempts": attempt, "status": attempt_status,
        "error": str(exc)[:500], "error_type": m._error_type(exc) if error_type is None else error_type,
    })
    persist_state(m, state, status=persist_status, model_invoked=state.request_count > 0, error=exc)


def _handle_batch_value_error(
    m: Any,
    state: Any,
    persist_state: Any,
    *,
    label: str,
    attempt: int,
    batch_retry_limit: int,
    retry_errors: list[dict[str, str]],
    exc: ValueError,
) -> None:
    text = str(exc)
    if isinstance(exc, m.ModelResponseEvidenceError) or "capability_batch_analysis_output_budget_exceeded" in text:
        p_status = "request_budget_exhausted" if "model_request_budget_exhausted" in text else "failed"
        _record_terminal_batch_failure(m, state, persist_state, label=label, attempt=attempt, exc=exc, persist_status=p_status)
        raise exc
    if "model_request_budget_exhausted" in text:
        _record_terminal_batch_failure(
            m, state, persist_state, label=label, attempt=attempt, exc=exc,
            attempt_status="budget_exhausted", persist_status="request_budget_exhausted",
            error_type="request_budget_exhausted",
        )
        raise exc
    retry_errors.append({"error_type": m._error_type(exc), "error": text[:500]})
    deterministic_budget_error = any(kind in text for kind in _DETERMINISTIC_BUDGET_MARKERS)
    if attempt >= batch_retry_limit + 1 or deterministic_budget_error:
        _record_terminal_batch_failure(m, state, persist_state, label=label, attempt=attempt, exc=exc)
        if deterministic_budget_error:
            raise exc
        raise ValueError(
            f"capability_batch_analysis_retry_exhausted:{label}:attempts={attempt}:{type(exc).__name__}:{exc}"
        ) from exc


def run_single_batch_with_retries(
    m: Any,
    state: Any,
    persist_state: Any,
    dispatch_call: Any,
    spec: tuple[str, str, dict[str, Any] | None, int, str, dict[str, Any], dict[str, list[dict[str, Any]]]],
    batch_retry_limit: int,
) -> tuple[str, str, int]:
    label, text, batch_schema, output_tokens, schema_name, payload, task_views = spec
    last_error: Exception | None = None
    retry_errors: list[dict[str, str]] = []
    for attempt in range(1, batch_retry_limit + 2):
        request_text = text if attempt == 1 else (
            text + "\n\nBATCH CORRECTION RETRY:\n"
            "The previous response for this batch failed local validation. "
            "Return the complete batch JSON again, preserving every authoritative row "
            f"and correcting only this deterministic error:\n- {last_error}\n"
        )
        try:
            response = dispatch_call(
                m, state, request_text, output_schema=batch_schema,
                max_output_tokens=output_tokens, output_schema_name=schema_name,
            )
            output = m._extract_response_output_text(response)
            if not output:
                raise RuntimeError(f"empty independent analysis for {label}")
            try:
                parsed = _b_route_codec.strict_json_loads(output)
            except (json.JSONDecodeError, ValueError) as exc:
                raise ValueError(f"capability_batch_analysis_invalid_json:{label}") from exc
            parsed = m._validate_batch_analysis(parsed, payload, task_views)
            reconciliation = m._take_task_view_reconciliation(parsed)
            packed, actual_tokens = m._admit_analysis_for_synthesis(
                parsed, max_bytes=state.max_bytes, max_input_tokens=state.max_input_tokens
            )
            serialized = json.dumps(packed, ensure_ascii=False, separators=(",", ":"))
            attempt_record: dict[str, Any] = {"label": label, "attempts": attempt, "status": "accepted"}
            if retry_errors:
                attempt_record["retry_errors"] = retry_errors
            if any(reconciliation.values()):
                attempt_record["task_view_reconciliation"] = reconciliation
            state.batch_attempts.append(attempt_record)
            persist_state(m, state, status="running", model_invoked=state.request_count > 0)
            return label, serialized, actual_tokens
        except ValueError as exc:
            last_error = exc
            _handle_batch_value_error(
                m, state, persist_state, label=label, attempt=attempt,
                batch_retry_limit=batch_retry_limit, retry_errors=retry_errors, exc=exc,
            )
        except (OSError, RuntimeError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = exc
            retry_errors.append({"error_type": m._error_type(exc), "error": str(exc)[:500]})
            if attempt >= batch_retry_limit + 1:
                _record_terminal_batch_failure(m, state, persist_state, label=label, attempt=attempt, exc=exc)
                raise ValueError(
                    f"capability_batch_analysis_retry_exhausted:{label}:attempts={attempt}:{type(exc).__name__}:{exc}"
                ) from exc
    raise ValueError(f"capability_batch_analysis_retry_exhausted:{label}")
