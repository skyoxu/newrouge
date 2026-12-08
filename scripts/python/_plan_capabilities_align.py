#!/usr/bin/env python3
"""Selected candidate loading, snapshot freshness, and LLM identity alignment helpers."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any


def _selected_candidate(cap: Any, run_dir: Path, state: dict[str, Any]) -> dict[str, Any]:
    label = str(state.get("selected_candidate") or "")
    if not label:
        raise ValueError("no selected Capability candidate")
    final_path = str(state.get("final_candidate_path") or "").strip()
    if final_path:
        path = (run_dir / final_path).resolve()
        if not path.is_relative_to(run_dir.resolve()) or not path.is_file():
            raise ValueError("corrected final candidate path is invalid")
        candidate = cap.load_json(path, {})
    else:
        candidate = cap.load_json(run_dir / "candidates" / f"{label}.json", {})
    return cap.normalize_candidate_for_validation(
        candidate, cap.load_json(run_dir / "analysis-input/source-blocks.v1.json", {}),
    )


def _validate_snapshot_freshness(cap: Any, root: Path, run_dir: Path) -> dict[str, Any]:
    index = cap.load_json(run_dir / "analysis-input" / "analysis-index.json", {})
    authority = index.get("authority_inputs")
    if not isinstance(authority, dict) or not authority:
        raise ValueError("Capability analysis input identity is incomplete")
    drift: list[dict[str, Any]] = []
    for rel_path, expected in sorted(authority.items()):
        path = cap.repo_path(root, str(rel_path))
        actual = cap.normalized_file_sha(path) if path.is_file() else None
        raw_actual = cap.file_sha(path) if path.is_file() else None
        if actual != expected and raw_actual != expected:
            drift.append({
                "path": str(rel_path),
                "expected_sha256": expected,
                "actual_sha256": actual,
            })
    run_state = cap.load_json(run_dir / "run.json", {})
    if run_state.get("incumbent_present") is True:
        current_path = root / cap.FORMAL_CAPABILITIES
        expected = run_state.get("incumbent_sha256")
        actual = cap.file_sha(current_path) if current_path.is_file() else None
        if actual != expected:
            drift.append({
                "path": str(cap.FORMAL_CAPABILITIES),
                "expected_sha256": expected,
                "actual_sha256": actual,
                "reason": "incumbent_changed_after_prepare",
            })
    prepared_repo = index.get("repository_identity") or {}
    current_repo = cap._repository_identity(root)
    report = {
        "schema_version": "newrouge.capability-input-freshness.v1",
        "analysis_identity_sha256": index.get("analysis_identity_sha256"),
        "authority_input_drift": drift,
        "prepared_repository_identity": prepared_repo,
        "current_repository_identity": current_repo,
        "repository_revision_changed": (
            prepared_repo.get("revision") is not None
            and current_repo.get("revision") is not None
            and prepared_repo.get("revision") != current_repo.get("revision")
        ),
        "status": "blocked" if drift else "current",
    }
    cap.atomic_json(run_dir / "input-freshness.json", report)
    if drift:
        raise ValueError(
            "Capability apply blocked by input drift: "
            + ",".join(str(row["path"]) for row in drift)
        )
    return report


def preview_alignment_impl(cap: Any, root: Path, *, run_id: str) -> dict[str, Any]:
    run_path, state = cap._load_run(root, run_id)
    run_dir = cap._run_dir(root, run_id)
    started = time.monotonic()
    candidate = cap._selected_candidate(run_dir, state)
    existing = cap.load_json(root / cap.FORMAL_CAPABILITIES, {"capabilities": []})
    result = cap.build_alignment(candidate, existing)
    # Alignment is an LLM-reviewed comparison, not a manual-only gate. The
    # durable HTTP orchestrator supplies the isolated runner and applies its
    # reviewed decisions before the apply stage.
    elapsed = time.monotonic() - started
    budget = cap._budget(state)
    budget["activity_sec"] = float(budget.get("activity_sec") or 0.0) + elapsed
    budget["alignment_activity_sec"] = float(budget.get("alignment_activity_sec") or 0.0) + elapsed
    if (
        float(budget["activity_sec"]) + float(budget.get("activity_reserved_sec") or 0.0)
        > float(budget["total_budget_sec"])
    ):
        state["phase"] = "alignment-blocked"
        state["stop_reason"] = "Capability planning total active-time budget exhausted"
        cap.atomic_json(run_path, state)
        raise ValueError(state["stop_reason"])
    cap.atomic_json(run_dir / "alignment-preview.json", result)
    cap.atomic_json(run_path, state)
    return result


def _try_reuse_persisted_alignment(
    cap: Any,
    run_path: Path,
    run_dir: Path,
    state: dict[str, Any],
    *,
    candidate: dict[str, Any],
    existing: dict[str, Any],
    candidate_sha: str,
    existing_sha: str,
    base_sha: str,
    prompt_sha: str,
    runner_info: dict[str, Any],
) -> dict[str, Any] | None:
    persisted = cap.load_json(run_dir / "alignment-preview.json", {})
    persisted_meta = cap.load_json(run_dir / "alignment.meta.json", {})
    if (
        persisted_meta.get("status") == "completed"
        and persisted_meta.get("candidate_sha256") == candidate_sha
        and persisted_meta.get("existing_sha256") == existing_sha
        and persisted_meta.get("base_sha256") == base_sha
        and persisted_meta.get("prompt_sha256") == prompt_sha
        and persisted_meta.get("runner_contract_model") == runner_info.get("model")
        and persisted_meta.get("alignment_sha256") == cap.canonical_sha(persisted)
    ):
        cap.validate_alignment(candidate, existing, persisted)
        state["phase"] = "aligned"
        state["stop_reason"] = None
        cap.atomic_json(run_path, state)
        return persisted
    return None


def _build_alignment_correction(attempts_dir: Path, workspace: Path, last_error: Exception | None) -> str:
    if last_error is None:
        return ""
    correction = (
        "\n\nALIGNMENT CORRECTION REQUIRED:\n"
        "The previous alignment was rejected. Re-evaluate every decision and return a complete JSON object. "
        "Candidate stable IDs must be globally unique. Historical retain/retire rows must also be globally unique, "
        "and no historical ID may duplicate a candidate stable_id. A split or merge decision must use an existing "
        "stable ID as the surviving anchor and explicitly retire superseded historical identities; it cannot leave "
        "an identity as retain when no candidate maps to it.\n"
        f"Deterministic validation error: {last_error}\n"
    )
    previous_outputs = sorted(attempts_dir.glob("alignment-attempt-*.json"))
    if previous_outputs:
        shutil.copyfile(previous_outputs[-1], workspace / "previous-alignment.json")
        correction += (
            "A parsed copy of the previous alignment is available at "
            "previous-alignment.json. Preserve valid decisions and correct only the rejected "
            "identity or completeness issues before returning the complete override.\n"
        )
    return correction


def _execute_alignment_attempt(
    cap: Any,
    run_path: Path,
    state: dict[str, Any],
    *,
    runner: Path,
    runner_info: dict[str, Any],
    workspace: Path,
    output: Path,
    base: dict[str, Any],
    candidate: dict[str, Any],
    existing: dict[str, Any],
    attempt_record: dict[str, Any],
    attempt_timeout: int,
    request_allowance: int,
) -> tuple[
    dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None,
    dict[str, Any] | None, dict[str, Any], list[str], Exception | None, float,
]:
    receipt: dict[str, Any] | None = None
    override: dict[str, Any] | None = None
    normalized_override: dict[str, Any] | None = None
    alignment: dict[str, Any] | None = None
    normalization: dict[str, Any] = {
        "ignored_unknown_historical_ids": [],
        "admitted_existing_historical_ids": [],
    }
    errors: list[str] = []
    attempt_error: Exception | None = None
    started = time.monotonic()
    try:
        receipt = cap.run_isolated_model(
            runner, workspace=workspace, prompt_path=workspace / "prompt.txt",
            output_path=output, timeout_sec=attempt_timeout,
            model_request_budget=request_allowance if runner_info.get("supports_request_budget") is True else None,
        )
        override = cap.parse_model_json(output)
        normalized_base, normalized_override, normalization = cap.normalize_alignment_override(
            base, override, existing,
        )
        alignment = cap._apply_alignment_override(normalized_base, normalized_override)
        cap.validate_alignment(candidate, existing, alignment)
    except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        errors = [f"alignment_runner_or_output_failure:{exc}"]
        attempt_error = exc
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
    return receipt, override, normalized_override, alignment, normalization, errors, attempt_error, elapsed


def _record_alignment_attempt(
    cap: Any,
    run_path: Path,
    run_dir: Path,
    attempts_dir: Path,
    state: dict[str, Any],
    attempt_record: dict[str, Any],
    *,
    run_id: str,
    attempt_no: int,
    runner_info: dict[str, Any],
    full_prompt: str,
    candidate_sha: str,
    existing_sha: str,
    base_sha: str,
    elapsed: float,
    receipt: dict[str, Any] | None,
    override: dict[str, Any] | None,
    normalized_override: dict[str, Any] | None,
    alignment: dict[str, Any] | None,
    normalization: dict[str, Any],
    output: Path,
    errors: list[str],
    attempt_error: Exception | None,
) -> tuple[dict[str, Any], Exception | None]:
    actual_model = str((receipt or {}).get("model") or "").strip()
    if actual_model.lower() in {"auto", "automatic"}:
        actual_model = ""
    if receipt is not None and not actual_model:
        errors.append("alignment_execution_identity_missing")
    expected_actual_model = str(state.get("actual_model") or "").strip()
    if actual_model and expected_actual_model and actual_model != expected_actual_model:
        errors.append(f"alignment_actual_model_differs:{actual_model}!={expected_actual_model}")
    elif actual_model and not errors:
        state["actual_model"] = actual_model
    if errors and attempt_error is None:
        attempt_error = ValueError(";".join(errors))
    meta = {
        "attempt": attempt_no,
        "model": actual_model,
        "runner_contract_model": runner_info.get("model"),
        "runner": runner_info,
        "prompt_sha256": cap.text_sha(full_prompt),
        "candidate_sha256": candidate_sha,
        "existing_sha256": existing_sha,
        "base_sha256": base_sha,
        "elapsed_active_sec": min(max(0.0, elapsed), float(attempt_record["reserved_active_sec"])),
        "validation_errors": errors,
        "error_type": cap._classify_runner_error(errors),
        "receipt": receipt or {},
        "output_sha256": cap.file_sha(output) if output.is_file() else None,
    }
    attempt_record.update(meta, status="completed" if not errors and alignment is not None else "failed")
    cap.atomic_json(attempts_dir / f"alignment-attempt-{attempt_no}.meta.json", meta)
    if override is not None:
        cap.atomic_json(attempts_dir / f"alignment-attempt-{attempt_no}.json", override)
    elif output.is_file():
        shutil.copyfile(output, attempts_dir / f"alignment-attempt-{attempt_no}.raw.txt")
    if not errors and alignment is not None:
        cap.atomic_json(run_dir / "alignment-normalization.json", {
            "schema_version": "newrouge.capability-alignment-normalization.v1",
            "run_id": run_id,
            "ignored_unknown_historical_ids": normalization["ignored_unknown_historical_ids"],
            "admitted_existing_historical_ids": normalization.get("admitted_existing_historical_ids", []),
            "override_sha256": cap.canonical_sha(override),
            "normalized_override_sha256": cap.canonical_sha(normalized_override),
        })
    elif errors:
        attempt_error = ValueError(";".join(errors))
    cap.atomic_json(run_path, state)
    return meta, attempt_error


def _run_alignment_attempt(
    cap: Any, run_path: Path, run_dir: Path, attempts_dir: Path, state: dict[str, Any],
    attempts: list[dict[str, Any]], *, run_id: str, runner: Path, runner_info: dict[str, Any],
    timeout_sec: int, prompt: str, base: dict[str, Any], candidate: dict[str, Any],
    existing: dict[str, Any], candidate_sha: str, existing_sha: str, base_sha: str,
    last_error: Exception | None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, Exception | None]:
    attempt_no = len(attempts) + 1
    attempt_timeout = cap._remaining_attempt_budget(
        state, label=None, timeout_sec=timeout_sec, runner_info=runner_info,
    )
    workspace = run_dir / "alignment-workspace" / f"attempt-{attempt_no}"
    if workspace.exists():
        shutil.rmtree(workspace)
    workspace.mkdir(parents=True)
    full_prompt = prompt + _build_alignment_correction(attempts_dir, workspace, last_error)
    (workspace / "prompt.txt").write_text(full_prompt, encoding="utf-8", newline="\n")
    output = workspace / "alignment.json"
    attempt_record = cap._begin_attempt(
        run_path, state, attempts, label=None, timeout_sec=attempt_timeout,
        runner_info=runner_info, activity_key="alignment",
        metadata={"request_budget_report_workspace": str(workspace)},
        request_reservation=cap._attempt_request_allowance(state, runner_info, max_requests=1),
    )
    request_allowance = int(attempt_record["reserved_requests"] or 0)
    receipt, override, norm_override, alignment, normalization, errors, attempt_err, elapsed = (
        _execute_alignment_attempt(
            cap, run_path, state, runner=runner, runner_info=runner_info, workspace=workspace,
            output=output, base=base, candidate=candidate, existing=existing,
            attempt_record=attempt_record, attempt_timeout=attempt_timeout, request_allowance=request_allowance,
        )
    )
    meta, err_after = _record_alignment_attempt(
        cap, run_path, run_dir, attempts_dir, state, attempt_record, run_id=run_id,
        attempt_no=attempt_no, runner_info=runner_info, full_prompt=full_prompt,
        candidate_sha=candidate_sha, existing_sha=existing_sha, base_sha=base_sha,
        elapsed=elapsed, receipt=receipt, override=override, normalized_override=norm_override,
        alignment=alignment, normalization=normalization, output=output, errors=errors,
        attempt_error=attempt_err if attempt_err is not None else last_error,
    )
    if not errors and alignment is not None:
        return alignment, meta, None
    return None, None, err_after


def align_with_llm_impl(
    cap: Any, root: Path, *, run_id: str, runner: Path, timeout_sec: int,
) -> dict[str, Any]:
    run_path, state = cap._load_run(root, run_id)
    run_dir = cap._run_dir(root, run_id)
    cap._recover_interrupted_attempts(run_path, state)
    candidate = cap._selected_candidate(run_dir, state)
    existing = cap.load_json(root / cap.FORMAL_CAPABILITIES, {"capabilities": []})
    base = cap.build_alignment(candidate, existing)
    runner_info = cap.inspect_isolated_runner(runner)
    if state.get("runner") != runner_info:
        raise ValueError("alignment must use the same runner identity as candidate generation")
    prompt = (
        cap.ALIGNMENT_PROMPT + "\nBASE_ALIGNMENT=" + json.dumps(base, ensure_ascii=False)
        + "\nCANDIDATE=" + json.dumps(candidate, ensure_ascii=False)
        + "\nEXISTING=" + json.dumps(existing, ensure_ascii=False) + "\n"
    )
    candidate_sha, existing_sha, base_sha, prompt_sha = (
        cap.canonical_sha(candidate), cap.canonical_sha(existing), cap.canonical_sha(base), cap.text_sha(prompt),
    )
    attempts_dir = run_dir / "alignment" / "attempts"
    attempts_dir.mkdir(parents=True, exist_ok=True)
    attempts = state.setdefault("alignment_attempts", [])
    reused = _try_reuse_persisted_alignment(
        cap, run_path, run_dir, state, candidate=candidate, existing=existing,
        candidate_sha=candidate_sha, existing_sha=existing_sha, base_sha=base_sha,
        prompt_sha=prompt_sha, runner_info=runner_info,
    )
    if reused is not None:
        return reused
    max_attempts = 1 + int(cap._budget(state).get("alignment_retry_limit") or 0)
    last_error: Exception | None = None
    final_alignment: dict[str, Any] | None = None
    final_meta: dict[str, Any] | None = None
    for _ in range(max_attempts):
        final_alignment, final_meta, last_error = _run_alignment_attempt(
            cap, run_path, run_dir, attempts_dir, state, attempts, run_id=run_id, runner=runner,
            runner_info=runner_info, timeout_sec=timeout_sec, prompt=prompt, base=base,
            candidate=candidate, existing=existing, candidate_sha=candidate_sha,
            existing_sha=existing_sha, base_sha=base_sha, last_error=last_error,
        )
        if final_alignment is not None:
            break
    if final_alignment is None or final_meta is None:
        state["phase"] = "alignment-blocked"
        state["stop_reason"] = str(last_error or "alignment_attempt_budget_exhausted")
        cap.atomic_json(run_path, state)
        raise ValueError(state["stop_reason"])
    cap.atomic_json(run_dir / "alignment-preview.json", final_alignment)
    final_meta.update(status="completed", alignment_sha256=cap.canonical_sha(final_alignment))
    cap.atomic_json(run_dir / "alignment.meta.json", final_meta)
    state.update(phase="aligned", stop_reason=None)
    cap.atomic_json(run_path, state)
    return final_alignment
