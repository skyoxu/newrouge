"""Independent semantic hard gate for MVG candidate admission."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm

_ADMISSION_GATE_PROMPT = (
    "You are the independent MVG candidate admission semantic gate. "
    "Review proposal.json against analysis-input and return JSON only. "
    "Block any semantic, ownership, handoff, recovery, or accounting issue. "
    "For an existing manifest, compare each changed flow with existing-manifest.json and "
    "verify that its change_reviews authority actually supports the exact semantic change. "
    "A candidate's authority_review.status=reviewed is a justification claim, not your approval; "
    "block unsupported baseline rewrites even when the referenced file exists. "
    "This is planning admission, not runtime acceptance. An implemented test means its implementation "
    "exists, not that it passed or proves an entire Requirement. Planned entrypoints/tests with real "
    "owners, concrete inputs/state/assertions and implementation acceptance are legitimate future "
    "obligations. Do not require those obligations to be implemented now. Block coverage claims "
    "that neither have adequate existing evidence nor explicitly specify the missing verification. "
    "For each requirement_review return repair_action=none when accepted, repair_sections for missing "
    "evidence, assertions, or implementation obligations within its correct journey, and reassign_route "
    "only when the Requirement belongs to a different journey. Missing verification alone is not "
    "a reason to reassign ownership. Explain the precise needed repair in that row's rationale. "
)


def _restore_admission_publication(
    publication: Path,
    publication_identity: dict[str, Any],
    review_workspace: Path,
    state: dict[str, Any],
    proposal: dict[str, Any],
    required_requirements: set[str],
    flow_ids: set[str],
) -> dict[str, Any] | None:
    if not publication.is_file():
        return None
    from _planning_review_publication import resume_publication

    resume_publication(publication, publication_identity, pm.atomic_json)
    restored = pm.load_json(review_workspace / "semantic-review.json", None)
    restored_execution = pm.load_json(review_workspace / "semantic-review-execution.json", None)
    if not isinstance(restored, dict):
        return None
    restored_errors = pm.validate_review_shape(
        state, proposal, restored,
        requirement_ids=required_requirements, flow_ids=flow_ids,
        check_identity=True, check_accounting=True,
    )
    if isinstance(restored_execution, dict):
        from _mvg_planning_review import review_execution_errors
        restored_errors.extend(review_execution_errors(state, proposal, restored_execution, restored))
    else:
        restored_errors.append("candidate_admission_execution_missing")
    if restored_errors:
        raise ValueError("candidate admission publication evidence is invalid: " + ";".join(restored_errors))
    return restored


def _prepare_admission_gate_context(
    root: Path,
    state: dict[str, Any],
    proposal: dict[str, Any],
    workspace: Path,
    review_key: str,
) -> tuple[Path, Path, set[str], set[str], str, str, str]:
    run_dir = pm._run_dir(root, str(state.get("run_id")))
    semantics = pm.load_json(run_dir / "analysis-input/semantic-requirements.v1.json", None)
    if (
        not isinstance(semantics, dict)
        or not isinstance(semantics.get("requirements"), list)
        or not semantics["requirements"]
    ):
        raise ValueError("prepared semantic requirements snapshot is missing or invalid")
    hard_issues = pm.candidate_admission_errors(root, state, proposal)
    if hard_issues:
        raise ValueError("MVG candidate accounting admission blocked:" + str(hard_issues))
    scope = state.get("planning_scope") if isinstance(state.get("planning_scope"), dict) else None
    allowed = set(scope.get("requirement_ids", [])) if scope else None
    required_requirements = {
        str(row.get("requirement_id")) for row in semantics.get("requirements", [])
        if isinstance(row, dict) and row.get("status", "active") == "active"
        and row.get("delivery_relevant", True)
        and (allowed is None or str(row.get("requirement_id")) in allowed)
    }
    flow_ids = {
        str(row.get("id")) for row in (proposal.get("manifest_candidate") or {}).get("flows", [])
        if isinstance(row, dict) and str(row.get("id") or "").strip()
    }
    proposal_sha = pm.canonical_sha(proposal)
    workspace.mkdir(parents=True, exist_ok=True)
    pm.atomic_json(workspace / "proposal.json", proposal)
    safe_review_key = re.sub(r"[^a-zA-Z0-9-]", "-", str(review_key))[:80] or "default"
    review_workspace = workspace / f"gate-{safe_review_key}"
    review_workspace.mkdir(parents=True, exist_ok=True)
    source = run_dir / "analysis-input"
    if source.is_dir():
        shutil.copytree(source, review_workspace / "analysis-input", dirs_exist_ok=True)
    prompt = (
        _ADMISSION_GATE_PROMPT
        + f"schema_version='newrouge.mvg-semantic-review.v1', analysis_identity_sha256='{state['analysis_identity_sha256']}', "
        + f"proposal_sha256='{proposal_sha}'. Return complete requirement_reviews and flow_reviews. "
        + "Echo disposition, flow_id, sink_id, verification_ref and authority_ref exactly from "
        + "each proposal coverage_table row, including nulls. Put your evidence analysis in "
        + "rationale, not in the echoed fields. A blocked semantic verdict is allowed."
    )
    return run_dir, review_workspace, required_requirements, flow_ids, proposal_sha, safe_review_key, prompt


def _run_admission_attempt(
    run_dir: Path,
    review_workspace: Path,
    state: dict[str, Any],
    proposal: dict[str, Any],
    *,
    number: int,
    prompt: str,
    runner: Path | None,
    runner_identity: dict[str, Any],
    timeout_sec: int,
    invoke: Any,
    before_invoke: Any,
    required_requirements: set[str],
    flow_ids: set[str],
    proposal_sha: str,
    publication: Path,
    publication_identity: dict[str, Any],
) -> dict[str, Any]:
    attempt_workspace = review_workspace / f"attempt-{number}"
    attempt_workspace.mkdir(parents=True, exist_ok=True)
    pm.atomic_json(attempt_workspace / "proposal.json", proposal)
    pm._prepare_review_workspace(run_dir, attempt_workspace, proposal)
    prompt_path = attempt_workspace / "prompt.txt"
    prompt_path.write_text(prompt, encoding="utf-8", newline="\n")
    output = attempt_workspace / "semantic-review.json"
    schema = attempt_workspace / "semantic-review-output-schema.json"
    pm.atomic_json(schema, pm.semantic_review_output_schema(state=state, proposal=proposal))
    if runner is not None:
        if before_invoke is not None:
            before_invoke()
        receipt = pm.run_isolated_model(
            runner, workspace=attempt_workspace, prompt_path=prompt_path,
            output_path=output, timeout_sec=timeout_sec, output_schema=schema,
        )
    elif invoke is not None:
        generated, execution_meta = invoke(
            prompt, number, output_name="semantic-review.json",
            output_schema_path=schema,
            output_schema=pm.semantic_review_output_schema(state=state, proposal=proposal),
        )
        if generated != output:
            shutil.copyfile(generated, output)
        receipt = execution_meta.get("receipt", {}) if isinstance(execution_meta, dict) else {}
    else:
        raise ValueError("independent semantic admission runner is unavailable")
    if runner is not None and ((receipt or {}).get("model_tools") != [] or not (receipt or {}).get("model")):
        raise ValueError("candidate admission reviewer execution identity is incomplete")
    result = pm.parse_model_json(output)
    shape_errors = pm.validate_review_shape(
        state, proposal, result,
        requirement_ids=required_requirements, flow_ids=flow_ids,
        check_identity=True, check_accounting=True,
    )
    if shape_errors:
        raise ValueError("candidate admission semantic review output invalid: " + ";".join(shape_errors))
    execution = {
        "runner": str(runner) if runner else "isolated-invoke",
        "runner_info": runner_identity,
        "receipt": receipt,
        "output_sha256": pm.file_sha(output),
        "analysis_identity_sha256": state["analysis_identity_sha256"],
        "proposal_sha256": proposal_sha,
        "semantic_review_sha256": pm.canonical_sha(result),
        "attempt_count": number,
    }
    pm.atomic_json(attempt_workspace / "semantic-review-execution.json", execution)
    from _planning_review_publication import prepare_publication, resume_publication

    prepare_publication(
        publication, publication_identity,
        {"semantic-review.json": result, "semantic-review-execution.json": execution},
        pm.atomic_json,
    )
    resume_publication(publication, publication_identity, pm.atomic_json)
    return result


def run_admission_semantic_gate(
    root: Path,
    state: dict[str, Any],
    proposal: dict[str, Any],
    workspace: Path,
    *,
    runner: Path | None,
    timeout_sec: int,
    invoke: Any = None,
    review_key: str = "default",
    before_invoke: Any = None,
) -> dict[str, Any]:
    """Run the independent semantic hard gate in a fresh candidate lineage workspace."""
    run_dir, review_workspace, required_requirements, flow_ids, proposal_sha, safe_review_key, prompt = (
        _prepare_admission_gate_context(root, state, proposal, workspace, review_key)
    )
    publication = review_workspace / (
        f"semantic-review-publication-{proposal_sha.removeprefix('sha256:')}-{safe_review_key}.json"
    )
    runner_identity = pm.inspect_isolated_runner(runner) if runner is not None else {"backend": "isolated-invoke"}
    publication_identity = {
        "analysis_identity_sha256": state["analysis_identity_sha256"],
        "proposal_sha256": proposal_sha,
        "runner": runner_identity,
    }
    restored = _restore_admission_publication(
        publication, publication_identity, review_workspace,
        state, proposal, required_requirements, flow_ids,
    )
    if restored is not None:
        return restored
    attempts: list[dict[str, Any]] = []
    for number in range(1, pm.MVG_REVIEW_ATTEMPT_LIMIT + 1):
        try:
            return _run_admission_attempt(
                run_dir, review_workspace, state, proposal,
                number=number, prompt=prompt, runner=runner,
                runner_identity=runner_identity, timeout_sec=timeout_sec,
                invoke=invoke, before_invoke=before_invoke,
                required_requirements=required_requirements, flow_ids=flow_ids,
                proposal_sha=proposal_sha, publication=publication,
                publication_identity=publication_identity,
            )
        except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            if isinstance(exc, pm.MVGGenerationStoppedError):
                raise
            attempts.append({
                "attempt": number,
                "status": "execution-failed",
                "error": pm._compact_exception_message(exc),
                "error_type": pm.classify_review_error(exc),
            })
            pm.atomic_json(review_workspace / "semantic-review-attempts.json", {"attempts": attempts})
            prompt += (
                "\nThe previous review failed output validation; correct the review only. "
                "Do not change proposal accounting or turn a formatting error into a semantic finding. "
                "Exact error: " + pm._compact_exception_message(exc)
            )
    raise pm.MVGReviewAttemptBudgetError(
        error_type=str(attempts[-1].get("error_type") or "runner_execution_failed"),
        attempts_used=len(attempts),
        attempt_limit=pm.MVG_REVIEW_ATTEMPT_LIMIT,
        last_error=str(attempts[-1].get("error") or "admission semantic gate failed"),
    )


EXPORTS = ("run_admission_semantic_gate",)
