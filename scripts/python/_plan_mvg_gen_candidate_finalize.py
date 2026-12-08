"""Candidate repair acceptance and admission finalization helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _validate_segmented_repair_acceptance(
    ctx: dict[str, Any],
    *,
    label: str,
    lineage: str,
    attempt: int,
    candidate_root: Path,
    attempt_root: Path,
    current_proposal: dict[str, Any],
    proposal: dict[str, Any],
    admission_runtime: dict[str, Any],
) -> dict[str, Any] | None:
    root, state = ctx["root"], ctx["state"]
    target = admission_runtime["current_issue"]
    patch_errors = pm.atomic_repair_errors(current_proposal, proposal, target, pm.canonical_sha(current_proposal))
    old_validation = pm.validate_proposal(root, state, current_proposal)
    candidate_validation = pm.validate_proposal(root, state, proposal)
    new_errors = set(candidate_validation.get("errors", [])) - set(old_validation.get("errors", []))
    patch_errors.extend("repair_new_deterministic_issue:" + str(e) for e in sorted(new_errors))
    target_code = str(target.get("code") or "")
    if current_proposal == proposal:
        patch_errors.append("repair_target_unchanged")
    elif target_code in old_validation.get("errors", []) and target_code in candidate_validation.get("errors", []):
        patch_errors.append("repair_target_still_present")
    if not target_code.startswith("semantic_review_"):
        fresh_structural = pm.candidate_admission_errors(root, state, proposal)
        if any(
            item.get("code") == target_code and str(item.get("path") or "") == str(target.get("path") or "")
            for item in fresh_structural
        ):
            patch_errors.append("repair_target_not_reduced")
    pending_admission_review = None
    if not patch_errors and target_code.startswith("semantic_review_"):
        pending_admission_review = pm.run_admission_semantic_gate(
            root, state, proposal, candidate_root / "admission-review",
            runner=ctx["runner"], timeout_sec=ctx["timeout_sec"],
            invoke=ctx["invoke_for"](candidate_root, attempt_root, candidate_label=label, lineage=lineage),
            review_key=f"attempt-{attempt}",
            before_invoke=lambda: pm.reserve_candidate_model_invocation(candidate_root, label, lineage),
        )
        fresh_issues = pm.candidate_admission_errors(root, state, proposal, pending_admission_review)
        prior_ids = {pm.admission_issue_id(str(i.get("code")), str(i.get("path") or "")) for i in admission_runtime.get("issues", [])}
        fresh_ids = {pm.admission_issue_id(str(i.get("code")), str(i.get("path") or "")) for i in fresh_issues}
        if pm.admission_issue_id(target_code, str(target.get("path") or "")) in fresh_ids:
            patch_errors.append("repair_semantic_target_still_present")
        if fresh_ids - prior_ids:
            patch_errors.append("repair_new_semantic_issue")
    if patch_errors:
        pm.atomic_json(candidate_root / f"proposal-attempt-{attempt}-acceptance.json", {
            "status": "rejected", "base_sha256": pm.canonical_sha(current_proposal), "errors": patch_errors,
        })
        raise pm.MVGSegmentRoutingError(";".join(patch_errors), [target])
    pm.atomic_json(candidate_root / f"proposal-attempt-{attempt}-acceptance.json", {
        "status": "accepted", "base_sha256": pm.canonical_sha(current_proposal), "proposal_sha256": pm.canonical_sha(proposal),
    })
    return pending_admission_review


def _verify_candidate_admission_evidence(
    state: dict[str, Any],
    proposal: dict[str, Any] | None,
    validation: dict[str, Any],
    admission_review: dict[str, Any] | None,
    review_attempt: Path | None,
    admission_issues: list[dict[str, str]],
    admission_execution_error: dict[str, str] | None,
    *,
    segmented: bool,
) -> dict[str, str] | None:
    if not (
        segmented and not admission_execution_error and not admission_issues
        and validation.get("status") == "passed" and validation.get("formal_applicable") is True
    ):
        return admission_execution_error
    if admission_review is None or review_attempt is None:
        return {
            "error_type": "candidate_admission_evidence_missing",
            "error": "semantic admission proof or published execution receipt is missing",
        }
    from _mvg_planning_review import review_execution_errors

    exec_errors = review_execution_errors(state, proposal or {}, pm.load_json(review_attempt, {}), admission_review)
    if exec_errors:
        return {"error_type": "candidate_admission_execution_identity_invalid", "error": ";".join(exec_errors)}
    return None


def _finalize_candidate_admission(
    ctx: dict[str, Any], *, label: str, lineage: str, last_attempt: int,
    candidate_root: Path, admission_review_path: Path, proposal: dict[str, Any] | None,
    validation: dict[str, Any], records: list[dict[str, Any]], admission_runtime: dict[str, Any],
    admission_execution_error: dict[str, str] | None, admission_issues: list[dict[str, str]],
) -> dict[str, Any]:
    root, run_dir, run_path, state, segmented = ctx["root"], ctx["run_dir"], ctx["run_path"], ctx["state"], ctx["segmented"]
    if admission_issues and len(records) >= pm.MVG_CANDIDATE_ATTEMPT_LIMIT:
        admission_execution_error = {
            "error_type": "candidate_attempt_budget_exhausted",
            "error": f"candidate lineage reached {pm.MVG_CANDIDATE_ATTEMPT_LIMIT} attempts with hard issues remaining",
        }
    admission_review = pm.load_json(admission_review_path, None) if admission_review_path.is_file() else None
    admission_issues = (
        pm.candidate_admission_errors(root, state, proposal or {}, admission_review)
        if proposal else [{"code": "proposal_missing", "path": "proposal"}]
    )
    review_attempt = pm._admission_execution_artifact(candidate_root / "admission-review", f"attempt-{last_attempt}") if segmented else None
    admission_execution_error = _verify_candidate_admission_evidence(
        state, proposal, validation, admission_review, review_attempt,
        admission_issues, admission_execution_error, segmented=segmented,
    )
    valid = bool(
        proposal and not admission_execution_error and not admission_issues
        and validation.get("status") == "passed" and validation.get("formal_applicable") is True
    )
    if valid:
        pm.promote_candidate_routing(candidate_root)
        pm.atomic_json(candidate_root / "proposal.json", proposal)
    admission: dict[str, Any] = {
        "candidate": label, "lineage": lineage,
        "status": "admitted" if valid else ("execution-failed" if admission_execution_error else "retired"),
        "issues": admission_issues, "issue_attempts": admission_runtime.get("issue_attempts", {}),
        "attempt_count": len(records), "workspace": candidate_root.relative_to(run_dir).as_posix(),
        "execution_error": admission_execution_error,
        "proposal_sha256": pm.file_sha(candidate_root / "proposal.json") if valid and (candidate_root / "proposal.json").is_file() else None,
    }
    if valid and admission_review is not None:
        admission["review_path"] = (candidate_root / "admission-review.json").relative_to(root).as_posix()
        if review_attempt is not None:
            admission.update(
                review_execution_path=review_attempt.relative_to(root).as_posix(),
                proof_sha256=pm.file_sha(candidate_root / "admission-review.json"),
                execution_sha256=pm.file_sha(review_attempt),
            )
    summary: dict[str, Any] = {
        "status": "valid" if valid else "failed", "attempts": records, "attempt_count": len(records),
        "validation": validation, "admission_status": admission["status"],
        "admission_issues": admission_issues, "lineage": lineage,
    }
    if admission_execution_error:
        summary.update(status="execution-failed", admission_status="execution-failed", admission_error=admission_execution_error)
    if valid:
        pm.atomic_json(candidate_root / "proposal.json", proposal)
        summary["proposal_sha256"] = pm.file_sha(candidate_root / "proposal.json")
    with ctx["state_lock"]:
        state["admission_events"].append({
            "candidate": label, "lineage": lineage,
            "event": "candidate-admitted" if valid else ("admission-execution-failed" if admission_execution_error else "candidate-retired"),
            "attempt_count": len(records), "issues": admission_issues,
            "issue_attempts": dict(admission_runtime.get("issue_attempts") or {}),
            "error": admission_execution_error,
            "retirement_reason": admission_runtime.get("retirement_reason") if not valid else None,
            "admission": admission,
        })
        state["candidate_attempts"][label], state["candidate_admissions"][label] = summary, admission
        state["generation_attempts"] = [
            {"candidate": n, "attempt_count": int((state["candidate_attempts"].get(n) or {}).get("attempt_count", 0)),
             "status": (state["candidate_attempts"].get(n) or {}).get("status", "pending")}
            for n in pm.MVG_CANDIDATE_LABELS if n in state["candidate_attempts"]
        ]
        pm.atomic_json(run_path, state)
    return {"label": label, "valid": valid, "admitted": valid, "proposal": proposal, "summary": state["candidate_attempts"][label]}


EXPORTS = ()
