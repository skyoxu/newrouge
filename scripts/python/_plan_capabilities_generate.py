#!/usr/bin/env python3
"""Isolated candidate generation stage helpers for Capability planning."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

from _plan_capabilities_prompts import _build_candidate_retry_context


_FATAL_INPUT_ERRORS = (
    "runner_input_too_large",
    "runner_context_budget_exceeded",
    "capability_input_integrity_",
    "capability_batch_analysis_output_budget_exceeded",
    "capability_synthesis_draft_invalid",
    "capability_synthesis_analysis_conservation_mismatch",
    "model_request_budget_exhausted",
)


def _execute_candidate_attempt(
    cap: Any,
    run_path: Path,
    state: dict[str, Any],
    *,
    runner: Path,
    runner_info: dict[str, Any],
    workspace: Path,
    prompt_path: Path,
    output: Path,
    schema_path: Path,
    ledger: dict[str, Any],
    semantics: dict[str, Any],
    attempt_record: dict[str, Any],
    attempt_timeout: int,
    synthesis_budget_sec: int,
    request_allowance: int | None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, list[str], float]:
    receipt: dict[str, Any] | None = None
    candidate: dict[str, Any] | None = None
    errors: list[str] = []
    started = time.monotonic()
    try:
        receipt = cap.run_isolated_model(
            runner,
            workspace=workspace,
            prompt_path=prompt_path,
            output_path=output,
            timeout_sec=attempt_timeout - synthesis_budget_sec,
            output_schema=schema_path,
            model_request_budget=(
                request_allowance if runner_info.get("supports_request_budget") is True else None
            ),
            synthesis_timeout_sec=synthesis_budget_sec or None,
        )
        candidate = cap.parse_model_json(output)
        candidate = cap.normalize_candidate_output(candidate, ledger)
        errors = cap.validate_candidate(
            candidate, ledger, semantics, str(state["analysis_identity_sha256"])
        )
    except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        errors = [f"runner_or_output_failure:{exc}"]
    except BaseException as exc:
        request_count = cap._runner_request_count(workspace, receipt, runner_info, request_allowance)
        cap._finish_attempt(
            state, attempt_record, elapsed_sec=time.monotonic() - started,
            receipt=receipt, request_count=request_count,
        )
        attempt_record.update(status="interrupted", error=type(exc).__name__)
        cap.atomic_json(run_path, state)
        raise
    elapsed = time.monotonic() - started
    request_count = cap._runner_request_count(workspace, receipt, runner_info, request_allowance)
    cap._finish_attempt(
        state, attempt_record, elapsed_sec=elapsed, receipt=receipt, request_count=request_count,
    )
    return receipt, candidate, errors, elapsed


def _bind_candidate_actual_model(
    state: dict[str, Any], receipt: dict[str, Any] | None, errors: list[str],
) -> str:
    actual_model = str((receipt or {}).get("model") or "").strip()
    if actual_model.lower() in {"auto", "automatic"}:
        actual_model = ""
    # A transport/runner exception leaves no receipt at all. In that
    # case the primary runner_or_output_failure is the actionable
    # error; do not append a misleading model-identity failure. An
    # explicit empty receipt still fails closed because a successful
    # model invocation must identify the model that produced it.
    if receipt is not None and not actual_model:
        errors.append("actual_model_identity_missing")
    expected_actual_model = str(state.get("actual_model") or "").strip()
    if actual_model and expected_actual_model and actual_model != expected_actual_model:
        errors.append(f"actual_model_mismatch:{actual_model}!={expected_actual_model}")
    elif actual_model:
        # Bind the run to the first observed runtime model even when
        # this attempt has a candidate/structure error. A failed
        # candidate must not leave the run unbound so that a later
        # retry can silently switch models.
        state["actual_model"] = actual_model
    return actual_model


def _persist_candidate_attempt(
    cap: Any,
    root: Path,
    run_path: Path,
    run_dir: Path,
    state: dict[str, Any],
    record: dict[str, Any],
    attempt_record: dict[str, Any],
    *,
    label: str,
    attempt_no: int,
    retry_mode: str,
    repair_seed_path: Path | None,
    repair_seed_sha256: str | None,
    runner_info: dict[str, Any],
    prompt_sha: str,
    elapsed: float,
    receipt: dict[str, Any] | None,
    candidate: dict[str, Any] | None,
    output: Path,
    errors: list[str],
) -> bool:
    actual_model = _bind_candidate_actual_model(state, receipt, errors)
    meta = {
        "candidate": label,
        "attempt": attempt_no,
        "retry_mode": retry_mode,
        "repair_seed_path": cap.relative(root, repair_seed_path) if repair_seed_path is not None else None,
        "repair_seed_sha256": repair_seed_sha256,
        "model": actual_model,
        "runner_contract_model": runner_info.get("model"),
        "runner": runner_info,
        "prompt_sha256": prompt_sha,
        "analysis_identity_sha256": state["analysis_identity_sha256"],
        "elapsed_active_sec": elapsed,
        "validation_errors": errors,
        "error_type": cap._classify_runner_error(errors),
        "receipt": receipt or {},
        "output_sha256": cap.file_sha(output) if output.is_file() else None,
    }
    attempt_record.update(meta, status="completed" if not errors else "failed")
    cap.atomic_json(run_dir / "candidates" / "attempts" / f"{label}-attempt-{attempt_no}.meta.json", meta)
    if candidate is not None:
        cap.atomic_json(run_dir / "candidates" / "attempts" / f"{label}-attempt-{attempt_no}.json", candidate)
    elif output.is_file():
        raw_target = run_dir / "candidates" / "attempts" / f"{label}-attempt-{attempt_no}.raw.txt"
        raw_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(output, raw_target)
    valid = False
    if not errors and candidate is not None:
        persisted = run_dir / "candidates" / f"{label}.json"
        cap.atomic_json(persisted, candidate)
        final_meta = dict(meta)
        final_meta["output_sha256"] = cap.file_sha(persisted)
        record["valid_attempt"] = attempt_no
        record["final_meta"] = final_meta
        cap.atomic_json(run_dir / "candidates" / f"{label}.meta.json", final_meta)
        valid = True
    cap.atomic_json(run_path, state)
    _raise_on_fatal_input_error(cap, run_path, state, errors)
    return valid


def _raise_on_fatal_input_error(
    cap: Any, run_path: Path, state: dict[str, Any], errors: list[str],
) -> None:
    input_error = next(
        (kind for kind in _FATAL_INPUT_ERRORS if any(kind in error for error in errors)),
        None,
    )
    if not input_error:
        return
    reason_prefix = (
        "Capability model request budget exhausted: "
        if input_error == "model_request_budget_exhausted"
        else "Capability analysis output rejected: "
        if input_error == "capability_batch_analysis_output_budget_exceeded"
        else "Capability input rejected before generation: "
    )
    state.update(
        phase="generation-blocked",
        error_type="request_budget_exhausted" if input_error == "model_request_budget_exhausted" else input_error,
        stop_reason=reason_prefix + ";".join(errors),
    )
    cap.atomic_json(run_path, state)
    raise ValueError(state["stop_reason"])


def _prepare_candidate_attempt_workspace(
    cap: Any, run_dir: Path, label: str, attempt_no: int, attempts: list[dict[str, Any]],
) -> tuple[Path, Path, Path, Path, dict[str, Any], dict[str, Any], str, Path | None, str | None]:
    workspace = run_dir / "isolated-workspaces" / label / f"attempt-{attempt_no}"
    if workspace.exists():
        shutil.rmtree(workspace)
    workspace.mkdir(parents=True)
    cap._copy_analysis(run_dir, workspace)
    prompt_path = workspace / "prompt.txt"
    retry_guidance, retry_mode, repair_seed_path, repair_seed_sha256 = _build_candidate_retry_context(
        cap, run_dir, workspace, label, attempts,
    )
    prompt_path.write_text(cap.CANDIDATE_PROMPT + retry_guidance, encoding="utf-8", newline="\n")
    output = workspace / "candidate.json"
    schema_path = workspace / "candidate-schema.json"
    ledger = cap.load_json(workspace / "analysis-input/source-blocks.v1.json", {})
    semantics = cap.load_json(workspace / "analysis-input/semantic-requirements.v1.json", {})
    cap.atomic_json(schema_path, cap.candidate_output_schema(ledger, semantics))
    return (
        workspace, prompt_path, output, schema_path, ledger, semantics,
        retry_mode, repair_seed_path, repair_seed_sha256,
    )


def _generate_single_candidate(
    cap: Any, root: Path, run_path: Path, run_dir: Path, state: dict[str, Any],
    *, label: str, runner: Path, runner_info: dict[str, Any],
    timeout_sec: int, prompt_sha: str, max_attempts: int,
) -> dict[str, Any]:
    record = cap._candidate_record(state, label)
    attempts = record.setdefault("attempts", [])
    valid = False
    last_errors: list[str] = []
    while len(attempts) < max_attempts and not valid:
        attempt_no = len(attempts) + 1
        try:
            synthesis_budget_sec = (
                int(cap._budget(state).get("synthesis_budget_sec") or 1200)
                if runner_info.get("supports_synthesis_budget") is True else 0
            )
            attempt_timeout = cap._remaining_attempt_budget(
                state, label=label, timeout_sec=timeout_sec,
                runner_info=runner_info, synthesis_timeout_sec=synthesis_budget_sec,
            )
            synthesis_budget_sec = min(synthesis_budget_sec, max(0, attempt_timeout - 1))
        except ValueError as exc:
            last_errors = [str(exc)]
            break
        (
            workspace, prompt_path, output, schema_path, ledger, semantics,
            retry_mode, repair_seed_path, repair_seed_sha256,
        ) = _prepare_candidate_attempt_workspace(cap, run_dir, label, attempt_no, attempts)
        cap._preflight_model_input(
            run_path, state, runner=runner, runner_info=runner_info,
            workspace=workspace, prompt_path=prompt_path, output=output,
            stage="generation", output_schema=schema_path,
        )
        request_allowance = cap._attempt_request_allowance(state, runner_info)
        attempt_record = cap._begin_attempt(
            run_path, state, attempts, label=label, timeout_sec=attempt_timeout,
            runner_info=runner_info,
            metadata={
                "synthesis_budget_sec": synthesis_budget_sec,
                "retry_mode": retry_mode,
                "repair_seed_path": cap.relative(root, repair_seed_path) if repair_seed_path is not None else None,
                "repair_seed_sha256": repair_seed_sha256,
                "request_budget_report_workspace": str(workspace),
            },
            request_reservation=request_allowance,
        )
        receipt, candidate, errors, elapsed = _execute_candidate_attempt(
            cap, run_path, state, runner=runner, runner_info=runner_info,
            workspace=workspace, prompt_path=prompt_path, output=output,
            schema_path=schema_path, ledger=ledger, semantics=semantics,
            attempt_record=attempt_record, attempt_timeout=attempt_timeout,
            synthesis_budget_sec=synthesis_budget_sec, request_allowance=request_allowance,
        )
        valid = _persist_candidate_attempt(
            cap, root, run_path, run_dir, state, record, attempt_record,
            label=label, attempt_no=attempt_no, retry_mode=retry_mode,
            repair_seed_path=repair_seed_path, repair_seed_sha256=repair_seed_sha256,
            runner_info=runner_info, prompt_sha=prompt_sha, elapsed=elapsed,
            receipt=receipt, candidate=candidate, output=output, errors=errors,
        )
        last_errors = [] if valid else errors
    return {
        "candidate": label, "valid": valid, "reused": False,
        "attempt_count": len(record.get("attempts", [])), "errors": last_errors,
    }


def generate_impl(
    cap: Any, root: Path, *, run_id: str, runner: Path, timeout_sec: int,
) -> dict[str, Any]:
    run_path, state = cap._load_run(root, run_id)
    cap._recover_interrupted_attempts(run_path, state)
    if state.get("formal_ready") is not True:
        raise ValueError("formal generation is blocked until the explicit Chapter 5 scope is ready")
    runner_info = cap.inspect_isolated_runner(runner)
    if (
        int(state.get("model_batch_count") or 0) + int(state.get("task_view_chunk_count") or 0) > 1
        and runner_info.get("supports_batched_session") is not True
    ):
        raise ValueError(
            "formal Capability generation with multiple model batches requires supports_batched_session=true"
        )
    run_dir = run_path.parent
    prompt_sha = cap.text_sha(cap.CANDIDATE_PROMPT)
    state["runner"] = runner_info
    outputs = []
    blocked: list[str] = []
    max_attempts = 1 + int(cap._budget(state).get("candidate_retry_limit") or 0)
    for index in range(1, 4):
        label = f"candidate-{index}"
        if cap._valid_candidate_reusable(run_dir, state, label, prompt_sha=prompt_sha, runner_info=runner_info):
            outputs.append({"candidate": label, "valid": True, "reused": True, "errors": []})
            continue
        row = _generate_single_candidate(
            cap, root, run_path, run_dir, state, label=label, runner=runner,
            runner_info=runner_info, timeout_sec=timeout_sec, prompt_sha=prompt_sha,
            max_attempts=max_attempts,
        )
        outputs.append(row)
        if not row["valid"]:
            blocked.append(label)
    valid_labels = [str(row.get("candidate")) for row in outputs if row.get("valid")]
    # Independent LLM review only needs two structurally valid alternatives.
    # A single stubborn candidate must not discard otherwise valid LLM work.
    if blocked and len(valid_labels) < 2:
        state["phase"] = "generation-blocked"
        by_label = {str(row.get("candidate")): row for row in outputs if isinstance(row, dict)}
        details = []
        for label in blocked:
            errors = by_label.get(label, {}).get("errors", [])
            first = str(errors[0])[:1200] if isinstance(errors, list) and errors else "no_error_detail"
            details.append(f"{label}={first}")
        state["stop_reason"] = (
            "invalid_or_budget_exhausted_candidates:" + ",".join(blocked) + "; " + " | ".join(details)
        )
        cap.atomic_json(run_path, state)
        raise ValueError(state["stop_reason"])
    state["phase"] = "candidates-generated"
    state["stop_reason"] = None
    cap.atomic_json(run_path, state)
    return {"run_id": run_id, "status": "complete", "candidates": outputs, "budget": state["budget"]}
