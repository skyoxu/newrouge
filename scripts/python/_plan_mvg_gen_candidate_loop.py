"""Per-candidate generation attempt loop and guarded execution wrapper."""

from __future__ import annotations

import json
import shutil
from copy import deepcopy
from pathlib import Path
from typing import Any

from _plan_mvg_gen_candidate import (
    _handle_terminal_prior_admission,
    _recover_prior_candidate_attempt,
    _reserve_segmented_repair,
    _run_capability_append_candidate,
)
from _plan_mvg_gen_candidate_finalize import (
    _finalize_candidate_admission,
    _validate_segmented_repair_acceptance,
)
from _plan_mvg_runtime import pm


def _execute_candidate_attempt(
    ctx: dict[str, Any],
    *,
    label: str,
    lineage: str,
    attempt: int,
    candidate_root: Path,
    attempt_root: Path,
    prepared: Path,
    candidate_state: dict[str, Any],
    candidate_prompt: str,
    proposal: dict[str, Any] | None,
    admission_runtime: dict[str, Any],
    admission_review_path: Path,
    record: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any] | None]:
    root, state, segmented = ctx["root"], ctx["state"], ctx["segmented"]
    current_proposal = deepcopy(proposal)
    pending_admission_review = None
    invoke = ctx["invoke_for"](candidate_root, attempt_root, candidate_label=label, lineage=lineage)
    if segmented:
        output, execution = pm.invoke_segmented(
            invoke, candidate_root, candidate_state, attempt, candidate_prompt, attempt_root,
            semantics=pm.load_json(prepared / "semantic-requirements.v1.json", {}),
            task_ids=[int(value) for value in state.get("task_scope", [])],
            base_proposal=proposal, planning_scope=state.get("planning_scope"),
            repair_issue=admission_runtime.get("current_issue"),
        )
    else:
        output, execution = invoke(candidate_prompt, attempt)
    parsed = json.loads(output.read_text(encoding="utf-8").strip())
    if not isinstance(parsed, dict):
        raise ValueError("MVG proposal must be an object")
    if not segmented and attempt > 1:
        patch_errors = [] if pm.is_restricted_patch(parsed) else ["restricted_patch_required"]
        patch_errors.extend(pm.validate_restricted_patch_identity(parsed, state))
        if patch_errors:
            raise ValueError("restricted patch invalid: " + ";".join(patch_errors))
        proposal = pm.apply_restricted_patch(proposal or {}, parsed)
    else:
        proposal = parsed
    pm.normalize_proposal_format(proposal)
    pm.normalize_dotnet_selectors(root, proposal)
    if segmented and current_proposal is not None and admission_runtime.get("current_issue"):
        pending_admission_review = _validate_segmented_repair_acceptance(
            ctx, label=label, lineage=lineage, attempt=attempt,
            candidate_root=candidate_root, attempt_root=attempt_root,
            current_proposal=current_proposal, proposal=proposal, admission_runtime=admission_runtime,
        )
    if pending_admission_review is not None:
        pm.atomic_json(admission_review_path, pending_admission_review)
    elif admission_review_path.is_file():
        admission_review_path.unlink()
    validation = pm.validate_proposal(root, state, proposal)
    execution["proposal_sha256"] = pm.canonical_sha(proposal)
    execution["deterministic_validation"] = validation
    record.update(execution, status="completed")
    pm.atomic_json(candidate_root / f"proposal-attempt-{attempt}.json", proposal)
    return proposal, validation, pending_admission_review


def _run_candidate_semantic_gate_step(
    ctx: dict[str, Any],
    *,
    label: str,
    lineage: str,
    attempt: int,
    candidate_root: Path,
    attempt_root: Path,
    proposal: dict[str, Any] | None,
    validation: dict[str, Any],
    admission_review: dict[str, Any] | None,
    admission_review_path: Path,
) -> tuple[dict[str, Any] | None, dict[str, str] | None, str]:
    root, state = ctx["root"], ctx["state"]
    ready_with_gaps = validation.get("planning_status") == "ready_for_validation" and validation.get("unresolved_gap_count", 0) > 0
    if not (
        validation.get("status") == "passed" and not ready_with_gaps and ctx["segmented"]
        and not pm.candidate_admission_errors(root, state, proposal or {})
    ):
        return admission_review, None, "proceed"
    if admission_review is None:
        try:
            admission_review = pm.run_admission_semantic_gate(
                root, state, proposal or {}, candidate_root / "admission-review",
                runner=ctx["runner"], timeout_sec=ctx["timeout_sec"],
                invoke=ctx["invoke_for"](candidate_root, attempt_root, candidate_label=label, lineage=lineage),
                review_key=f"attempt-{attempt}",
                before_invoke=lambda: pm.reserve_candidate_model_invocation(candidate_root, label, lineage),
            )
            pm.atomic_json(admission_review_path, admission_review)
        except pm.MVGReviewAttemptBudgetError as exc:
            return None, {"error_type": getattr(exc, "error_type", "runner_execution_failed"), "error": pm._compact_exception_message(exc)}, "break"
        except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            return None, {"error_type": pm.classify_review_error(exc), "error": pm._compact_exception_message(exc)}, "break"
    if not pm.candidate_admission_errors(root, state, proposal or {}, admission_review):
        return admission_review, None, "break"
    return admission_review, None, "proceed"


def _run_candidate_loop_step(
    ctx: dict[str, Any], *, label: str, lineage: str, attempt: int,
    candidate_root: Path, prepared: Path, candidate_state: dict[str, Any],
    candidate_prompt: str, proposal: dict[str, Any] | None, validation: dict[str, Any],
    records: list[dict[str, Any]], admission_runtime: dict[str, Any],
    admission_review_path: Path, checkpoint_issues: Any,
) -> tuple[dict[str, Any] | None, dict[str, Any], dict[str, Any] | None, dict[str, str] | None, str]:
    run_path, state, segmented = ctx["run_path"], ctx["state"], ctx["segmented"]
    attempt_root = candidate_root / "model-workspace" / f"attempt-{attempt}"
    attempt_root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(prepared, attempt_root / "analysis-input")
    if proposal is not None:
        pm.atomic_json(attempt_root / "proposal.json", proposal)
        pm.atomic_json(candidate_root / "admission-review" / "proposal.json", proposal)
    record: dict[str, Any] = {"candidate": label, "attempt": attempt, "status": "running", "backend": ctx["llm_backend"]}
    records.append(record)
    with ctx["state_lock"]:
        state["candidate_attempts"][label] = {"attempts": records}
        state["generation_attempts"] = [
            {"candidate": n, "attempt_count": len((state["candidate_attempts"].get(n) or {}).get("attempts", [])),
             "status": (state["candidate_attempts"].get(n) or {}).get("status", "pending")}
            for n in pm.MVG_CANDIDATE_LABELS if n in state["candidate_attempts"]
        ]
        pm.atomic_json(run_path, state)
    current_proposal = deepcopy(proposal)
    admission_review: dict[str, Any] | None = None
    admission_execution_error: dict[str, str] | None = None
    try:
        proposal, validation, admission_review = _execute_candidate_attempt(
            ctx, label=label, lineage=lineage, attempt=attempt,
            candidate_root=candidate_root, attempt_root=attempt_root, prepared=prepared,
            candidate_state=candidate_state, candidate_prompt=candidate_prompt, proposal=proposal,
            admission_runtime=admission_runtime, admission_review_path=admission_review_path, record=record,
        )
    except (RuntimeError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as exc:
        if segmented:
            pm.discard_candidate_routing_pending(candidate_root)
        if segmented and isinstance(exc, pm.MVGSegmentRoutingError) and exc.issues:
            record.update(status="repairable-failure", error=pm._compact_exception_message(exc), error_type=pm.classify_review_error(exc))
            validation = {"status": "blocked", "errors": [str(exc)]}
            with ctx["state_lock"]:
                state["candidate_attempts"][label] = {"attempts": records}
                pm.atomic_json(run_path, state)
            if current_proposal is not None:
                proposal = current_proposal
                pm.atomic_json(candidate_root / "admission-review" / "proposal.json", current_proposal)
                pm.atomic_json(candidate_root / f"proposal-attempt-{attempt}-acceptance.json", {
                    "status": "rejected", "base_sha256": pm.canonical_sha(current_proposal), "errors": [str(exc)],
                })
            status = checkpoint_issues(admission_runtime.get("issues") or [] if admission_runtime.get("current_issue") else exc.issues, attempt)
            return proposal, validation, None, None, "break" if status == "retired" else "continue"
        record.update(status="execution-failed", error=pm._compact_exception_message(exc), error_type=pm.classify_review_error(exc))
        validation = {"status": "blocked", "errors": [str(exc)]}
        state["phase"] = "generation-execution-blocked"
        if segmented:
            admission_execution_error = {"error_type": pm.classify_review_error(exc), "error": pm._compact_exception_message(exc)}
    with ctx["state_lock"]:
        if admission_execution_error:
            state["admission_events"].append({
                "candidate": label, "lineage": lineage, "attempt": attempt,
                "event": "admission-execution-failed", "error": admission_execution_error,
            })
        pm.atomic_json(run_path, state)
    if admission_execution_error:
        return proposal, validation, admission_review, admission_execution_error, "break"
    admission_review, admission_execution_error, flow_ctl = _run_candidate_semantic_gate_step(
        ctx, label=label, lineage=lineage, attempt=attempt, candidate_root=candidate_root,
        attempt_root=attempt_root, proposal=proposal, validation=validation,
        admission_review=admission_review, admission_review_path=admission_review_path,
    )
    return proposal, validation, admission_review, admission_execution_error, flow_ctl


def _prepare_candidate_workspace(
    ctx: dict[str, Any],
    label: str,
    prior_admission: dict[str, Any],
) -> tuple[str, Path, Path, dict[str, Any]]:
    lineage = str(prior_admission.get("lineage") or f"{label}-r1")
    candidate_root = ctx["workspace_base"] / (label if lineage == f"{label}-r1" else f"{label}--{lineage}")
    candidate_root.mkdir(parents=True, exist_ok=True)
    pm.discard_candidate_routing_pending(candidate_root)
    prepared = candidate_root / "analysis-input"
    if prepared.exists():
        pm._validate_input_freshness(ctx["root"], candidate_root, ctx["state"])
    else:
        shutil.copytree(ctx["run_dir"] / "analysis-input", prepared)
    for name in ("coverage-skeleton.json", "entrypoint-skeleton.json"):
        if (prepared / name).is_file():
            shutil.copyfile(prepared / name, candidate_root / name)
    return lineage, candidate_root, prepared, deepcopy(ctx["state"])


def _checkpoint_candidate_issues(
    ctx: dict[str, Any],
    *,
    label: str,
    lineage: str,
    candidate_root: Path,
    admission_runtime: dict[str, Any],
    issues: list[dict[str, str]],
    attempt_no: int,
) -> tuple[dict[str, Any], str | None]:
    for key, used in pm.load_json(candidate_root / "issue-repair-counts.json", {}).items():
        admission_runtime.setdefault("issue_attempts", {})[key] = max(
            int(used), int(admission_runtime.get("issue_attempts", {}).get(key, 0)),
        )
    prev = admission_runtime.get("issues") or []
    prev_id = pm.admission_issue_id(str(prev[0].get("code") or "issue"), str(prev[0].get("path") or "")) if prev and isinstance(prev[0], dict) else ""
    curr_ids = {pm.admission_issue_id(str(i.get("code") or "issue"), str(i.get("path") or "")) for i in issues if isinstance(i, dict)}
    updated = pm.advance_admission_state(
        admission_runtime, issues, repaired=bool(prev and prev_id not in curr_ids), count_repair=False,
    )
    with ctx["state_lock"]:
        ctx["state"]["candidate_admissions"][label] = dict(updated)
        ctx["state"]["admission_events"].append({
            "candidate": label, "lineage": lineage, "attempt": attempt_no,
            "event": "admission-issue", "issue": updated.get("current_issue") or issues[0],
            "issue_attempts": dict(updated.get("issue_attempts") or {}), "status": updated.get("status"),
        })
        pm.atomic_json(ctx["run_path"], ctx["state"])
    new_prompt = pm.admission_repair_prompt(pm.PROMPT, ctx["strict_contract"], updated) if updated.get("status") != "retired" else None
    return updated, new_prompt


def _generate_candidate(ctx: dict[str, Any], label: str) -> dict[str, Any]:
    root, state = ctx["root"], ctx["state"]
    prior_admission = state.get("candidate_admissions", {}).get(label) or {}
    prior_admission = pm.restore_admission_checkpoint(
        prior_admission, state.get("admission_events") or [],
        candidate=label, lineage=str(prior_admission.get("lineage") or f"{label}-r1"),
    )
    terminal = _handle_terminal_prior_admission(ctx, label, prior_admission)
    if terminal is not None:
        return terminal
    lineage, candidate_root, prepared, candidate_state = _prepare_candidate_workspace(ctx, label, prior_admission)
    if ctx["segmented"] and not ctx["legacy_segmented_run"]:
        return _run_capability_append_candidate(ctx, label, lineage, candidate_root, candidate_state)
    records = list((state.get("candidate_attempts", {}).get(label) or {}).get("attempts", []))
    proposal, validation, candidate_prompt = None, {"status": "blocked", "errors": ["model_not_run"]}, ctx["prompt"]
    admission_runtime: dict[str, Any] = {
        "candidate": label, "lineage": lineage, "status": "admitting",
        "issues": list(prior_admission.get("issues") or []),
        "issue_attempts": dict(prior_admission.get("issue_attempts") or {}),
    }
    if admission_runtime["issues"]:
        admission_runtime["current_issue"] = admission_runtime["issues"][0]
        candidate_prompt = pm.admission_repair_prompt(ctx["prompt"], ctx["strict_contract"], admission_runtime)
    admission_execution_error, admission_review_path = None, candidate_root / "admission-review.json"
    admission_review = pm.load_json(admission_review_path, None) if admission_review_path.is_file() else None
    admission_issues: list[dict[str, str]] = [{"code": "proposal_missing", "path": "proposal"}]

    def checkpoint_issues(issues: list[dict[str, str]], attempt_no: int) -> str:
        nonlocal admission_runtime, candidate_prompt
        admission_runtime, updated_prompt = _checkpoint_candidate_issues(
            ctx, label=label, lineage=lineage, candidate_root=candidate_root,
            admission_runtime=admission_runtime, issues=issues, attempt_no=attempt_no,
        )
        if updated_prompt is not None:
            candidate_prompt = updated_prompt
        return str(admission_runtime.get("status") or "")

    last_attempt = 0
    # Legacy single-proposal path (`for attempt in (1, 2, 3)` / `correction_prompt(errors)`).
    for attempt in pm.candidate_resume_attempt_numbers(len(records), segmented=ctx["segmented"]):
        last_attempt = attempt
        if attempt <= len(records):
            proposal, validation, admission_review, admission_execution_error, done = _recover_prior_candidate_attempt(
                ctx, label=label, lineage=lineage, attempt=attempt, prior=records[attempt - 1],
                candidate_root=candidate_root, admission_review_path=admission_review_path,
                proposal=proposal, validation=validation, admission_review=admission_review, checkpoint_issues=checkpoint_issues,
            )
            if done:
                break
            continue
        if not _reserve_segmented_repair(
            ctx, label=label, lineage=lineage, attempt=attempt, candidate_root=candidate_root, admission_runtime=admission_runtime,
        ):
            break
        proposal, validation, admission_review, admission_execution_error, flow_ctl = _run_candidate_loop_step(
            ctx, label=label, lineage=lineage, attempt=attempt, candidate_root=candidate_root,
            prepared=prepared, candidate_state=candidate_state, candidate_prompt=candidate_prompt,
            proposal=proposal, validation=validation, records=records,
            admission_runtime=admission_runtime, admission_review_path=admission_review_path, checkpoint_issues=checkpoint_issues,
        )
        if flow_ctl == "break":
            break
        if flow_ctl == "continue":
            continue
        admission_issues = pm.candidate_admission_errors(root, state, proposal or {}, admission_review) if proposal else [{"code": "proposal_missing", "path": "proposal"}]
        if not admission_issues:
            break
        if not ctx["segmented"]:
            candidate_prompt = pm.admission_repair_prompt(pm.PROMPT, ctx["strict_contract"], {"issues": admission_issues, "current_issue": admission_issues[0]})
            continue
        if checkpoint_issues(admission_issues, attempt) == "retired":
            break
    return _finalize_candidate_admission(
        ctx, label=label, lineage=lineage, last_attempt=last_attempt, candidate_root=candidate_root,
        admission_review_path=admission_review_path, proposal=proposal, validation=validation,
        records=records, admission_runtime=admission_runtime,
        admission_execution_error=admission_execution_error, admission_issues=admission_issues,
    )


def _generate_candidate_guarded(ctx: dict[str, Any], label: str) -> dict[str, Any]:
    try:
        return _generate_candidate(ctx, label)
    except Exception as exc:
        failure = {"error_type": pm.classify_review_error(exc), "error": pm._compact_exception_message(exc)}
        state = ctx["state"]
        with ctx["state_lock"]:
            admission = dict(state.get("candidate_admissions", {}).get(label) or {})
            admission.update(candidate=label, status="execution-failed", execution_error=failure)
            if ctx["segmented"] and not ctx["legacy_segmented_run"]:
                admission["append_terminal"] = True
            state.setdefault("candidate_admissions", {})[label] = admission
            state.setdefault("candidate_attempts", {})[label] = {
                "status": "execution-failed", "admission_status": "execution-failed", "admission_error": failure,
            }
            state.setdefault("admission_events", []).append({
                "candidate": label, "lineage": admission.get("lineage"),
                "event": "admission-execution-failed", "error": failure,
            })
            pm.atomic_json(ctx["run_path"], state)
        return {
            "label": label, "valid": False, "admitted": False, "proposal": None,
            "summary": {"status": "execution-failed", "admission_status": "execution-failed", "admission_error": failure},
        }


EXPORTS = ()
