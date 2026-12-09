"""Execution entry helpers for Gemini isolated model runner."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def _build_receipt(
    parent: Any,
    *,
    transport: str,
    output_path: Path,
    workspace: Path,
    runner_invocations: int,
    model_request_count: int,
    integrity: dict[str, object] | None,
) -> dict[str, object]:
    model = parent._LAST_MODEL_IDENTITY
    provider = parent._LAST_MODEL_PROVIDER
    receipt: dict[str, object] = {
        "schema_version": "newrouge.isolated-model-runner-receipt.v1",
        "model": model,
        "model_provider": provider,
        "model_identity": f"{provider}/{model}" if provider else model,
        "model_identity_source": parent.MODEL_IDENTITY_SOURCE,
        "model_identity_verified": False,
        "runtime_identity_verified": True,
        "model_identity_scope": "runtime_configuration",
        "evidence_policy": parent.GEMINI_EVIDENCE_POLICY,
        "provider_reported_model": None,
        "provider_identity_verified": False,
        "provider_dispatch_count": "unknown",
        "model_identity_evidence": list(parent._MODEL_IDENTITY_EVIDENCE),
        "transport": transport,
        "model_tools": [],
        "runner_invocations": runner_invocations,
        "request_count_observable": True,
        "model_request_count": model_request_count,
        "output_chars": len(output_path.read_text(encoding="utf-8")),
        "workspace": workspace.as_posix(),
    }
    if integrity is not None:
        receipt["input_integrity"] = integrity
    return receipt


def _run_batched_mode(
    parent: Any,
    args: argparse.Namespace,
    workspace: Path,
    prompt_path: Path,
    output_path: Path,
    schema_path: Path | None,
    *,
    exact_model: str,
    system_instruction: str,
    default_effort: str,
) -> int:
    try:
        integrity = parent._run_batched_gemini(
            workspace,
            prompt_path,
            output_path,
            executable=None,
            exact_model=exact_model,
            system_instruction=system_instruction,
            default_reasoning_effort=default_effort,
            timeout_sec=args.timeout_sec,
            max_bytes=min(args.max_bytes, parent.GEMINI_MAX_TURN_BYTES),
            max_input_tokens=getattr(args, "max_input_tokens", parent.DEFAULT_MAX_INPUT_TOKENS),
            output_schema_path=schema_path,
            preflight=getattr(args, "preflight", False),
            model_request_budget=getattr(args, "model_request_budget", None),
            synthesis_timeout_sec=getattr(args, "synthesis_timeout_sec", 1200),
            resume_evidence=getattr(args, "resume_evidence", False),
        )
        if getattr(args, "preflight", False):
            print(
                json.dumps(
                    {"status": "ready", "model_invoked": False, "input_integrity": integrity},
                    ensure_ascii=False,
                )
            )
            return 0
    except ValueError as exc:
        report_path = workspace / parent.REPORT_NAME
        existing = parent.load_json(report_path, {})
        if existing.get("status") not in {"blocked", "failed"}:
            parent.atomic_json(
                report_path,
                {
                    "status": "blocked",
                    "reason": str(exc),
                    "model_invoked": False,
                    "truncation_allowed": False,
                },
            )
        elif existing.get("status") == "failed" and not existing.get("reason"):
            existing["reason"] = str(exc)
            parent.atomic_json(report_path, existing)
        raise
    invocations = int(
        integrity.get("runner_invocations")
        or (len(integrity.get("batch_analysis_sha256", {})) + 1)
    )
    receipt = _build_receipt(
        parent,
        transport="gemini-cli-stream-json-batched",
        output_path=output_path,
        workspace=workspace,
        runner_invocations=invocations,
        model_request_count=int(integrity["model_request_count"]),
        integrity=integrity,
    )
    print(json.dumps(receipt, ensure_ascii=False))
    return 0


def _run_single_mode(
    parent: Any,
    args: argparse.Namespace,
    workspace: Path,
    prompt_path: Path,
    output_path: Path,
    schema_path: Path | None,
    *,
    exact_model: str,
    system_instruction: str,
    default_effort: str,
) -> int:
    payload = parent.workspace_payload(
        workspace, prompt_path=prompt_path, output_path=output_path, max_bytes=args.max_bytes
    )
    integrity = parent.check_workspace_request(
        workspace,
        payload,
        max_bytes=min(args.max_bytes, parent.GEMINI_MAX_TURN_BYTES),
        max_input_tokens=getattr(args, "max_input_tokens", parent.configured_input_limit()),
    )
    if getattr(args, "preflight", False):
        print(json.dumps({"status": "ready", "model_invoked": False, "input_integrity": integrity}, ensure_ascii=False))
        return 0
    if getattr(args, "model_request_budget", None) is not None and args.model_request_budget < 1:
        error = ValueError("model_request_budget_exhausted:limit=0")
        parent.atomic_json(
            workspace / parent.REPORT_NAME,
            {"status": "blocked", "reason": str(error), "model_invoked": False,
             "model_request_count": 0, "request_count_complete": True},
        )
        raise error
    parent.atomic_json(
        workspace / parent.REPORT_NAME,
        {"status": "running", "model_invoked": True, "model_request_count": 1, "request_count_complete": True},
    )
    parent._run_gemini_turn(
        parent.find_gemini_executable(),
        workspace,
        prompt=payload,
        output=output_path,
        schema_path=schema_path,
        timeout_sec=max(1, int(args.timeout_sec)),
        exact_model=exact_model,
        system_instruction=system_instruction,
        default_reasoning_effort=default_effort,
    )
    if not output_path.is_file():
        raise RuntimeError("Gemini CLI produced no output")
    if schema_path is not None:
        parent.validate_output_schema(output_path, schema_path)
    parent.atomic_json(
        workspace / parent.REPORT_NAME,
        {"status": "completed", "model_invoked": True, "model_request_count": 1, "request_count_complete": True},
    )
    receipt = _build_receipt(
        parent,
        transport="gemini-cli-stream-json",
        output_path=output_path,
        workspace=workspace,
        runner_invocations=1,
        model_request_count=1,
        integrity=integrity,
    )
    print(json.dumps(receipt, ensure_ascii=False))
    return 0


def run(parent: Any, args: argparse.Namespace) -> int:
    parent.requested_reasoning_effort()
    _provider, exact_model, system_instruction, default_effort = parent._resolve_governed_gemini_config(
        getattr(args, "model", None)
    )
    parent._LAST_MODEL_IDENTITY = None
    parent._LAST_MODEL_PROVIDER = None
    parent._MODEL_IDENTITY_EVIDENCE = []
    workspace = Path(args.workspace).resolve()
    prompt_path = Path(args.prompt_file).resolve()
    output_path = Path(args.output).resolve()
    if not workspace.is_dir():
        raise ValueError("workspace directory is missing")
    schema_value = getattr(args, "output_schema", "")
    schema_path = Path(schema_value).resolve() if schema_value else None
    if schema_path is not None and not schema_path.is_relative_to(workspace):
        raise ValueError("output schema path must be inside workspace")
    batch_index = workspace / "analysis-input/model-batches/batch-index.json"
    if batch_index.is_file():
        return _run_batched_mode(
            parent, args, workspace, prompt_path, output_path, schema_path,
            exact_model=exact_model, system_instruction=system_instruction, default_effort=default_effort,
        )
    return _run_single_mode(
        parent, args, workspace, prompt_path, output_path, schema_path,
        exact_model=exact_model, system_instruction=system_instruction, default_effort=default_effort,
    )
