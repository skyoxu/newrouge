"""Synthesis preflight and execution helpers for Gemini isolated model runner."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any, Callable


def prepare_synthesis_preflight(
    state: Any,
    batch_specs: list[tuple[str, str, dict[str, Any], Path, dict[str, object]]],
    measured_fn: Callable[[Any, str, Path | None], str],
) -> tuple[str, str]:
    parent = state.parent
    api = parent.api
    coverage_text = api._coverage_checklist(state.workspace)
    analysis_budgets = [
        (
            label,
            api._analysis_output_budget(
                batch,
                state.task_chunks[int(label.rsplit("-", 1)[1]) - 1]
                if label.startswith("task-views-")
                else None,
            ),
        )
        for label, _text, batch, _schema_path, _report in batch_specs
    ]
    synth_input = (
        api._synthesis_request(
            original_prompt=state.prompt,
            base=state.base,
            batch_outputs=[(label, "{}") for label, _tokens in analysis_budgets],
            review=(state.workspace / "candidates").is_dir(),
        )
        + coverage_text
    )
    state.reports = [
        {"label": label, **report}
        for label, _text, _batch, _schema_path, report in batch_specs
    ]
    try:
        synthesis_plan = api._synthesis_plan(
            measured_fn(parent, synth_input, state.output_schema_path),
            analysis_budgets=analysis_budgets,
            max_bytes=state.max_bytes,
            max_input_tokens=state.max_input_tokens,
            reserved_tokens=state.final_tokens,
        )
        state.reports.append(
            {"label": "synthesis-capacity", **api._plan_capacity_report(synthesis_plan)}
        )
    except ValueError as exc:
        parent._persist_batch_integrity(
            state.workspace,
            coverage=state.coverage,
            task_view_coverage=state.task_view_coverage,
            requests=state.reports,
            batch_attempts=[],
            status="blocked",
            model_invoked=False,
            error=exc,
            model_request_count=0,
        )
        raise
    parent._persist_batch_integrity(
        state.workspace,
        coverage=state.coverage,
        task_view_coverage=state.task_view_coverage,
        requests=state.reports,
        batch_attempts=state.batch_attempts,
        status="ready",
        model_invoked=False,
        model_request_count=state.model_request_count,
    )
    return coverage_text, synth_input


def preflight_result(state: Any) -> dict[str, object]:
    return {
        "complete": True,
        "source_block_ids": state.coverage["source_block_ids"],
        "model_source_block_ids": state.coverage["model_source_block_ids"],
        "excluded_source_blocks": state.coverage["excluded_source_blocks"],
        "requirement_ids": state.coverage["requirement_ids"],
        "batch_count": len(state.batches) + len(state.task_chunks),
        "requests": state.reports,
        "model_invoked": False,
        "runner_invocations": 0,
        "execution_mode": "independent-evidence-batches-plus-bounded-synthesis",
    }


def _make_synthesis_dispatch(
    state: Any,
    executable: str,
    synthesis_deadline: float,
    reserve_fn: Callable[[Any], None],
) -> Callable[[str, Path], str]:
    parent = state.parent

    def dispatch_synthesis(text: str, target: Path) -> str:
        remaining = int(synthesis_deadline - parent.time.monotonic())
        if remaining <= 0:
            raise TimeoutError("isolated model synthesis-time budget exhausted")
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
        try:
            return parent._run_gemini_turn(
                executable,
                state.workspace,
                prompt=text,
                output=target,
                schema_path=state.output_schema_path,
                timeout_sec=remaining,
                exact_model=state.exact_model,
                system_instruction=state.system_instruction,
                default_reasoning_effort=state.default_reasoning_effort,
            )
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError("isolated model synthesis-time budget exhausted") from exc

    return dispatch_synthesis


def _make_synthesis_event(state: Any) -> Callable[[str, str, dict[str, object], Exception | None], None]:
    parent = state.parent

    def synthesis_event(
        label: str,
        status: str,
        report: dict[str, object],
        error: Exception | None,
    ) -> None:
        if status == "pending":
            state.reports.append({"label": label, **report})
        else:
            state.batch_attempts.append(
                {
                    "label": label,
                    "attempts": 1,
                    "status": status,
                    **(
                        {"error": str(error)[:500], "error_type": parent._error_type(error)}
                        if error
                        else {}
                    ),
                }
            )
        parent._persist_batch_integrity(
            state.workspace,
            coverage=state.coverage,
            task_view_coverage=state.task_view_coverage,
            requests=state.reports,
            batch_attempts=state.batch_attempts,
            status="failed" if error else "synthesis_pending",
            model_invoked=state.model_request_count > 0,
            error=error,
            model_request_count=state.model_request_count,
        )

    return synthesis_event


def _persist_synthesis_failure(state: Any, exc: Exception) -> None:
    parent = state.parent
    parent._persist_batch_integrity(
        state.workspace,
        coverage=state.coverage,
        task_view_coverage=state.task_view_coverage,
        requests=state.reports,
        batch_attempts=state.batch_attempts
        + [
            {
                "label": "synthesis",
                "attempts": 1,
                "status": "failed",
                "error": str(exc)[:500],
                "error_type": parent._error_type(exc),
            }
        ],
        status="failed",
        model_invoked=True,
        error=exc,
        model_request_count=state.model_request_count,
    )


def _synthesis_result(
    state: Any,
    *,
    analyses: list[tuple[str, str]],
    batch_retry_limit: int,
    synthesis_plan: dict[str, Any],
) -> dict[str, object]:
    return {
        "complete": True,
        "model_request_count": state.model_request_count,
        "source_block_ids": state.coverage["source_block_ids"],
        "model_source_block_ids": state.coverage["model_source_block_ids"],
        "excluded_source_blocks": state.coverage["excluded_source_blocks"],
        "requirement_ids": state.coverage["requirement_ids"],
        "batch_count": len(state.batches) + len(state.task_chunks),
        "task_view_coverage": state.task_view_coverage,
        "batch_analysis_sha256": {
            label: "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()
            for label, text in analyses
        },
        "batch_attempts": state.batch_attempts,
        "batch_retry_limit": batch_retry_limit,
        "requests": state.reports,
        "runner_invocations": state.model_request_count,
        "synthesis_stage_count": len(synthesis_plan["stages"]),
        "execution_mode": "independent-evidence-batches-plus-bounded-synthesis",
    }


def run_synthesis_phase(
    state: Any,
    *,
    executable: str,
    synthesis_timeout_sec: int,
    synth_input: str,
    coverage_text: str,
    analyses: list[tuple[str, str]],
    actual_analysis_budgets: list[tuple[str, int]],
    batch_retry_limit: int,
    measured_fn: Callable[[Any, str, Path | None], str],
    reserve_fn: Callable[[Any], None],
) -> dict[str, object]:
    parent = state.parent
    api = parent.api
    synthesis_deadline = parent.time.monotonic() + max(1, int(synthesis_timeout_sec))
    dispatch_synthesis = _make_synthesis_dispatch(state, executable, synthesis_deadline, reserve_fn)
    synthesis_event = _make_synthesis_event(state)
    try:
        synthesis_plan = api._synthesis_plan(
            measured_fn(parent, synth_input, state.output_schema_path),
            analysis_budgets=actual_analysis_budgets,
            max_bytes=state.max_bytes,
            max_input_tokens=state.max_input_tokens,
            reserved_tokens=state.final_tokens,
            analysis_bytes={label: len(text.encode("utf-8")) for label, text in analyses},
        )
        state.reports.append(
            {
                "label": "synthesis-actual-capacity",
                **api._plan_capacity_report(synthesis_plan),
            }
        )
        api._execute_synthesis_plan(
            plan=synthesis_plan,
            analyses=analyses,
            original_prompt=state.prompt,
            base=state.base,
            checklist=coverage_text,
            workspace=state.workspace,
            output_path=state.output_path,
            schema_path=state.output_schema_path,
            output_tokens=state.final_tokens,
            measured=lambda text, reserve: parent.measure_request(
                measured_fn(parent, text, state.output_schema_path),
                max_bytes=state.max_bytes,
                max_input_tokens=state.max_input_tokens,
                reserved_tokens=reserve,
            ),
            dispatch=dispatch_synthesis,
            event=synthesis_event,
        )
    except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        _persist_synthesis_failure(state, exc)
        raise
    parent._persist_batch_integrity(
        state.workspace,
        coverage=state.coverage,
        task_view_coverage=state.task_view_coverage,
        requests=state.reports,
        batch_attempts=state.batch_attempts,
        status="ready",
        model_invoked=True,
        model_request_count=state.model_request_count,
    )
    return _synthesis_result(
        state,
        analyses=analyses,
        batch_retry_limit=batch_retry_limit,
        synthesis_plan=synthesis_plan,
    )
