"""Independent semantic review stage for MVG planning runs."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _reuse_candidate_admission_proof(
    root: Path,
    run_path: Path,
    run_dir: Path,
    state: dict[str, Any],
    proposal: dict[str, Any],
) -> dict[str, Any] | None:
    from _mvg_planning_review import review_execution_errors, semantic_review_errors

    admission_proof = state.get("selected_admission_review")
    if isinstance(admission_proof, dict) and admission_proof.get("proposal_sha256") == pm.canonical_sha(proposal):
        proof_path = pm.repo_path(root, str(admission_proof.get("path") or ""))
        execution_path = (
            pm.repo_path(root, str(admission_proof.get("execution_path") or ""))
            if admission_proof.get("execution_path")
            else None
        )
        if proof_path.is_file() and execution_path is not None and execution_path.is_file():
            expected_proof_sha = str(admission_proof.get("proof_sha256") or "")
            expected_execution_sha = str(admission_proof.get("execution_sha256") or "")
            if (
                not expected_proof_sha
                or not expected_execution_sha
                or pm.file_sha(proof_path) != expected_proof_sha
                or pm.file_sha(execution_path) != expected_execution_sha
            ):
                state["phase"] = "review-blocked"
                pm.atomic_json(run_path, state)
                raise ValueError("MVG candidate admission proof identity is stale or corrupted")
            proof = pm.load_json(proof_path, {})
            execution = pm.load_json(execution_path, {})
            scope = state.get("planning_scope") if isinstance(state.get("planning_scope"), dict) else None
            errors = semantic_review_errors(
                state, proposal, proof,
                pm.load_json(run_dir / "analysis-input/semantic-requirements.v1.json", {}),
                set(scope.get("requirement_ids", [])) if scope else None,
                root=root, prepared=run_dir / "analysis-input",
            )
            errors.extend(review_execution_errors(state, proposal, execution, proof))
            if errors:
                state["phase"] = "review-blocked"
                pm.atomic_json(run_path, state)
                raise ValueError("MVG candidate admission proof is blocked: " + ";".join(errors))
            pm.atomic_json(run_dir / "semantic-review.json", proof)
            pm.atomic_json(run_dir / "semantic-review-execution.json", execution)
            state["phase"] = "reviewed"
            pm.atomic_json(run_path, state)
            return {
                "status": "approved",
                "proposal_sha256": pm.canonical_sha(proposal),
                "runtime_verified": False,
                "source": "candidate-admission",
            }
    if state.get("selection_status") in {"selected", "legacy-single"}:
        state["phase"] = "review-blocked"
        pm.atomic_json(run_path, state)
        raise ValueError(
            "selected MVG run has no valid hash-bound admission proof; "
            "legacy review bypass is disabled"
        )
    return None


def _build_independent_review_prompt(state: dict[str, Any], proposal: dict[str, Any]) -> str:
    prompt = f'''Independently review proposal.json against the prepared source text and bounded review evidence,
the exact Capability membership in analysis-input/capabilities.v1.json, real Task/Acceptance/contracts/tests and the existing manifest under analysis-input.
Treat analysis-input/capabilities.v1.json as the only Capability SSoT; other evidence can support behavior and ownership but cannot create or remap Capability membership.
Task IDs are provenance/evidence owners, not a checklist of runtime APIs. Test and governance Tasks do not need runtime entrypoints, even if retained in legacy handoffs. Review each actual executable boundary against the Capability journey and prepared implementation/Acceptance evidence instead. Do not approve invented APIs assigned to evidence-only owners or data-only contracts. Check runtime boundary completeness across the whole flow, not one entrypoint per Task.
You did not generate this proposal. Evaluate semantic conservation, player journey and failure/recovery,
cross-system handoffs, every Requirement's flow/other-verification/deferred accounting, entrypoint inputs/state/assertions,
test evidence levels and feasibility. Planned entrypoints/tests are legitimate future obligations, not runtime proof.
Do not require their implementation or claim runtime_verified. The review-evidence.json file contains hash-bound
excerpts of proposal-referenced contracts/tests; deterministic validation still uses the complete immutable bundle.
Do not approve invented refs, missing obligations,
mechanical one-flow-per-Capability grouping, unsupported deferral or baseline weakening.
If this run includes a frozen existing-manifest scope, review only that scope. Requirements
outside its listed flow IDs are intentionally excluded claims, not missing coverage. Reject
any flow, test, task, source or Requirement that crosses the frozen boundary.
Return JSON only: schema_version="newrouge.mvg-semantic-review.v1",
analysis_identity_sha256="{state['analysis_identity_sha256']}", proposal_sha256="{pm.canonical_sha(proposal)}",
Copy both identity values verbatim from this prompt; do not compute, shorten, or edit their sha256 strings.
They are fixed host-supplied input identities, not semantic judgments. Check their exact characters before returning JSON.
verdict="approved" or "blocked", findings=[] ONLY if all checks pass (otherwise concrete findings),
requirement_reviews=[{{"requirement_id":"...","verdict":"covered|other_verification|deferred|blocked","rationale":"...","disposition":"flow|other_verification|deferred","route":"flow|other_verification|deferred","flow_id":null,"sink_id":null,"verification_ref":null,"authority_ref":null}}]
with exactly one explicit non-empty rationale per active delivery-relevant Requirement,
Each requirement_review must include repair_action="none|repair_sections|reassign_route". Use none for accepted rows,
repair_sections for evidence/assertion/implementation-obligation defects within the correct journey, and reassign_route
only for wrong journey ownership. Missing verification does not itself require a different flow.
flow_reviews=[{{"flow_id":"...","verdict":"sound|blocked","rationale":"..."}}] with exactly one row per flow.
Use one actual verdict value, not the pipe-separated enumeration above. Do not rewrite the proposal.
'''
    review_scope = state.get("planning_scope") if isinstance(state.get("planning_scope"), dict) else None
    if review_scope is not None:
        prompt += "\nFrozen existing-manifest scope for this review:\n" + json.dumps(
            {key: review_scope.get(key) for key in (
                "scope_id", "flow_ids", "requirement_ids", "capability_refs", "task_ids",
                "test_ids", "source_paths", "contract_refs", "test_paths", "excluded_claims",
            )},
            ensure_ascii=False,
        )
    return prompt


def _preflight_and_restore_review(
    run_path: Path,
    run_dir: Path,
    state: dict[str, Any],
    proposal: dict[str, Any],
    *,
    proposal_sha: str,
    runner_info: dict[str, Any],
    required_requirement_ids: set[str],
    required_flow_ids: set[str],
) -> tuple[list[dict[str, Any]], Any, Any]:
    from _planning_review_publication import completed_output

    preflight = run_dir / "semantic-review-workspace" / "_preflight"
    try:
        pm._prepare_review_workspace(run_dir, preflight, proposal)
    except (OSError, ValueError, RuntimeError) as exc:
        error_type = pm.classify_review_error(exc)
        if error_type == "runner_input_too_large":
            state["phase"] = "review-input-blocked"
            pm.atomic_json(run_path, state)
            raise pm.MVGReviewPreparationError(
                error_type=error_type, attempt_limit=pm.MVG_REVIEW_ATTEMPT_LIMIT, last_error=str(exc),
            ) from exc
        raise
    finally:
        if preflight.exists():
            shutil.rmtree(preflight, ignore_errors=True)
    attempts = state.setdefault("semantic_review_attempts", [])
    state["semantic_review_attempt_limit"] = pm.MVG_REVIEW_ATTEMPT_LIMIT
    pm.atomic_json(run_path, state)
    receipt = None
    result = None
    if attempts and attempts[-1].get("proposal_sha256") == proposal_sha:
        restored = completed_output(
            attempts, run_dir / "semantic-review-workspace" / f"attempt-{len(attempts)}" / "review.json",
        )
        if restored:
            record, restored_result = restored
            if record.get("runner_info") != runner_info or record.get("analysis_identity_sha256") != state["analysis_identity_sha256"]:
                raise ValueError("Completed MVG review execution identity changed")
            restored_errors = pm.validate_review_shape(
                state, proposal, restored_result,
                requirement_ids=required_requirement_ids, flow_ids=required_flow_ids,
                check_identity=False, check_accounting=False,
            )
            if restored_errors:
                record.update(
                    status="execution-failed",
                    error="restored review output schema invalid: " + ";".join(restored_errors),
                    error_type="runner_output_schema_invalid",
                )
                pm.atomic_json(run_path, state)
            else:
                result = restored_result
                receipt = record["receipt"]
    return attempts, result, receipt


def _run_review_attempt_loop(
    run_path: Path,
    run_dir: Path,
    state: dict[str, Any],
    proposal: dict[str, Any],
    *,
    attempts: list[dict[str, Any]],
    prompt: str,
    proposal_sha: str,
    runner: Path,
    runner_info: dict[str, Any],
    timeout_sec: int,
    required_requirement_ids: set[str],
    required_flow_ids: set[str],
    result: Any,
    receipt: Any,
) -> tuple[dict[str, Any], Any]:
    while len(attempts) < pm.MVG_REVIEW_ATTEMPT_LIMIT and result is None:
        number = len(attempts) + 1
        workspace = run_dir / "semantic-review-workspace" / f"attempt-{number}"
        workspace.mkdir(parents=True, exist_ok=False)
        pm.atomic_json(workspace / "proposal.json", proposal)
        prompt_path = workspace / "prompt.txt"
        prompt_path.write_text(prompt, encoding="utf-8", newline="\n")
        output = workspace / "review.json"
        output_schema = workspace / "review-output-schema.json"
        pm.atomic_json(output_schema, pm.semantic_review_output_schema())
        record: dict[str, Any] = {
            "stage": "review", "attempt": number, "status": "running", "proposal_sha256": proposal_sha,
            "runner_info": runner_info, "analysis_identity_sha256": state["analysis_identity_sha256"],
        }
        attempts.append(record)
        pm.atomic_json(run_path, state)
        started = time.monotonic()
        try:
            pm._prepare_review_workspace(run_dir, workspace, proposal)
            receipt = pm.run_isolated_model(
                runner, workspace=workspace, prompt_path=prompt_path,
                output_path=output, timeout_sec=timeout_sec, output_schema=output_schema,
            )
            if receipt.get("model_tools") != [] or not receipt.get("model"):
                raise ValueError("independent reviewer execution identity is incomplete")
            result = pm.parse_model_json(output)
            shape_errors = pm.validate_review_shape(
                state, proposal, result,
                requirement_ids=required_requirement_ids, flow_ids=required_flow_ids,
                check_identity=False, check_accounting=False,
            )
            if shape_errors:
                raise ValueError("independent reviewer output schema invalid: " + ";".join(shape_errors))
            record.update(status="completed", receipt=receipt, output_sha256=pm.file_sha(output))
        except (OSError, RuntimeError, TimeoutError, ValueError) as exc:
            result = None
            record.update(
                status="execution-failed",
                error=pm._compact_exception_message(exc),
                error_type=pm.classify_review_error(exc),
            )
            state["phase"] = "review-execution-blocked"
        finally:
            record["activity_sec"] = time.monotonic() - started
            pm.atomic_json(run_path, state)
        if result is not None:
            break
    if result is None:
        last = attempts[-1] if attempts else {}
        raise pm.MVGReviewAttemptBudgetError(
            error_type=str(last.get("error_type") or "runner_execution_failed"),
            attempts_used=len(attempts),
            attempt_limit=pm.MVG_REVIEW_ATTEMPT_LIMIT,
            last_error=str(last.get("error") or "no review attempt completed"),
        )
    return result, receipt


def _check_existing_or_published_review(
    run_path: Path,
    run_dir: Path,
    state: dict[str, Any],
    proposal: dict[str, Any],
    *,
    proposal_sha: str,
    publication: Path,
    publication_identity: dict[str, Any],
    allowed_requirements: set[str] | None,
) -> dict[str, Any] | None:
    from _mvg_planning_review import review_execution_errors, semantic_review_errors
    from _planning_review_publication import publication_complete, resume_publication

    for recorded in run_dir.glob("semantic-review-publication-*.json"):
        if recorded != publication and not publication_complete(recorded):
            raise ValueError("MVG review publication is pending; recover the original proposal before revising it")
    settled = state.get("semantic_review_attempts") or []
    if pm.backfill_review_error_types(state):
        pm.atomic_json(run_path, state)
    if settled and settled[-1].get("status") == "completed" and settled[-1].get("proposal_sha256") != proposal_sha:
        prior_sha = str(settled[-1].get("proposal_sha256") or "").removeprefix("sha256:")
        if not (run_dir / f"semantic-review-publication-{prior_sha}.json").is_file():
            raise ValueError("Completed MVG review is unpublished; recover the original proposal before revising it")
    published = resume_publication(publication, publication_identity, pm.atomic_json)
    existing = pm.load_json(run_dir / "semantic-review.json", {})
    if not (published or (
        existing.get("proposal_sha256") == proposal_sha
        and existing.get("analysis_identity_sha256") == state["analysis_identity_sha256"]
    )):
        return None
    errors = semantic_review_errors(
        state, proposal, existing,
        pm.load_json(run_dir / "analysis-input/semantic-requirements.v1.json", {}),
        allowed_requirements,
    )
    errors.extend(review_execution_errors(state, proposal, pm.load_json(run_dir / "semantic-review-execution.json", {}), existing))
    if state.get("phase") != "applied":
        state["phase"] = "review-blocked" if errors else "reviewed"
    pm.atomic_json(run_path, state)
    if errors:
        raise ValueError("existing independent semantic review is blocked; resolve findings before reviewing a revised proposal: " + ";".join(errors))
    return {"status": "approved", "proposal_sha256": proposal_sha, "runtime_verified": False}


def review(root: Path, *, run_id: str, runner: Path, timeout_sec: int) -> dict[str, Any]:
    """Run a fresh text-only reviewer against sources and the fixed proposal."""
    from _mvg_planning_review import semantic_review_errors
    from _planning_review_publication import prepare_publication, resume_publication

    run_path, state = pm._load_run(root, run_id)
    pm._require_unblocked_selection(state)
    run_dir = run_path.parent
    pm._validate_input_freshness(root, run_dir, state)
    proposal = pm.load_json(run_dir / "proposal.json", {})
    if (
        state.get("generation_strategy") == "capability-local-selection.v1"
        and isinstance(state.get("capability_selection"), dict)
        and state.get("capability_selection")
    ):
        from _mvg_capability_selection import verify_published_chain
        verify_published_chain(root, run_dir, state)
    if pm.validate_proposal(root, state, proposal)["status"] != "passed":
        raise ValueError("MVG semantic review requires a structurally valid proposal")
    reused = _reuse_candidate_admission_proof(root, run_path, run_dir, state, proposal)
    if reused is not None:
        return reused
    runner_info = pm.inspect_isolated_runner(runner)
    proposal_sha = pm.canonical_sha(proposal)
    publication = run_dir / f"semantic-review-publication-{proposal_sha.removeprefix('sha256:')}.json"
    publication_identity = {
        "analysis_identity_sha256": state["analysis_identity_sha256"],
        "proposal_sha256": proposal_sha, "runner": runner_info,
    }
    scope = state.get("planning_scope") if isinstance(state.get("planning_scope"), dict) else None
    allowed_requirements = set(scope.get("requirement_ids", [])) if scope else None
    existing_result = _check_existing_or_published_review(
        run_path, run_dir, state, proposal, proposal_sha=proposal_sha,
        publication=publication, publication_identity=publication_identity,
        allowed_requirements=allowed_requirements,
    )
    if existing_result is not None:
        return existing_result
    semantics = pm.load_json(run_dir / "analysis-input/semantic-requirements.v1.json", {})
    required_req_ids = {
        str(row.get("requirement_id")) for row in semantics.get("requirements", [])
        if isinstance(row, dict) and row.get("status", "active") == "active"
        and row.get("delivery_relevant", True)
        and (allowed_requirements is None or str(row.get("requirement_id")) in allowed_requirements)
    }
    required_flow_ids = {
        str(row.get("id")) for row in (proposal.get("manifest_candidate") or {}).get("flows", [])
        if isinstance(row, dict) and str(row.get("id") or "").strip()
    }
    attempts, result, receipt = _preflight_and_restore_review(
        run_path, run_dir, state, proposal, proposal_sha=proposal_sha, runner_info=runner_info,
        required_requirement_ids=required_req_ids, required_flow_ids=required_flow_ids,
    )
    result, receipt = _run_review_attempt_loop(
        run_path, run_dir, state, proposal,
        attempts=attempts, prompt=_build_independent_review_prompt(state, proposal),
        proposal_sha=proposal_sha, runner=runner, runner_info=runner_info, timeout_sec=timeout_sec,
        required_requirement_ids=required_req_ids, required_flow_ids=required_flow_ids,
        result=result, receipt=receipt,
    )
    execution = {
        "runner": runner.as_posix(), "runner_info": runner_info, "receipt": receipt,
        "analysis_identity_sha256": state["analysis_identity_sha256"],
        "proposal_sha256": pm.canonical_sha(proposal),
        "semantic_review_sha256": pm.canonical_sha(result), "attempt_count": len(attempts),
    }
    prepare_publication(publication, publication_identity, {
        "semantic-review.json": result, "semantic-review-execution.json": execution,
    }, pm.atomic_json)
    resume_publication(publication, publication_identity, pm.atomic_json)
    errors = semantic_review_errors(
        state, proposal, result, semantics, allowed_requirements, root=root, prepared=run_dir / "analysis-input",
    )
    state["phase"] = "reviewed" if not errors else "review-blocked"
    pm.atomic_json(run_path, state)
    if errors:
        raise ValueError("MVG independent semantic review blocked: " + ";".join(errors))
    return {"status": "approved", "proposal_sha256": pm.canonical_sha(proposal), "runtime_verified": False}


EXPORTS = ("review",)
