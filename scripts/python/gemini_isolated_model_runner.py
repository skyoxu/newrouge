#!/usr/bin/env python3
"""No-tools isolated runner backed by the authenticated Gemini CLI session."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from openai_isolated_model_runner import (
    DEFAULT_MAX_BYTES,
    _error_type,
    _persist_batch_integrity,
    _take_task_view_reconciliation,
    batched_workspace_parts,
    workspace_payload,
)
import openai_isolated_model_runner as api
from _capability_input_integrity import (
    CODEX_MAX_TURN_BYTES,
    DEFAULT_MAX_INPUT_TOKENS,
    REPORT_NAME,
    TASK_VIEW_CHUNK_CHAR_BUDGET,
    check_workspace_request,
    configured_input_limit,
    measure_request,
    task_view_batch_rows,
    task_view_payload_chunks,
    validate_batches,
)
from _gemini_cli_protocol import (
    FORBIDDEN_MODEL_ALIASES,
    POLICY as GEMINI_EVIDENCE_POLICY,
    SOURCE as GEMINI_IDENTITY_SOURCE,
    find_gemini_executable,
    requested_reasoning_effort,
    run_request as run_gemini_request,
)
from _gemini_isolated_model_runner_batched import run_batched_gemini as _impl_run_batched_gemini
from _gemini_isolated_model_runner_exec import run as _impl_run
from _isolated_runner_registry import GEMINI_RUNNER_SCRIPT, default_repo_root, resolve_runner_spec
from _planning_skill_common import atomic_json, load_json, validate_output_schema

SCHEMA = "newrouge.isolated-model-runner.v1"
MODEL_IDENTITY_SOURCE = GEMINI_IDENTITY_SOURCE
GEMINI_MAX_TURN_BYTES = CODEX_MAX_TURN_BYTES

_LAST_MODEL_IDENTITY: str | None = None
_LAST_MODEL_PROVIDER: str | None = None
_MODEL_IDENTITY_EVIDENCE: list[dict[str, object]] = []


class _LiveModuleProxy:
    def __init__(self, namespace: dict[str, Any]) -> None:
        object.__setattr__(self, "_ns", namespace)

    def __getattr__(self, name: str) -> Any:
        return self._ns[name]

    def __setattr__(self, name: str, value: Any) -> None:
        self._ns[name] = value


_PROXY = _LiveModuleProxy(globals())


def _resolve_governed_gemini_config(cli_model: str | None = None) -> tuple[str, str, str, str]:
    """Return (provider, exact_model, system_instruction, default_reasoning_effort)."""
    spec = resolve_runner_spec(GEMINI_RUNNER_SCRIPT, default_repo_root())
    governed_model = spec.model
    override_raw = str(os.environ.get("NEWROGUE_GEMINI_MODEL_OVERRIDE") or "").strip()
    override_flag = override_raw.casefold() in {"1", "true", "yes", "allow"}

    requested = str(cli_model or "").strip()
    if requested.startswith("google/"):
        requested = requested[len("google/") :]

    if requested:
        if any(ch.isspace() for ch in requested) or requested.casefold() in FORBIDDEN_MODEL_ALIASES:
            raise ValueError(f"gemini_model_invalid:{requested}")
        if requested != governed_model:
            if not override_raw:
                raise ValueError(
                    f"gemini_model_conflict:cli={requested};governed={governed_model}"
                )
            if not override_flag and override_raw != requested:
                raise ValueError(
                    f"gemini_model_override_mismatch:cli={requested};override={override_raw}"
                )
        chosen_model = requested
    elif override_raw and not override_flag:
        if any(ch.isspace() for ch in override_raw) or override_raw.casefold() in FORBIDDEN_MODEL_ALIASES:
            raise ValueError(f"gemini_model_override_invalid:{override_raw}")
        chosen_model = override_raw
    else:
        chosen_model = governed_model

    if not spec.system_instruction:
        raise ValueError("gemini_system_instruction_missing")
    return spec.provider, chosen_model, spec.system_instruction, spec.reasoning_effort


def _run_gemini_turn(
    executable: str,
    workspace: Path,
    *,
    prompt: str,
    output: Path,
    schema_path: Path | None,
    timeout_sec: int,
    exact_model: str,
    system_instruction: str,
    default_reasoning_effort: str,
) -> str:
    global _LAST_MODEL_IDENTITY, _LAST_MODEL_PROVIDER, _MODEL_IDENTITY_EVIDENCE
    _ = workspace
    encoded_len = len(prompt.encode("utf-8"))
    if encoded_len > GEMINI_MAX_TURN_BYTES:
        raise ValueError(
            f"runner_input_too_large:complete_request_bytes={encoded_len};limit={GEMINI_MAX_TURN_BYTES}"
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary_output = output.with_name(f"{output.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    journal_path = output.with_name(f"{output.name}.{uuid.uuid4().hex}.gemini-stream.jsonl")
    try:
        schema = load_json(schema_path, {}) if schema_path is not None else None
        raw, evidence = run_gemini_request(
            executable,
            prompt=prompt,
            schema=schema,
            timeout_sec=max(1, timeout_sec),
            model=exact_model,
            system_instruction=system_instruction,
            default_reasoning_effort=default_reasoning_effort,
            journal_path=journal_path,
            root=default_repo_root(),
        )
        model = str(evidence["model"])
        provider = str(evidence["model_provider"])
        if model != exact_model:
            raise ValueError(f"gemini_runtime_model_mismatch:expected={exact_model};actual={model}")
        if _LAST_MODEL_IDENTITY is not None and _LAST_MODEL_IDENTITY != model:
            raise ValueError(f"model_identity_changed:{_LAST_MODEL_IDENTITY}->{model}")
        if _LAST_MODEL_PROVIDER is not None and _LAST_MODEL_PROVIDER != provider:
            raise ValueError(f"model_provider_changed:{_LAST_MODEL_PROVIDER}->{provider}")
        temporary_output.write_bytes(raw.encode("utf-8"))
        temporary_output.replace(output)
        _LAST_MODEL_IDENTITY, _LAST_MODEL_PROVIDER = model, provider
        _MODEL_IDENTITY_EVIDENCE.append(evidence)
        return raw
    finally:
        temporary_output.unlink(missing_ok=True)


def _run_batched_gemini(
    workspace: Path,
    prompt_path: Path,
    output_path: Path,
    *,
    executable: str | None,
    exact_model: str,
    system_instruction: str,
    default_reasoning_effort: str,
    timeout_sec: int,
    max_bytes: int,
    max_input_tokens: int,
    output_schema_path: Path | None = None,
    preflight: bool = False,
    model_request_budget: int | None = None,
    synthesis_timeout_sec: int = 1200,
    resume_evidence: bool = False,
) -> dict[str, object]:
    return _impl_run_batched_gemini(
        _PROXY,
        workspace,
        prompt_path,
        output_path,
        executable=executable,
        exact_model=exact_model,
        system_instruction=system_instruction,
        default_reasoning_effort=default_reasoning_effort,
        timeout_sec=timeout_sec,
        max_bytes=max_bytes,
        max_input_tokens=max_input_tokens,
        output_schema_path=output_schema_path,
        preflight=preflight,
        model_request_budget=model_request_budget,
        synthesis_timeout_sec=synthesis_timeout_sec,
        resume_evidence=resume_evidence,
    )


def description(cli_model: str | None = None) -> dict[str, object]:
    requested = requested_reasoning_effort()
    provider, exact_model, _sys_inst, _default_effort = _resolve_governed_gemini_config(cli_model)
    value: dict[str, object] = {
        "schema_version": SCHEMA,
        "filesystem_scope": "prompt_only",
        "fresh_session_per_invocation": True,
        "can_read_outside_workspace": False,
        "model": exact_model,
        "model_provider": provider,
        "model_identity": f"{provider}/{exact_model}",
        "model_identity_source": MODEL_IDENTITY_SOURCE,
        "model_identity_required": True,
        "model_identity_scope": "runtime_configuration",
        "evidence_policy": GEMINI_EVIDENCE_POLICY,
        "provider_identity_verified": False,
        "tool_access_scope": "none",
        "transport": "gemini-cli-stream-json",
        "model_tools": [],
        "request_accounting": "exact_per_runner_invocation",
        "request_count_semantics": "gemini-cli-turns-not-provider-billing",
        "supports_batched_session": True,
        "supports_input_preflight": True,
        "supports_request_budget": True,
        "supports_synthesis_budget": True,
    }
    if requested is not None:
        value["requested_reasoning_effort"] = requested
    return value


def run(args: argparse.Namespace) -> int:
    return _impl_run(_PROXY, args)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--describe", action="store_true")
    parser.add_argument("--workspace")
    parser.add_argument("--prompt-file")
    parser.add_argument("--output")
    parser.add_argument("--model", default=None)
    parser.add_argument("--timeout-sec", type=int, default=1800)
    parser.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    parser.add_argument("--max-input-tokens", type=int, default=configured_input_limit())
    parser.add_argument(
        "--preflight",
        action="store_true",
        help="Validate Capability input without invoking Gemini CLI",
    )
    parser.add_argument("--model-request-budget", type=int, default=None)
    parser.add_argument("--synthesis-timeout-sec", type=int, default=1200)
    parser.add_argument(
        "--resume-evidence",
        action="store_true",
        help="Explicitly resume synthesis from this workspace accepted evidence batches",
    )
    parser.add_argument("--output-schema", default="")
    args = parser.parse_args()
    try:
        if args.describe:
            print(json.dumps(description(args.model), ensure_ascii=False))
            return 0
        if not args.workspace or not args.prompt_file or not args.output:
            parser.error("--workspace, --prompt-file and --output are required unless --describe is used")
        return run(args)
    except (
        OSError,
        ValueError,
        RuntimeError,
        TimeoutError,
        subprocess.SubprocessError,
        json.JSONDecodeError,
    ) as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
