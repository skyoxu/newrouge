"""Batched session orchestration for the OpenAI isolated model runner."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import _b_route_codec
from _openai_isolated_model_runner_batches import (
    prepare_batched_requests,
    run_preflight_checks,
    run_single_batch_with_retries,
)
from _planning_skill_common import load_json


@dataclass
class _BatchedSessionState:
    workspace: Path
    coverage: dict[str, Any]
    task_view_coverage: dict[str, Any]
    deadline: float
    request_limit: int
    max_bytes: int
    max_input_tokens: int
    request_integrity: list[dict[str, Any]] = field(default_factory=list)
    batch_attempts: list[dict[str, Any]] = field(default_factory=list)
    identity_evidence: list[dict[str, str]] = field(default_factory=list)
    request_count: int = 0
    client: Any = None


def persist_state(
    m: Any,
    state: _BatchedSessionState,
    *,
    status: str,
    model_invoked: bool,
    error: BaseException | None = None,
    requests: list[dict[str, Any]] | None = None,
    batch_attempts: list[dict[str, Any]] | None = None,
) -> None:
    m._persist_batch_integrity(
        state.workspace,
        coverage=state.coverage,
        task_view_coverage=state.task_view_coverage,
        requests=state.request_integrity if requests is None else requests,
        batch_attempts=state.batch_attempts if batch_attempts is None else batch_attempts,
        status=status,
        model_invoked=model_invoked,
        error=error,
        model_request_count=state.request_count,
    )


def dispatch_session_call(
    m: Any,
    state: _BatchedSessionState,
    text: str,
    *,
    output_schema: dict[str, Any] | None,
    max_output_tokens: int,
    output_schema_name: str,
) -> Any:
    m.measure_request(
        m._measured_request_text(text, output_schema, schema_name=output_schema_name),
        max_bytes=state.max_bytes,
        max_input_tokens=state.max_input_tokens,
        reserved_tokens=max_output_tokens,
    )
    if state.request_count >= state.request_limit:
        error = ValueError(f"model_request_budget_exhausted:used={state.request_count};limit={state.request_limit}")
        persist_state(m, state, status="request_budget_exhausted", model_invoked=state.request_count > 0, error=error)
        raise error
    remaining = state.deadline - m.time.monotonic()
    if remaining <= 0:
        raise TimeoutError("isolated model active-time budget exhausted")
    state.request_count += 1
    persist_state(m, state, status="running", model_invoked=True)
    response = m._response(
        client=state.client,
        prompt=text,
        previous_response_id=None,
        timeout_sec=remaining,
        output_schema=output_schema,
        max_output_tokens=max_output_tokens,
        output_schema_name=output_schema_name,
    )
    actual_model, evidence = m.response_identity(response, source=m.MODEL_IDENTITY_SOURCE)
    if state.identity_evidence and state.identity_evidence[0]["model"] != actual_model:
        raise m.ModelResponseEvidenceError("model_identity_changed")
    state.identity_evidence.append(evidence)
    return response


def _make_synthesis_callbacks(
    m: Any, state: _BatchedSessionState, *, schema: dict[str, Any] | None, final_output_tokens: int
) -> tuple[Any, Any]:
    def dispatch_synthesis(text: str, target: Path) -> str:
        final = dispatch_session_call(
            m, state, text, output_schema=schema,
            max_output_tokens=final_output_tokens, output_schema_name="newrouge_capability_candidate",
        )
        raw = m._extract_response_output_text(final)
        if not raw:
            raise RuntimeError("OpenAI batched session returned empty final output")
        target.write_text(raw, encoding="utf-8")
        return raw

    def synthesis_event(label: str, status: str, report: dict[str, Any], error: BaseException | None) -> None:
        if status == "pending":
            state.request_integrity.append({"label": label, **report})
        else:
            state.batch_attempts.append({
                "label": label, "attempts": 1, "status": status,
                **({"error": str(error)[:500], "error_type": m._error_type(error)} if error else {}),
            })
        persist_state(
            m, state, status="failed" if error else "synthesis_pending",
            model_invoked=state.request_count > 0, error=error,
        )

    return dispatch_synthesis, synthesis_event


def _run_session_synthesis(
    m: Any, state: _BatchedSessionState, *, synthesis_text: str, schema: dict[str, Any] | None,
    actual_analysis_budgets: list[tuple[str, int]], batch_outputs: list[tuple[str, str]],
    original_prompt: str, base: str, checklist: str, output_path: Path,
    output_schema_path: Path | None, final_output_tokens: int,
) -> dict[str, Any]:
    dispatch_synthesis, synthesis_event = _make_synthesis_callbacks(
        m, state, schema=schema, final_output_tokens=final_output_tokens
    )
    try:
        synthesis_plan = m._synthesis_plan(
            m._measured_request_text(synthesis_text, schema, schema_name="newrouge_capability_candidate"),
            analysis_budgets=actual_analysis_budgets, max_bytes=state.max_bytes,
            max_input_tokens=state.max_input_tokens, reserved_tokens=final_output_tokens,
            analysis_bytes={label: len(text.encode("utf-8")) for label, text in batch_outputs},
        )
        state.request_integrity.append({"label": "synthesis-actual-capacity", **m._plan_capacity_report(synthesis_plan)})
        m._execute_synthesis_plan(
            plan=synthesis_plan, analyses=batch_outputs, original_prompt=original_prompt,
            base=base, checklist=checklist, workspace=state.workspace, output_path=output_path,
            schema_path=output_schema_path, output_tokens=final_output_tokens,
            measured=lambda text, reserve: m.measure_request(
                m._measured_request_text(text, schema, schema_name="newrouge_capability_candidate"),
                max_bytes=state.max_bytes, max_input_tokens=state.max_input_tokens, reserved_tokens=reserve,
            ),
            dispatch=dispatch_synthesis, event=synthesis_event,
        )
        return synthesis_plan
    except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        failed_attempts = state.batch_attempts + [{
            "label": "synthesis", "attempts": 1, "status": "failed",
            "error": str(exc)[:500], "error_type": m._error_type(exc),
        }]
        persist_state(m, state, status="failed", model_invoked=True, error=exc, batch_attempts=failed_attempts)
        raise


def _build_batched_receipt(
    m: Any, state: _BatchedSessionState, *, batches: list[tuple[str, str]],
    batch_outputs: list[tuple[str, str]], batch_retry_limit: int,
    synthesis_plan: dict[str, Any], output_text: str,
) -> dict[str, Any]:
    return {
        "schema_version": "newrouge.isolated-model-runner-receipt.v1",
        "model": state.identity_evidence[0]["model"],
        "model_identity": state.identity_evidence[0]["model"],
        "model_identity_verified": True,
        "model_identity_source": m.MODEL_IDENTITY_SOURCE,
        "model_identity_evidence": state.identity_evidence,
        "transport": "openai-api-text-only-batched",
        "response_id": state.identity_evidence[-1]["response_id"],
        "output_chars": len(output_text),
        "model_tools": [],
        "model_request_count": state.request_count,
        "synthesis_stage_count": len(synthesis_plan["stages"]),
        "request_count_observable": True,
        "batch_count": len(batches),
        "batch_analysis_sha256": {
            label: "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()
            for label, text in batch_outputs
        },
        "batch_attempts": state.batch_attempts,
        "batch_retry_limit": batch_retry_limit,
        "input_integrity": state.request_integrity,
        "input_coverage": state.coverage,
        "task_view_coverage": state.task_view_coverage,
        "workspace": state.workspace.as_posix(),
    }


def run_batched_session_impl(
    m: Any, *, workspace: Path, prompt_path: Path, output_path: Path, timeout_sec: int,
    max_bytes: int, output_schema_path: Path | None = None,
    max_input_tokens: int | None = None, model_request_budget: int | None = None,
) -> dict[str, Any]:
    token_limit = m.DEFAULT_MAX_INPUT_TOKENS if max_input_tokens is None else max_input_tokens
    original_prompt = prompt_path.read_text(encoding="utf-8").rstrip()
    base, batches = m.batched_workspace_parts(
        workspace, prompt_path=prompt_path, output_path=output_path, max_bytes=max_bytes
    )
    request_limit = model_request_budget if model_request_budget is not None else 2**31 - 1
    if request_limit < 1:
        raise ValueError("model_request_budget_exhausted:limit=0")
    batch_index = load_json(m._batch_index_path(workspace), {})
    coverage = m.validate_batches(workspace, batch_index)
    task_view_rows_by_batch, task_view_coverage = m.task_view_batch_rows(workspace, batch_index)
    task_chunks = m.task_view_payload_chunks(workspace, char_budget=m.TASK_VIEW_CHUNK_CHAR_BUDGET)
    schema = (
        _b_route_codec.strict_json_loads(output_schema_path.read_text(encoding="utf-8"))
        if output_schema_path is not None
        else None
    )
    final_output_tokens = (
        max(4096, min(16384, token_limit // 6)) if task_chunks else max(256, min(32768, token_limit // 3))
    )
    request_texts = prepare_batched_requests(
        m, workspace=workspace, base=base, batches=batches,
        task_chunks=task_chunks, task_view_rows_by_batch=task_view_rows_by_batch,
    )
    checklist = m._coverage_checklist(workspace)
    analysis_budgets = [(label, tokens) for label, _t, _s, tokens, _n, _p, _v in request_texts]
    synthesis_text = m._synthesis_request(
        original_prompt=original_prompt, base=base,
        batch_outputs=[(label, "{}") for label, _tokens in analysis_budgets],
        schema=schema, review=(workspace / "candidates").is_dir(),
    ) + checklist
    state = _BatchedSessionState(
        workspace=workspace, coverage=coverage, task_view_coverage=task_view_coverage,
        deadline=m.time.monotonic() + timeout_sec, request_limit=request_limit,
        max_bytes=max_bytes, max_input_tokens=token_limit,
    )
    run_preflight_checks(
        m, state, persist_state, request_texts=request_texts, synthesis_text=synthesis_text,
        schema=schema, analysis_budgets=analysis_budgets, final_output_tokens=final_output_tokens,
    )
    state.client = m._openai_client(timeout_sec)
    batch_outputs: list[tuple[str, str]] = []
    actual_analysis_budgets: list[tuple[str, int]] = []
    batch_retry_limit = 2
    for spec in request_texts:
        label, serialized, actual_tokens = run_single_batch_with_retries(
            m, state, persist_state, dispatch_session_call, spec, batch_retry_limit
        )
        batch_outputs.append((label, serialized))
        actual_analysis_budgets.append((label, actual_tokens))
    synthesis_plan = _run_session_synthesis(
        m, state, synthesis_text=synthesis_text, schema=schema,
        actual_analysis_budgets=actual_analysis_budgets, batch_outputs=batch_outputs,
        original_prompt=original_prompt, base=base, checklist=checklist, output_path=output_path,
        output_schema_path=output_schema_path, final_output_tokens=final_output_tokens,
    )
    output_text = output_path.read_text(encoding="utf-8")
    persist_state(m, state, status="ready", model_invoked=True)
    return _build_batched_receipt(
        m, state, batches=batches, batch_outputs=batch_outputs,
        batch_retry_limit=batch_retry_limit, synthesis_plan=synthesis_plan, output_text=output_text,
    )
