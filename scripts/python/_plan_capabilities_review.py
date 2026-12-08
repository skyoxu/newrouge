#!/usr/bin/env python3
"""Independent anonymous review stage helpers for Capability planning."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any


def _validate_candidates_for_review(cap: Any, run_dir: Path, state: dict[str, Any]) -> None:
    labels = [
        f"candidate-{index}" for index in range(1, 4)
        if isinstance(cap._candidate_record(state, f"candidate-{index}").get("final_meta"), dict)
        and not cap._candidate_record(state, f"candidate-{index}").get("final_meta", {}).get("validation_errors")
    ]
    if len(labels) < 2:
        raise ValueError("at least two structurally valid candidates are required before review")
    for label in labels:
        record = cap._candidate_record(state, label)
        meta = record.get("final_meta")
        if not isinstance(meta, dict) or meta.get("validation_errors"):
            raise ValueError("all three candidates must be structurally valid before review")
        candidate_path = run_dir / "candidates" / f"{label}.json"
        if not candidate_path.is_file():
            raise ValueError(f"missing candidate: {label}")
        if cap.file_sha(candidate_path) != meta.get("output_sha256"):
            raise ValueError(f"candidate execution identity changed:{label}")


def _restore_completed_review(
    cap: Any,
    run_dir: Path,
    state: dict[str, Any],
    attempts: list[dict[str, Any]],
    anonymous: dict[str, str],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None, bool]:
    from _planning_review_publication import completed_output
    restored = completed_output(
        attempts,
        run_dir / "isolated-workspaces/review" / f"attempt-{len(attempts)}" / "review.json",
    )
    if not restored:
        return None, None, None, False
    record, final_result = restored
    final_meta = cap.load_json(run_dir / "review/attempts" / f"review-attempt-{len(attempts)}.meta.json", {})
    if (
        not final_meta
        or final_meta.get("validation_errors") != []
        or any(record.get(key) != value for key, value in final_meta.items())
        or cap.validate_review_report(final_result, run_dir, allow_incumbent=state.get("incumbent_present") is True)
    ):
        raise ValueError("Completed Capability review metadata identity changed or result invalid")
    corrected_candidate = None
    if final_result.get("status") == "selected":
        corrected_candidate = cap.apply_review_corrections(
            cap.load_json(run_dir / "candidates" / f"{anonymous[str(final_result['selected'])]}.json", {}),
            final_result.get("corrections", []),
        )
        ledger = cap.load_json(run_dir / "analysis-input/source-blocks.v1.json", {})
        semantics = cap.load_json(run_dir / "analysis-input/semantic-requirements.v1.json", {})
        corrected_candidate = cap.normalize_candidate_for_validation(corrected_candidate, ledger)
        errors = cap.validate_candidate(
            corrected_candidate, ledger, semantics, state["analysis_identity_sha256"],
        )
        if errors:
            raise ValueError("Completed Capability review correction invalid: " + ";".join(errors))
    return final_result, final_meta, corrected_candidate, True


def _prepare_review_workspace(
    cap: Any, run_dir: Path, attempt_no: int, anonymous: dict[str, str], review_prompt: str,
) -> tuple[Path, Path, Path]:
    workspace = run_dir / "isolated-workspaces" / "review" / f"attempt-{attempt_no}"
    if workspace.exists():
        shutil.rmtree(workspace)
    workspace.mkdir(parents=True)
    cap._copy_analysis(run_dir, workspace)
    (workspace / "candidates").mkdir()
    for alias, label in anonymous.items():
        shutil.copyfile(
            run_dir / "candidates" / f"{label}.json",
            workspace / "candidates" / f"{alias}.json",
        )
    prompt_path = workspace / "prompt.txt"
    prompt_path.write_text(review_prompt, encoding="utf-8", newline="\n")
    return workspace, prompt_path, workspace / "review.json"


def _execute_review_attempt(
    cap: Any,
    run_path: Path,
    run_dir: Path,
    state: dict[str, Any],
    *,
    runner: Path,
    runner_info: dict[str, Any],
    workspace: Path,
    prompt_path: Path,
    output: Path,
    anonymous: dict[str, str],
    attempt_record: dict[str, Any],
    attempt_timeout: int,
    request_allowance: int | None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None, list[str], float]:
    receipt: dict[str, Any] | None = None
    result: dict[str, Any] | None = None
    corrected_candidate: dict[str, Any] | None = None
    errors: list[str] = []
    started = time.monotonic()
    try:
        receipt = cap.run_isolated_model(
            runner,
            workspace=workspace,
            prompt_path=prompt_path,
            output_path=output,
            timeout_sec=attempt_timeout,
            model_request_budget=(
                request_allowance if runner_info.get("supports_request_budget") is True else None
            ),
        )
        result = cap.parse_model_json(output)
        errors.extend(
            cap.validate_review_report(result, run_dir, allow_incumbent=state.get("incumbent_present") is True)
        )
        if not errors and result.get("status") == "selected":
            source_label = anonymous[str(result["selected"])]
            source_candidate = cap.load_json(run_dir / "candidates" / f"{source_label}.json", {})
            corrected_candidate = cap.apply_review_corrections(source_candidate, result.get("corrections", []))
            ledger = cap.load_json(run_dir / "analysis-input/source-blocks.v1.json", {})
            semantics = cap.load_json(run_dir / "analysis-input/semantic-requirements.v1.json", {})
            corrected_candidate = cap.normalize_candidate_for_validation(corrected_candidate, ledger)
            correction_errors = cap.validate_candidate(
                corrected_candidate, ledger, semantics, str(state["analysis_identity_sha256"]),
            )
            if correction_errors:
                errors.extend(f"corrected_candidate:{value}" for value in correction_errors)
    except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        errors = [f"review_runner_or_output_failure:{exc}"]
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
    return receipt, result, corrected_candidate, errors, elapsed


def _record_review_attempt(
    cap: Any,
    run_path: Path,
    run_dir: Path,
    state: dict[str, Any],
    attempt_record: dict[str, Any],
    *,
    attempt_no: int,
    runner_info: dict[str, Any],
    review_prompt: str,
    candidate_hashes: dict[str, str],
    anonymous: dict[str, str],
    elapsed: float,
    receipt: dict[str, Any] | None,
    result: dict[str, Any] | None,
    output: Path,
    errors: list[str],
) -> dict[str, Any]:
    actual_model = str((receipt or {}).get("model") or "").strip()
    if (
        (receipt is not None and not actual_model)
        or (receipt is not None and actual_model.lower() in {"auto", "automatic"})
        or (receipt is not None and (receipt or {}).get("model_tools") != [])
    ):
        errors.append("review_execution_identity_missing")
    if actual_model and actual_model != state.get("actual_model"):
        errors.append("review_actual_model_differs_from_candidates")
    meta = {
        "attempt": attempt_no,
        "model": actual_model,
        "runner_contract_model": runner_info.get("model"),
        "runner": runner_info,
        "prompt_sha256": cap.text_sha(review_prompt),
        "analysis_identity_sha256": state["analysis_identity_sha256"],
        "elapsed_active_sec": elapsed,
        "validation_errors": errors,
        "error_type": cap._classify_runner_error(errors),
        "receipt": receipt or {},
        "output_sha256": cap.file_sha(output) if output.is_file() else None,
        "candidate_sha256": candidate_hashes,
        "anonymous_mapping_sha256": cap.canonical_sha(anonymous),
    }
    attempt_record.update(meta, status="completed" if not errors else "failed")
    cap.atomic_json(run_dir / "review" / "attempts" / f"review-attempt-{attempt_no}.meta.json", meta)
    if result is not None:
        cap.atomic_json(run_dir / "review" / "attempts" / f"review-attempt-{attempt_no}.json", result)
    cap.atomic_json(run_path, state)
    return meta


def _publish_review_result(
    cap: Any,
    run_path: Path,
    run_dir: Path,
    state: dict[str, Any],
    *,
    run_id: str,
    seed_hex: str,
    anonymous: dict[str, str],
    publication: Path,
    publication_identity: dict[str, Any],
    final_result: dict[str, Any],
    final_meta: dict[str, Any],
    corrected_candidate: dict[str, Any] | None,
    was_restored: bool,
) -> dict[str, Any]:
    from _planning_review_publication import prepare_publication, resume_publication, serialized_sha
    review_dir = run_dir / "review"
    review_dir.mkdir(parents=True, exist_ok=True)
    final_meta["output_sha256"] = serialized_sha(final_result)
    payloads = {
        "anonymous-map.json": {"seed_sha256": "sha256:" + seed_hex, "mapping": anonymous},
        "review.json": final_result,
        "review.meta.json": final_meta,
    }
    selected = final_result.get("selected")
    selected_label = anonymous.get(str(selected)) if selected is not None else None
    final_candidate_path = None
    if final_result.get("status") == "selected":
        if corrected_candidate is None:
            raise ValueError("selected review did not materialize a final candidate")
        if final_result.get("corrections"):
            payloads["corrected-candidate.json"] = corrected_candidate
            final_candidate_path = "review/corrected-candidate.json"
    prepare_publication(publication, publication_identity, payloads, cap.atomic_json)
    resume_publication(publication, publication_identity, cap.atomic_json)
    cap._read_valid_review(run_dir, state)
    state["phase"] = "reviewed"
    state["selected_candidate"] = selected_label
    state["final_candidate_path"] = final_candidate_path
    state["review_status"] = final_result.get("status")
    state["stop_reason"] = "no_valid_winner" if final_result.get("status") == "no_valid_winner" else None
    cap.atomic_json(run_path, state)
    return {
        "run_id": run_id,
        "status": final_result.get("status"),
        "selected_candidate": selected_label,
        "corrected": bool(final_result.get("corrections")),
        "reused": bool(was_restored),
        "budget": state["budget"],
    }


def _try_reuse_persisted_review(
    cap: Any, run_path: Path, run_dir: Path, state: dict[str, Any], run_id: str,
) -> dict[str, Any] | None:
    if not any((run_dir / "review" / name).is_file() for name in ("review.json", "review.meta.json")):
        return None
    result, selected = cap._read_valid_review(run_dir, state)
    state.update(
        review_status=result["status"],
        selected_candidate=selected,
        final_candidate_path="review/corrected-candidate.json" if result.get("corrections") else None,
    )
    if state.get("phase") != "applied":
        state["phase"] = "reviewed"
    cap.atomic_json(run_path, state)
    return {
        "run_id": run_id, "status": result["status"], "selected_candidate": selected,
        "corrected": bool(result.get("corrections")), "reused": True, "budget": state["budget"],
    }


def review_impl(
    cap: Any, root: Path, *, run_id: str, runner: Path, timeout_sec: int,
) -> dict[str, Any]:
    run_path, state = cap._load_run(root, run_id)
    cap._recover_interrupted_attempts(run_path, state)
    run_dir = run_path.parent
    _validate_candidates_for_review(cap, run_dir, state)
    runner_info = cap.inspect_isolated_runner(runner)
    if state.get("runner") != runner_info:
        raise ValueError("review must use the same runner identity as candidate generation")
    seed_hex, anonymous = cap._anonymous_candidates(state)
    candidate_hashes = {label: cap.file_sha(run_dir / "candidates" / f"{label}.json") for label in anonymous.values()}
    review_prompt = cap._review_prompt(state)
    from _planning_review_publication import resume_publication
    publication = run_dir / "review/publication.json"
    publication_identity = {
        "analysis_identity_sha256": state["analysis_identity_sha256"],
        "candidate_sha256": candidate_hashes,
        "prompt_sha256": cap.text_sha(review_prompt),
        "runner": runner_info,
    }
    resume_publication(publication, publication_identity, cap.atomic_json)
    reused = _try_reuse_persisted_review(cap, run_path, run_dir, state, run_id)
    if reused is not None:
        return reused
    attempts = state.setdefault("review_attempts", [])
    max_attempts = 1 + int(cap._budget(state).get("review_retry_limit") or 0)
    if state.get("phase") == "review-blocked" and attempts:
        max_attempts = len(attempts) + 1
    final_result, final_meta, corrected_candidate, was_restored = _restore_completed_review(
        cap, run_dir, state, attempts, anonymous,
    )
    last_error = ""
    while len(attempts) < max_attempts and final_result is None:
        attempt_no = len(attempts) + 1
        attempt_timeout = cap._remaining_attempt_budget(
            state, label=None, timeout_sec=timeout_sec, runner_info=runner_info,
        )
        workspace, prompt_path, output = _prepare_review_workspace(cap, run_dir, attempt_no, anonymous, review_prompt)
        cap._preflight_model_input(
            run_path, state, runner=runner, runner_info=runner_info,
            workspace=workspace, prompt_path=prompt_path, output=output, stage="review",
        )
        request_allowance = cap._attempt_request_allowance(state, runner_info)
        attempt_record = cap._begin_attempt(
            run_path, state, attempts, label=None, timeout_sec=attempt_timeout, runner_info=runner_info,
            metadata={"request_budget_report_workspace": str(workspace)}, request_reservation=request_allowance,
        )
        receipt, result, attempt_corrected, errors, elapsed = _execute_review_attempt(
            cap, run_path, run_dir, state, runner=runner, runner_info=runner_info,
            workspace=workspace, prompt_path=prompt_path, output=output, anonymous=anonymous,
            attempt_record=attempt_record, attempt_timeout=attempt_timeout, request_allowance=request_allowance,
        )
        if attempt_corrected is not None:
            corrected_candidate = attempt_corrected
        meta = _record_review_attempt(
            cap, run_path, run_dir, state, attempt_record, attempt_no=attempt_no,
            runner_info=runner_info, review_prompt=review_prompt, candidate_hashes=candidate_hashes,
            anonymous=anonymous, elapsed=elapsed, receipt=receipt, result=result, output=output, errors=errors,
        )
        if not errors and result is not None:
            final_result, final_meta = result, meta
        else:
            last_error = ";".join(errors)
    if final_result is None or final_meta is None:
        state.update(phase="review-blocked", stop_reason=last_error or "review_attempt_budget_exhausted")
        cap.atomic_json(run_path, state)
        raise ValueError(state["stop_reason"])
    return _publish_review_result(
        cap, run_path, run_dir, state, run_id=run_id, seed_hex=seed_hex, anonymous=anonymous,
        publication=publication, publication_identity=publication_identity, final_result=final_result,
        final_meta=final_meta, corrected_candidate=corrected_candidate, was_restored=was_restored,
    )
