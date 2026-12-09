#!/usr/bin/env python3
"""No-tools isolated runner backed by the authenticated Codex CLI session."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from openai_isolated_model_runner import (
    DEFAULT_MAX_BYTES,
    batched_workspace_parts,
    _error_type,
    _persist_batch_integrity,
    _take_task_view_reconciliation,
    workspace_payload,
)
import _b_route_codec
import openai_isolated_model_runner as api
from _planning_skill_common import atomic_json, load_json, validate_output_schema
from _codex_app_server import (
    POLICY as APP_SERVER_EVIDENCE_POLICY,
    SOURCE as APP_SERVER_IDENTITY_SOURCE,
    command as app_server_command,
    requested_reasoning_effort,
    run_request as run_app_server_request,
)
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
from _codex_isolated_model_runner_batched import run_batched_codex as _impl_run_batched_codex
from _codex_isolated_model_runner_exec import run as _impl_run

SCHEMA = "newrouge.isolated-model-runner.v1"
MODEL_IDENTITY_SOURCE = APP_SERVER_IDENTITY_SOURCE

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


def _codex_command(executable: str, workspace: Path, output: Path,
                   schema_path: Path | None) -> list[str]:
    return app_server_command(executable)


def _codex_executable() -> str:
    for name in ("codex", "codex.cmd"):
        found = shutil.which(name)
        if found:
            if os.name == "nt":
                parent = Path(found).parent
                for pattern in (
                    "node_modules/@openai/codex/node_modules/@openai/codex-*/vendor/*/bin/codex.exe",
                    "node_modules/@openai/codex/vendor/*/bin/codex.exe",
                ):
                    candidates = list(parent.glob(pattern))
                    if len(candidates) == 1:
                        return str(candidates[0])
            return found
    package_root = str(os.environ.get("CODEX_MANAGED_PACKAGE_ROOT") or "").strip()
    if package_root:
        npm_wrapper = Path(package_root).parents[2] / "codex.cmd"
        if npm_wrapper.is_file():
            return str(npm_wrapper)
        candidate = Path(package_root) / "bin" / "codex.js"
        if candidate.is_file():
            return str(candidate)
    raise ValueError("Codex CLI is unavailable; set CODEX_MANAGED_PACKAGE_ROOT or add codex to PATH")


def _coverage_checklist(workspace: Path) -> str:
    """Append compact machine-readable IDs for the model's final audit."""
    try:
        semantics = _b_route_codec.strict_json_loads(
            (workspace / "analysis-input/semantic-requirements.v1.json")
            .read_text(encoding="utf-8")
        )
        ledger = _b_route_codec.strict_json_loads(
            (workspace / "analysis-input/source-blocks.v1.json")
            .read_text(encoding="utf-8")
        )
        requirements = [
            str(row.get("requirement_id"))
            for row in semantics.get("requirements", [])
            if isinstance(row, dict)
            and row.get("status", "active") == "active"
            and row.get("delivery_relevant") is True
        ]
        blocks = [
            str(row.get("block_id"))
            for row in ledger.get("blocks", [])
            if isinstance(row, dict) and row.get("block_id")
        ]
        batch_index = _b_route_codec.strict_json_loads(
            (workspace / "analysis-input/model-batches/batch-index.json")
            .read_text(encoding="utf-8")
        )
        return (
            "\n\nFINAL COVERAGE AUDIT (machine-generated IDs; do not omit):\n"
            "Before returning JSON, verify every active delivery Requirement appears "
            "exactly once in capabilities or ungrouped_requirements. Verify every "
            "Source Block ID appears exactly once in source_accounting.\n"
            "REQUIREMENT_IDS=" + ",".join(requirements) + "\n"
            "SOURCE_BLOCK_IDS=" + ",".join(blocks) + "\n"
            "SOURCE_ACCOUNTING_INDEX=" + json.dumps({str(index): block_id for index, block_id in enumerate(blocks)}, ensure_ascii=False, separators=(",", ":")) + "\n"
            "EXPECTED_BATCH_COUNT=" + str(batch_index.get("batch_count") or len(batch_index.get("batches", []))) + "\n"
            "EXPECTED_SOURCE_BLOCK_COUNT=" + str(batch_index.get("block_count") or len(blocks)) + "\n"
            "EXPECTED_REQUIREMENT_COUNT=" + str(batch_index.get("requirement_count") or len(requirements)) + "\n"
        )
    except (OSError, ValueError, TypeError):
        return ""


def _run_codex_request(executable: str, workspace: Path, *, prompt: str, output: Path,
                       schema_path: Path | None, timeout_sec: int) -> str:
    global _LAST_MODEL_IDENTITY, _LAST_MODEL_PROVIDER, _MODEL_IDENTITY_EVIDENCE
    if len(prompt.encode("utf-8")) > CODEX_MAX_TURN_BYTES:
        raise ValueError("runner_input_too_large:complete_request_bytes=" +
                         str(len(prompt.encode("utf-8"))) + ";limit=" + str(CODEX_MAX_TURN_BYTES))
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary_output = output.with_name(f"{output.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    journal_path = output.with_name(f"{output.name}.{uuid.uuid4().hex}.app-server.jsonl")
    try:
        schema = load_json(schema_path, {}) if schema_path is not None else None
        with tempfile.TemporaryDirectory(prefix="newrouge-codex-no-tools-") as isolated_cwd:
            raw, evidence = run_app_server_request(executable, cwd=Path(isolated_cwd).resolve(),
                prompt=prompt, schema=schema, timeout_sec=max(1, timeout_sec), journal_path=journal_path)
        model, provider = str(evidence["model"]), str(evidence["model_provider"])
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


def _run_batched_codex(workspace: Path, prompt_path: Path, output_path: Path, *,
                       executable: str | None, timeout_sec: int, max_bytes: int,
                       max_input_tokens: int, output_schema_path: Path | None = None,
                       preflight: bool = False,
                       model_request_budget: int | None = None,
                       synthesis_timeout_sec: int = 1200,
                       resume_evidence: bool = False) -> dict[str, object]:
    return _impl_run_batched_codex(
        _PROXY,
        workspace,
        prompt_path,
        output_path,
        executable=executable,
        timeout_sec=timeout_sec,
        max_bytes=max_bytes,
        max_input_tokens=max_input_tokens,
        output_schema_path=output_schema_path,
        preflight=preflight,
        model_request_budget=model_request_budget,
        synthesis_timeout_sec=synthesis_timeout_sec,
        resume_evidence=resume_evidence,
    )


def description() -> dict[str, object]:
    requested = requested_reasoning_effort()
    value = {
        "schema_version": SCHEMA,
        "filesystem_scope": "prompt_only",
        "fresh_session_per_invocation": True,
        "can_read_outside_workspace": False,
        "model": "environment-default",
        "model_identity_source": MODEL_IDENTITY_SOURCE,
        "model_identity_required": True,
        "model_identity_scope": "runtime_configuration", "evidence_policy": APP_SERVER_EVIDENCE_POLICY,
        "provider_identity_verified": False,
        "tool_access_scope": "none",
        "transport": "codex-app-server-stdio",
        "model_tools": [],
        "request_accounting": "exact_per_runner_invocation",
        "request_count_semantics": "app-server-turns-not-provider-billing",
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
    parser.add_argument("--timeout-sec", type=int, default=1800)
    parser.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    parser.add_argument('--max-input-tokens', type=int, default=configured_input_limit())
    parser.add_argument('--preflight', action='store_true', help='Validate Capability input without invoking Codex')
    parser.add_argument('--model-request-budget', type=int, default=None)
    parser.add_argument('--synthesis-timeout-sec', type=int, default=1200)
    parser.add_argument('--resume-evidence', action='store_true',
        help='Explicitly resume synthesis from this workspace accepted evidence batches')
    parser.add_argument("--output-schema", default="")
    args = parser.parse_args()
    if args.describe:
        print(json.dumps(description(), ensure_ascii=False))
        return 0
    if not args.workspace or not args.prompt_file or not args.output:
        parser.error("--workspace, --prompt-file and --output are required unless --describe is used")
    try:
        return run(args)
    except (OSError, ValueError, RuntimeError, TimeoutError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
