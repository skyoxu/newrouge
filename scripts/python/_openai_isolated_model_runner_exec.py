"""Single-shot execution and CLI entrypoints for the OpenAI isolated model runner."""

from __future__ import annotations

import argparse
import json
import uuid
from pathlib import Path
from typing import Any


def _run_single_shot(
    m: Any,
    args: argparse.Namespace,
    *,
    workspace: Path,
    prompt_path: Path,
    output_path: Path,
    schema_path: Path | None,
) -> dict[str, Any]:
    payload = m.workspace_payload(
        workspace,
        prompt_path=prompt_path,
        output_path=output_path,
        max_bytes=args.max_bytes,
    )
    visible = payload
    if schema_path is not None:
        visible += "\n" + json.dumps({"text": {"format": {
            "type": "json_schema", "name": "newrouge_mvg_review",
            "strict": True, "schema": m.load_json(schema_path),
        }}}, ensure_ascii=False)
    integrity = m.check_workspace_request(
        workspace, visible, max_bytes=args.max_bytes,
        max_input_tokens=getattr(args, "max_input_tokens", m.configured_input_limit()),
    )
    request_budget = getattr(args, "model_request_budget", None)
    if request_budget is not None and request_budget < 1:
        integrity.update(status="request_budget_exhausted", model_invoked=False,
            model_request_count=0, request_count_complete=True, error="model_request_budget_exhausted:limit=0")
        m.atomic_json(workspace / m.REPORT_NAME, integrity)
        raise ValueError("model_request_budget_exhausted:limit=0")
    integrity.update(status="running", model_invoked=True, model_request_count=1, request_count_complete=True)
    m.atomic_json(workspace / m.REPORT_NAME, integrity)
    actual_model, evidence, output_text = _dispatch_single_shot(
        m, args, workspace=workspace, output_path=output_path,
        schema_path=schema_path, payload=payload, integrity=integrity,
    )
    receipt = {
        "schema_version": "newrouge.isolated-model-runner-receipt.v1",
        "model": actual_model,
        "model_identity": actual_model,
        "model_identity_verified": True,
        "model_identity_source": m.MODEL_IDENTITY_SOURCE,
        "model_identity_evidence": [evidence],
        "transport": "openai-api-text-only",
        "response_id": evidence["response_id"],
        "output_chars": len(output_text),
        "model_tools": [],
        "model_request_count": 1,
        "runner_invocations": 1,
        "request_count_observable": True,
        "batch_count": 0,
        "workspace": workspace.as_posix(),
        "input_integrity": integrity,
    }
    integrity.update(status="completed", model_request_count=1, request_count_complete=True)
    m.atomic_json(workspace / m.REPORT_NAME, integrity)
    return receipt


def _dispatch_single_shot(
    m: Any,
    args: argparse.Namespace,
    *,
    workspace: Path,
    output_path: Path,
    schema_path: Path | None,
    payload: str,
    integrity: dict[str, Any],
) -> tuple[str, dict[str, str], str]:
    temporary_output = output_path.with_name(f"{output_path.name}.{uuid.uuid4().hex}.tmp")
    try:
        response = m._response(
            client=m._openai_client(args.timeout_sec),
            prompt=payload,
            previous_response_id=None,
            timeout_sec=args.timeout_sec,
            output_schema=m.load_json(schema_path) if schema_path is not None else None,
            max_output_tokens=None,
        )
        actual_model, evidence = m.response_identity(response, source=m.MODEL_IDENTITY_SOURCE)
        output_text = m._extract_response_output_text(response)
        if not output_text:
            raise ValueError("OpenAI response returned empty output")
        temporary_output.write_bytes(output_text.encode("utf-8"))
        if schema_path is not None:
            m.validate_output_schema(temporary_output, schema_path)
        temporary_output.replace(output_path)
        return actual_model, evidence, output_text
    except BaseException as exc:
        integrity.update(status="failed", error=f"{type(exc).__name__}:{exc}"[:1000])
        m.atomic_json(workspace / m.REPORT_NAME, integrity)
        raise
    finally:
        temporary_output.unlink(missing_ok=True)


def run_impl(m: Any, args: argparse.Namespace) -> int:
    workspace = Path(args.workspace).resolve()
    prompt_path = Path(args.prompt_file).resolve()
    output_path = Path(args.output).resolve()
    if not workspace.is_dir():
        raise ValueError("workspace directory is missing")
    schema_value = getattr(args, "output_schema", "")
    schema_path = Path(schema_value).resolve() if schema_value else None
    if schema_path is not None and not schema_path.is_relative_to(workspace):
        raise ValueError("output schema path must be inside workspace")
    backend = m.inspect_llm_backend("openai-api")
    if backend.get("available") is not True:
        reasons = "; ".join(str(value) for value in backend.get("blocking_errors", []))
        raise ValueError(f"openai-api backend unavailable: {reasons}")

    if m._batch_index_path(workspace).is_file():
        receipt = m._run_batched_session(
            workspace=workspace,
            prompt_path=prompt_path,
            output_path=output_path,
            timeout_sec=args.timeout_sec,
            max_bytes=args.max_bytes,
            output_schema_path=schema_path,
            max_input_tokens=args.max_input_tokens,
            model_request_budget=args.model_request_budget,
        )
        print(json.dumps(receipt, ensure_ascii=False))
        return 0

    receipt = _run_single_shot(
        m,
        args,
        workspace=workspace,
        prompt_path=prompt_path,
        output_path=output_path,
        schema_path=schema_path,
    )
    print(json.dumps(receipt, ensure_ascii=False))
    return 0


def main_impl(m: Any, doc: str | None, argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=doc)
    parser.add_argument("--describe", action="store_true")
    parser.add_argument("--workspace", default="")
    parser.add_argument("--prompt-file", default="")
    parser.add_argument("--output", default="")
    parser.add_argument("--timeout-sec", type=int, default=1800)
    parser.add_argument("--max-bytes", type=int, default=m.DEFAULT_MAX_BYTES)
    parser.add_argument("--max-input-tokens", type=int, default=m.configured_input_limit())
    parser.add_argument("--model-request-budget", type=int, default=None)
    parser.add_argument("--output-schema", default="")
    args = parser.parse_args(argv)
    if args.describe:
        print(json.dumps(m.description(), ensure_ascii=False))
        return 0
    if not args.workspace or not args.prompt_file or not args.output:
        parser.error("--workspace, --prompt-file and --output are required unless --describe is used")
    try:
        return m.run(args)
    except (OSError, ValueError, RuntimeError, TimeoutError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)}, ensure_ascii=False))
        return 2
