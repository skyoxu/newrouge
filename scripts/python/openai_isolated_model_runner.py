#!/usr/bin/env python3
"""Text-only OpenAI API runner that exposes only one prepared workspace to the model."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SC_DIR = REPO_ROOT / "scripts" / "sc"
if str(SC_DIR) not in sys.path:
    sys.path.insert(0, str(SC_DIR))

from _llm_backend import (  # noqa: E402
    _extract_response_output_text,
    inspect_llm_backend,
)
from _planning_skill_common import atomic_json, load_json, validate_output_schema  # noqa: E402
from _model_response_identity import ModelResponseEvidenceError, response_identity  # noqa: E402
from _capability_task_evidence import AUDIT_DIR, CATALOG, build_task_request  # noqa: E402
from _capability_input_integrity import (  # noqa: E402
    DEFAULT_MAX_INPUT_TOKENS,
    REPORT_NAME,
    TASK_VIEW_CHUNK_CHAR_BUDGET,
    check_workspace_request,
    compact_file_section,
    configured_input_limit,
    measure_request,
    project_source_batch,
    retired_source_blocks,
    schema_max_json_chars,
    task_related_evidence_section,
    task_view_batch_rows,
    task_view_batch_sections,
    task_view_payload_chunks,
    validate_batches,
)
from _openai_isolated_model_runner_analysis import (  # noqa: E402
    admit_analysis_for_synthesis_impl,
    analysis_output_budget_impl,
    batch_analysis_schema_impl,
    bounded_analysis_output_impl,
    coverage_checklist_impl,
    error_type_impl,
    measured_request_text_impl,
    pack_analysis_tables_impl,
    persist_batch_integrity_impl,
    quote_matches_source_impl,
    take_task_view_reconciliation_impl,
    task_view_refs_impl,
    validate_batch_analysis_impl,
)
from _openai_isolated_model_runner_exec import main_impl, run_impl  # noqa: E402
from _openai_isolated_model_runner_session import run_batched_session_impl  # noqa: E402
from _openai_isolated_model_runner_synthesis import (  # noqa: E402
    execute_synthesis_plan_impl,
    plan_capacity_report_impl,
    staged_synthesis_request_impl,
    synthesis_base_impl,
    synthesis_capacity_report_impl,
    synthesis_plan_impl,
    synthesis_request_impl,
    validate_synthesis_draft_impl,
)
from _openai_isolated_model_runner_workspace import (  # noqa: E402
    batch_context_impl,
    batched_workspace_parts_impl,
    file_section_impl,
    independent_batch_requests_impl,
    openai_client_impl,
    response_impl,
    safe_files_impl,
    workspace_payload_impl,
)

SCHEMA = "newrouge.isolated-model-runner.v1"
MODEL_IDENTITY_SOURCE = "openai-responses-api"
DEFAULT_MAX_BYTES = 8 * 1024 * 1024


class _LiveModuleProxy:
    def __init__(self, namespace: dict[str, Any]) -> None:
        object.__setattr__(self, "_ns", namespace)

    def __getattr__(self, name: str) -> Any:
        return self._ns[name]

    def __setattr__(self, name: str, value: Any) -> None:
        self._ns[name] = value


_PROXY = _LiveModuleProxy(globals())


def model_name() -> str:
    return str(os.environ.get("SC_OPENAI_MODEL") or os.environ.get("OPENAI_MODEL") or "auto").strip() or "auto"


def description() -> dict[str, object]:
    return {
        "schema_version": SCHEMA,
        "filesystem_scope": "workspace_only",
        "fresh_session_per_invocation": True,
        "can_read_outside_workspace": False,
        "model": model_name(),
        "model_identity_required": True,
        "model_identity_source": MODEL_IDENTITY_SOURCE,
        "transport": "openai-api-text-only",
        "model_tools": [],
        "request_accounting": "exact_per_runner_invocation",
        "supports_batched_session": True,
        "supports_request_budget": True,
    }


def _safe_files(workspace: Path, excluded: set[Path]) -> list[Path]:
    return safe_files_impl(workspace, excluded)


def _file_section(root: Path, path: Path) -> str:
    return file_section_impl(root, path)


def workspace_payload(
    workspace: Path, *, prompt_path: Path, output_path: Path, max_bytes: int = DEFAULT_MAX_BYTES
) -> str:
    return workspace_payload_impl(_PROXY, workspace, prompt_path=prompt_path, output_path=output_path, max_bytes=max_bytes)


def _batch_index_path(workspace: Path) -> Path:
    return workspace / "analysis-input" / "model-batches" / "batch-index.json"


def _is_batch_payload(path: Path, workspace: Path) -> bool:
    rel = path.resolve().relative_to(workspace.resolve()).as_posix()
    return rel.startswith("analysis-input/model-batches/batch-") and rel.endswith(".json")


def batched_workspace_parts(
    workspace: Path, *, prompt_path: Path, output_path: Path, max_bytes: int = DEFAULT_MAX_BYTES
) -> tuple[str, list[tuple[str, str]]]:
    return batched_workspace_parts_impl(
        _PROXY, workspace, prompt_path=prompt_path, output_path=output_path, max_bytes=max_bytes
    )


def _openai_client(timeout_sec: float) -> Any:
    return openai_client_impl(timeout_sec)


def _response(*, client: Any, prompt: str, previous_response_id: str | None, timeout_sec: float,
              output_schema: dict[str, Any] | None = None, max_output_tokens: int | None = 4096,
              output_schema_name: str = "newrouge_mvg_review") -> Any:
    return response_impl(
        _PROXY, client=client, prompt=prompt, previous_response_id=previous_response_id,
        timeout_sec=timeout_sec, output_schema=output_schema,
        max_output_tokens=max_output_tokens, output_schema_name=output_schema_name,
    )


def _batch_context(base: str) -> str:
    return batch_context_impl(base)


def _independent_batch_requests(*, base: str, batches: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return independent_batch_requests_impl(base=base, batches=batches)


def _batch_analysis_schema(
    batch: dict[str, Any], task_views: dict[str, list[dict[str, Any]]] | None = None
) -> dict[str, Any]:
    return batch_analysis_schema_impl(_PROXY, batch, task_views)


def _validate_batch_analysis(
    value: dict[str, Any], batch: dict[str, Any], task_views: dict[str, list[dict[str, Any]]] | None = None
) -> dict[str, Any]:
    return validate_batch_analysis_impl(_PROXY, value, batch, task_views)


def _analysis_output_budget(
    batch: dict[str, Any], task_views: dict[str, list[dict[str, Any]]] | None = None
) -> int:
    return analysis_output_budget_impl(batch, task_views)


def _bounded_analysis_output(
    value: dict[str, Any], *, label: str, token_limit: int, byte_limit: int | None = None
) -> str:
    return bounded_analysis_output_impl(_PROXY, value, label=label, token_limit=token_limit, byte_limit=byte_limit)


def _admit_analysis_for_synthesis(
    value: dict[str, Any], *, max_bytes: int, max_input_tokens: int
) -> tuple[dict[str, Any], int]:
    return admit_analysis_for_synthesis_impl(_PROXY, value, max_bytes=max_bytes, max_input_tokens=max_input_tokens)


def _error_type(exc: BaseException) -> str:
    return error_type_impl(exc)


def _persist_batch_integrity(
    workspace: Path, *, coverage: dict[str, Any], task_view_coverage: dict[str, Any],
    requests: list[dict[str, Any]], batch_attempts: list[dict[str, Any]], status: str,
    model_invoked: bool, error: BaseException | None = None, model_request_count: int = 0,
) -> None:
    persist_batch_integrity_impl(
        _PROXY, workspace, coverage=coverage, task_view_coverage=task_view_coverage,
        requests=requests, batch_attempts=batch_attempts, status=status,
        model_invoked=model_invoked, error=error, model_request_count=model_request_count,
    )


def _take_task_view_reconciliation(value: dict[str, Any]) -> dict[str, list[str]]:
    return take_task_view_reconciliation_impl(value)


def _quote_matches_source(quote: str, raw_text: str) -> bool:
    return quote_matches_source_impl(quote, raw_text)


def _task_view_refs(row: dict[str, Any]) -> set[str]:
    return task_view_refs_impl(row)


def _coverage_checklist(workspace: Path) -> str:
    return coverage_checklist_impl(workspace)


def _synthesis_request(
    *,
    original_prompt: str,
    base: str,
    batch_outputs: list[tuple[str, str]],
    schema: dict[str, Any] | None = None,
    review: bool = False,
) -> str:
    return synthesis_request_impl(
        _PROXY, original_prompt=original_prompt, base=base, batch_outputs=batch_outputs, schema=schema, review=review
    )


def _measured_request_text(
    prompt: str, schema: dict[str, Any] | None, *, schema_name: str = "newrouge_capability_batch_analysis"
) -> str:
    return measured_request_text_impl(prompt, schema, schema_name=schema_name)


def _pack_analysis_tables(value: dict[str, Any]) -> dict[str, Any]:
    return pack_analysis_tables_impl(value)


def _synthesis_base(base: str) -> str:
    return synthesis_base_impl(base)


def _synthesis_capacity_report(
    fixed_text: str, *, analysis_budgets: list[tuple[str, int]], max_bytes: int, max_input_tokens: int, reserved_tokens: int
) -> dict[str, Any]:
    return synthesis_capacity_report_impl(
        fixed_text,
        analysis_budgets=analysis_budgets,
        max_bytes=max_bytes,
        max_input_tokens=max_input_tokens,
        reserved_tokens=reserved_tokens,
    )


def _staged_synthesis_request(
    *, original_prompt: str, base: str, batch_outputs: list[tuple[str, str]], previous: Any, stage: int, stage_count: int, review: bool = False
) -> str:
    return staged_synthesis_request_impl(
        _PROXY,
        original_prompt=original_prompt,
        base=base,
        batch_outputs=batch_outputs,
        previous=previous,
        stage=stage,
        stage_count=stage_count,
        review=review,
    )


def _synthesis_plan(
    fixed_text: str,
    *,
    analysis_budgets: list[tuple[str, int]],
    max_bytes: int,
    max_input_tokens: int,
    reserved_tokens: int,
    analysis_bytes: dict[str, int] | None = None,
) -> dict[str, Any]:
    return synthesis_plan_impl(
        _PROXY,
        fixed_text,
        analysis_budgets=analysis_budgets,
        max_bytes=max_bytes,
        max_input_tokens=max_input_tokens,
        reserved_tokens=reserved_tokens,
        analysis_bytes=analysis_bytes,
    )


def _plan_capacity_report(plan: dict[str, Any]) -> dict[str, Any]:
    return plan_capacity_report_impl(plan)


def _execute_synthesis_plan(
    *, plan: dict[str, Any], analyses: list[tuple[str, str]], original_prompt: str, base: str,
    checklist: str, workspace: Any, output_path: Any, schema_path: Any, output_tokens: int,
    measured: Any, dispatch: Any, event: Any,
) -> None:
    execute_synthesis_plan_impl(
        _PROXY, plan=plan, analyses=analyses, original_prompt=original_prompt, base=base,
        checklist=checklist, workspace=workspace, output_path=output_path, schema_path=schema_path,
        output_tokens=output_tokens, measured=measured, dispatch=dispatch, event=event,
    )


def _validate_synthesis_draft(
    raw: str, *, workspace: Any, schema_path: Any, token_limit: int, byte_limit: int
) -> dict[str, Any]:
    return validate_synthesis_draft_impl(
        raw, workspace=workspace, schema_path=schema_path, token_limit=token_limit, byte_limit=byte_limit
    )


def _run_batched_session(
    *, workspace: Path, prompt_path: Path, output_path: Path, timeout_sec: int, max_bytes: int,
    output_schema_path: Path | None = None, max_input_tokens: int = DEFAULT_MAX_INPUT_TOKENS,
    model_request_budget: int | None = None,
) -> dict[str, Any]:
    return run_batched_session_impl(
        _PROXY, workspace=workspace, prompt_path=prompt_path, output_path=output_path,
        timeout_sec=timeout_sec, max_bytes=max_bytes, output_schema_path=output_schema_path,
        max_input_tokens=max_input_tokens, model_request_budget=model_request_budget,
    )


def run(args: argparse.Namespace) -> int:
    return run_impl(_PROXY, args)


def main(argv: list[str] | None = None) -> int:
    return main_impl(_PROXY, __doc__, argv)


if __name__ == "__main__":
    raise SystemExit(main())
