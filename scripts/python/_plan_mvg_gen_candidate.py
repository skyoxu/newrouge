"""Candidate admission reuse, capability-append runner, recovery, and repair reservation helpers."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _reuse_admitted_candidate(
    ctx: dict[str, Any],
    label: str,
    prior_admission: dict[str, Any],
) -> dict[str, Any]:
    root, run_dir, run_path, state = ctx["root"], ctx["run_dir"], ctx["run_path"], ctx["state"]
    state["candidate_admissions"][label] = prior_admission
    admitted_proposal_path = review_path = execution_path = None
    try:
        admitted_proposal_path, review_path, execution_path = pm._bound_admission_artifacts(root, run_dir, prior_admission)
    except (OSError, ValueError):
        pass
    if (
        admitted_proposal_path is not None and admitted_proposal_path.is_file()
        and review_path is not None and review_path.is_file()
        and execution_path is not None and execution_path.is_file()
    ):
        try:
            admitted_proposal = pm.load_json(admitted_proposal_path, {})
            admitted_validation = pm.validate_proposal(root, state, admitted_proposal)
            admitted_review = pm.load_json(review_path, {})
            admitted_execution = pm.load_json(execution_path, {})
            from _mvg_planning_review import review_execution_errors
            admitted_errors = pm.candidate_admission_errors(root, state, admitted_proposal, admitted_review)
            admitted_errors.extend(review_execution_errors(state, admitted_proposal, admitted_execution, admitted_review))
            expected_sha = str(prior_admission.get("proposal_sha256") or "")
            expected_proof_sha = str(prior_admission.get("proof_sha256") or "")
            expected_execution_sha = str(prior_admission.get("execution_sha256") or "")
            if not expected_sha or expected_sha != pm.file_sha(admitted_proposal_path):
                admitted_errors.append({"code": "admitted_proposal_hash_drift", "path": "proposal"})
            if (
                not expected_proof_sha or pm.file_sha(review_path) != expected_proof_sha
                or not expected_execution_sha or pm.file_sha(execution_path) != expected_execution_sha
            ):
                admitted_errors.append({"code": "admission_proof_hash_missing_or_drift", "path": "admission-review"})
            if (
                admitted_validation.get("status") == "passed"
                and admitted_validation.get("formal_applicable") is True
                and not admitted_errors
            ):
                summary = dict(state.get("candidate_attempts", {}).get(label) or {})
                summary.update(
                    status="valid", admission_status="admitted",
                    proposal_sha256=pm.file_sha(admitted_proposal_path),
                    validation=admitted_validation, lineage=prior_admission.get("lineage"),
                )
                with ctx["state_lock"]:
                    state["candidate_attempts"][label] = summary
                    pm.atomic_json(run_path, state)
                return {"label": label, "valid": True, "admitted": True, "proposal": admitted_proposal, "summary": summary}
            integrity_error = ";".join(str(r.get("code") or "invalid") for r in admitted_errors[:6]) or "admitted proposal failed formal validation"
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            integrity_error = f"admitted artifact unreadable: {exc}"
    else:
        integrity_error = "admission proof or admitted proposal is missing"
    failed_admission = dict(prior_admission)
    failed_admission.update(status="execution-failed", integrity_error=integrity_error)
    summary = dict(state.get("candidate_attempts", {}).get(label) or {})
    summary.update(
        status="execution-failed", admission_status="execution-failed",
        admission_error={"error_type": "admission_artifact_integrity_failure", "error": integrity_error},
    )
    with ctx["state_lock"]:
        state["candidate_admissions"][label] = failed_admission
        state["candidate_attempts"][label] = summary
        pm.atomic_json(run_path, state)
    return {"label": label, "valid": False, "admitted": False, "proposal": None, "summary": summary}


def _handle_terminal_prior_admission(
    ctx: dict[str, Any],
    label: str,
    prior_admission: dict[str, Any],
) -> dict[str, Any] | None:
    status = prior_admission.get("status")
    if status == "admitted":
        return _reuse_admitted_candidate(ctx, label, prior_admission)
    state, run_path = ctx["state"], ctx["run_path"]
    if status == "execution-failed":
        summary = dict(state.get("candidate_attempts", {}).get(label) or {})
        summary.update(
            status="execution-failed", admission_status="execution-failed",
            admission_error=prior_admission.get("execution_error") or {},
        )
        state["candidate_admissions"][label] = prior_admission
        state["candidate_attempts"][label] = summary
        with ctx["state_lock"]:
            pm.atomic_json(run_path, state)
        return {"label": label, "valid": False, "admitted": False, "proposal": None, "summary": summary}
    if status == "retired":
        state["candidate_admissions"][label] = prior_admission
        summary = dict(state.get("candidate_attempts", {}).get(label) or {})
        summary.update(
            status="failed", admission_status="retired",
            lineage=prior_admission.get("lineage"),
            admission_issues=prior_admission.get("issues") or [],
        )
        state["candidate_attempts"][label] = summary
        with ctx["state_lock"]:
            pm.atomic_json(run_path, state)
        return {"label": label, "valid": False, "admitted": False, "proposal": None, "summary": summary}
    return None


def _run_capability_append_candidate(
    ctx: dict[str, Any],
    label: str,
    lineage: str,
    candidate_root: Path,
    candidate_state: dict[str, Any],
) -> dict[str, Any]:
    from _mvg_capability_generation import generate_append

    root, run_dir, run_path, state = ctx["root"], ctx["run_dir"], ctx["run_path"], ctx["state"]

    def append_checkpoint(ledger: dict[str, Any]) -> None:
        progress = {k: deepcopy(ledger.get(k)) for k in ("order", "completed", "status", "total_invocations", "errors")}
        current = ledger.get("current") or {}
        progress["current"] = {k: deepcopy(current.get(k)) for k in ("capability_id", "context", "issue", "issue_attempts")}
        with ctx["state_lock"]:
            state["candidate_attempts"][label] = {
                "status": "running", "lineage": lineage, "capability_append": progress,
                "attempt_count": ledger.get("total_invocations", 0), "attempts": [],
            }
            state["generation_attempts"] = [
                {
                    "candidate": name,
                    "attempt_count": (state["candidate_attempts"].get(name) or {}).get("attempt_count", 0),
                    "status": (state["candidate_attempts"].get(name) or {}).get("status", "pending"),
                }
                for name in pm.MVG_CANDIDATE_LABELS
            ]
            pm.atomic_json(run_path, state)

    append_result = generate_append(
        root, candidate_state, candidate_root,
        invoke_factory=lambda workspace: ctx["invoke_for"](candidate_root, workspace, candidate_label=label, lineage=lineage),
        before_call=lambda phase: None,
        checkpoint=append_checkpoint,
    )
    if append_result.get("status") == "admitted":
        proposal = append_result["accepted"]
        validation = pm.validate_proposal(root, state, proposal)
        pm.atomic_json(candidate_root / "proposal.json", proposal)
        admission = {
            "candidate": label, "lineage": lineage, "status": "admitted",
            "issues": [], "issue_attempts": {},
            "attempt_count": append_result.get("total_invocations", 0),
            "workspace": candidate_root.relative_to(run_dir).as_posix(),
            "proposal_sha256": pm.file_sha(candidate_root / "proposal.json"),
            "append_ledger": (candidate_root / "capability-append/append-ledger.json").relative_to(root).as_posix(),
            "review_path": (candidate_root / "admission-review.json").relative_to(root).as_posix(),
            "review_execution_path": (candidate_root / "admission-execution.json").relative_to(root).as_posix(),
            "proof_sha256": pm.file_sha(candidate_root / "admission-review.json"),
            "execution_sha256": pm.file_sha(candidate_root / "admission-execution.json"),
        }
        with ctx["state_lock"]:
            state["candidate_admissions"][label] = admission
            state["candidate_attempts"][label] = {
                "status": "valid", "admission_status": "admitted", "validation": validation,
                "attempt_count": append_result.get("total_invocations", 0),
                "lineage": lineage, "proposal_sha256": admission["proposal_sha256"],
                "capability_append": {k: deepcopy(append_result.get(k)) for k in ("order", "completed", "status", "total_invocations", "errors")},
            }
            pm.atomic_json(run_path, state)
        return {"label": label, "valid": True, "admitted": True, "proposal": proposal, "summary": state["candidate_attempts"][label]}
    failure = append_result.get("errors") or [{"code": "capability_append_not_admitted"}]
    admission = {
        "candidate": label, "lineage": lineage,
        "status": "retired" if append_result.get("status") == "retired" else "execution-failed",
        "issues": failure, "attempt_count": append_result.get("total_invocations", 0),
        "append_terminal": True,
        "workspace": candidate_root.relative_to(run_dir).as_posix(),
        "execution_error": {"error_type": str(failure[0].get("code") if isinstance(failure[0], dict) else failure[0])},
    }
    with ctx["state_lock"]:
        state["candidate_admissions"][label] = admission
        state["candidate_attempts"][label] = {
            "status": "failed", "admission_status": admission["status"],
            "attempt_count": append_result.get("total_invocations", 0), "lineage": lineage,
            "capability_append": {k: deepcopy(append_result.get(k)) for k in ("order", "completed", "status", "total_invocations", "errors")},
        }
        pm.atomic_json(run_path, state)
    return {"label": label, "valid": False, "admitted": False, "proposal": None, "summary": state["candidate_attempts"][label]}


def _recover_prior_candidate_attempt(
    ctx: dict[str, Any],
    *,
    label: str,
    lineage: str,
    attempt: int,
    prior: Any,
    candidate_root: Path,
    admission_review_path: Path,
    proposal: dict[str, Any] | None,
    validation: dict[str, Any],
    admission_review: dict[str, Any] | None,
    checkpoint_issues: Any,
) -> tuple[dict[str, Any] | None, dict[str, Any], dict[str, Any] | None, dict[str, str] | None, bool]:
    if not (isinstance(prior, dict) and prior.get("status") in {"completed", "running"}):
        return proposal, validation, admission_review, None, False
    prior_output = candidate_root / "proposal.json"
    if not prior_output.is_file():
        prior_output = candidate_root / f"proposal-attempt-{attempt}.json"
    if not prior_output.is_file():
        return proposal, validation, admission_review, None, False
    root, state = ctx["root"], ctx["state"]
    try:
        recovered = json.loads(prior_output.read_text(encoding="utf-8"))
        if not isinstance(recovered, dict):
            return proposal, validation, admission_review, None, False
        pm.normalize_proposal_format(recovered)
        pm.normalize_dotnet_selectors(root, recovered)
        recovered_validation = pm.validate_proposal(root, state, recovered)
        proposal, validation = recovered, recovered_validation
        if (
            recovered_validation.get("status") == "passed"
            and recovered_validation.get("formal_applicable") is True
            and not pm.candidate_admission_errors(root, state, proposal)
        ):
            admission_review = pm.load_json(admission_review_path, None) if admission_review_path.is_file() else None
            if admission_review is None:
                try:
                    admission_review = pm.run_admission_semantic_gate(
                        root, state, proposal, candidate_root / "admission-review",
                        runner=ctx["runner"], timeout_sec=ctx["timeout_sec"],
                        invoke=ctx["invoke_for"](candidate_root, candidate_root / "model-workspace" / f"attempt-{attempt}",
                                                 candidate_label=label, lineage=lineage),
                        review_key=f"attempt-{attempt}",
                        before_invoke=lambda: pm.reserve_candidate_model_invocation(candidate_root, label, lineage),
                    )
                    pm.atomic_json(admission_review_path, admission_review)
                except pm.MVGReviewAttemptBudgetError as exc:
                    return proposal, validation, admission_review, {
                        "error_type": exc.error_type, "error": pm._compact_exception_message(exc),
                    }, True
                except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
                    return proposal, validation, admission_review, {
                        "error_type": pm.classify_review_error(exc), "error": pm._compact_exception_message(exc),
                    }, True
            if not pm.candidate_admission_errors(root, state, proposal, admission_review):
                return proposal, validation, admission_review, None, True
        recovered_issues = pm.candidate_admission_errors(root, state, proposal, admission_review)
        if recovered_issues:
            if checkpoint_issues(recovered_issues, attempt) == "retired":
                return proposal, validation, admission_review, None, True
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        validation = {"status": "blocked", "errors": [str(exc)]}
    return proposal, validation, admission_review, None, False


def _reserve_segmented_repair(
    ctx: dict[str, Any],
    *,
    label: str,
    lineage: str,
    attempt: int,
    candidate_root: Path,
    admission_runtime: dict[str, Any],
) -> bool:
    target = admission_runtime.get("current_issue")
    if not (ctx["segmented"] and isinstance(target, dict)):
        return True
    ledger_path = candidate_root / "issue-repair-counts.json"
    key = pm.admission_issue_id(str(target.get("code") or "issue"), str(target.get("path") or ""))
    with pm._candidate_invocation_lock(ledger_path):
        counts = pm.load_json(ledger_path, {})
        counts[key] = max(int(counts.get(key, 0)), int(admission_runtime.get("issue_attempts", {}).get(key, 0)))
        pm.atomic_json(ledger_path, counts)
    reservation = pm.reserve_issue_repair(candidate_root, target)
    if reservation is None:
        admission_runtime.update(status="retired", retirement_reason="repair_attempt_limit_exhausted")
        return False
    admission_runtime.setdefault("issue_attempts", {})[key] = reservation
    with ctx["state_lock"]:
        ctx["state"]["candidate_admissions"][label] = deepcopy(admission_runtime)
        ctx["state"]["admission_events"].append({
            "candidate": label, "lineage": lineage, "attempt": attempt,
            "event": "repair-reserved", "issue": target,
            "issue_attempts": dict(admission_runtime["issue_attempts"]), "status": "repairing",
        })
        pm.atomic_json(ctx["run_path"], ctx["state"])
    return True


EXPORTS = ()
