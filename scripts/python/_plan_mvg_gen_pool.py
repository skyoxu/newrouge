"""Candidate pool execution, incumbent admission check, and selection workspace staging."""

from __future__ import annotations

import concurrent.futures
import json
import random
import shutil
from pathlib import Path
from typing import Any

from _plan_mvg_gen_candidate_loop import _generate_candidate, _generate_candidate_guarded
from _plan_mvg_runtime import pm


def _run_legacy_single_generation(ctx: dict[str, Any]) -> dict[str, Any]:
    root, run_dir, run_path, state = ctx["root"], ctx["run_dir"], ctx["run_path"], ctx["state"]
    legacy = _generate_candidate(ctx, "candidate-1")
    state["generation_attempts"] = legacy["summary"]["attempts"]
    pm.atomic_json(run_path, state)
    if not legacy["valid"]:
        raise ValueError("MVG independent candidate generation attempt budget exhausted; incomplete: candidate-1")
    pm.atomic_json(run_dir / "proposal.json", legacy["proposal"])
    state.update(
        phase="generated", selection_status="legacy-single", selected_candidate="candidate-1",
        model_backend=ctx["llm_backend"],
        model_execution={
            "path": (run_dir / "model-execution.json").relative_to(root).as_posix(),
            "backend": ctx["llm_backend"], "candidate_count": 1,
            "attempt_count": legacy["summary"]["attempt_count"],
        },
    )
    pm.atomic_json(run_dir / "model-execution.json", {
        "schema_version": "newrouge.mvg-planning-model-execution.v1",
        "backend": ctx["llm_backend"], "candidate_attempts": state["candidate_attempts"],
        "selection_status": "legacy-single", "selected_candidate": "candidate-1",
    })
    pm.atomic_json(run_path, state)
    return {
        "run_id": ctx["run_id"],
        "proposal_sha256": pm.file_sha(run_dir / "proposal.json"),
        "selected": "candidate-1",
        "candidate_count": 1,
        "attempt_count": legacy["summary"]["attempt_count"],
    }


def _run_candidate_replacement_pool(ctx: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    run_dir, run_path, state = ctx["run_dir"], ctx["run_path"], ctx["state"]
    results_by_label: dict[str, dict[str, Any]] = {}
    exhausted = False
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(pm.MVG_CANDIDATE_LABELS)) as executor:
        pending = {executor.submit(_generate_candidate_guarded, ctx, label): label for label in pm.MVG_CANDIDATE_LABELS}
        while pending:
            completed, _ = concurrent.futures.wait(pending, return_when=concurrent.futures.FIRST_COMPLETED)
            for future in completed:
                label = pending.pop(future)
                row = future.result()
                results_by_label[label] = row
                if row.get("admitted"):
                    continue
                retired = state.get("candidate_admissions", {}).get(label) or {"lineage": f"{label}-r1"}
                if retired.get("append_terminal"):
                    continue
                replacement = pm.fresh_replacement_lineage(retired, label)
                round_number = int(replacement["lineage"].rsplit("-r", 1)[-1]) - 1
                with ctx["state_lock"]:
                    if round_number > pm.MVG_REPLACEMENT_ROUND_LIMIT:
                        exhausted = True
                        continue
                    while int(state.get("replacement_rounds_used", 0)) < round_number:
                        if pm.reserve_replacement_round(state) is None:
                            exhausted = True
                            break
                    if exhausted and int(state.get("replacement_rounds_used", 0)) < round_number:
                        continue
                    state["candidate_admissions"][label] = replacement
                    state["candidate_attempts"].pop(label, None)
                    state["admission_events"].append({
                        "candidate": label, "lineage": replacement["lineage"],
                        "replacement_of": replacement.get("replacement_of"), "event": "replacement-started",
                    })
                    pm.atomic_json(run_path, state)
                pending[executor.submit(_generate_candidate_guarded, ctx, label)] = label
    results = [results_by_label[label] for label in pm.MVG_CANDIDATE_LABELS]
    if exhausted:
        state["admission_stop_reason"] = "replacement_round_budget_exhausted"
    valid_results = [row for row in results if row.get("admitted")]
    state["admitted_candidates"] = [str(row.get("label")) for row in valid_results]
    state["retired_candidates"] = [str(row.get("label")) for row in results if not row.get("admitted")]
    if len(valid_results) != len(pm.MVG_CANDIDATE_LABELS):
        pm._block_selection_for_insufficient_admitted_candidates(run_dir, state, results)
    return results, valid_results


def _evaluate_incumbent_for_selection(ctx: dict[str, Any]) -> tuple[bool, bool, dict[str, Any] | None]:
    root, run_dir, run_path, state = ctx["root"], ctx["run_dir"], ctx["run_path"], ctx["state"]
    existing_manifest = pm.load_json(run_dir / "analysis-input/existing-manifest.json", None)
    incumbent_present = (
        isinstance(existing_manifest, dict)
        and existing_manifest.get("schema_version") == "newrouge.mvg-integration.v1"
    )
    incumbent_valid = incumbent_present
    incumbent_proposal = None
    if incumbent_present:
        incumbent_proposal = pm._build_incumbent_proposal(root, run_dir, state, existing_manifest)
        incumbent_validation = pm.validate_proposal(root, state, incumbent_proposal)
        incumbent_errors = incumbent_validation["errors"]
        if incumbent_errors:
            incumbent_valid = False
            state["incumbent_rejected"] = incumbent_errors or incumbent_validation.get("formal_blockers", [])
        else:
            incumbent_workspace = run_dir / "incumbent-admission"
            try:
                incumbent_review = pm.run_admission_semantic_gate(
                    root, state, incumbent_proposal, incumbent_workspace,
                    runner=ctx["runner"], timeout_sec=ctx["timeout_sec"],
                    invoke=ctx["invoke_for"](incumbent_workspace, incumbent_workspace / "model-workspace"),
                    review_key="incumbent",
                )
                pm.atomic_json(incumbent_workspace / "semantic-review.json", incumbent_review)
                incumbent_errors = pm.candidate_admission_errors(root, state, incumbent_proposal, incumbent_review)
                incumbent_execution = pm._admission_execution_artifact(incumbent_workspace, "incumbent")
                if incumbent_execution is None:
                    incumbent_errors.append({"code": "incumbent_admission_execution_missing", "path": "semantic-review-execution"})
                else:
                    from _mvg_planning_review import review_execution_errors
                    incumbent_errors.extend(
                        {"code": err, "path": "semantic-review-execution"}
                        for err in review_execution_errors(
                            state, incumbent_proposal, pm.load_json(incumbent_execution, {}), incumbent_review,
                        )
                    )
                if incumbent_errors:
                    incumbent_valid = False
                    state["incumbent_rejected"] = incumbent_errors
            except pm.MVGReviewAttemptBudgetError as exc:
                state["phase"] = "incumbent-admission-execution-blocked"
                state["selection_status"] = "blocked"
                state["admission_stop_reason"] = "incumbent_runner_or_input_failure"
                state["incumbent_rejected"] = [{"code": "incumbent_semantic_runner_failure", "path": str(exc)}]
                pm.atomic_json(run_path, state)
                raise ValueError("MVG incumbent admission stopped on runner/input failure: " + str(exc)) from exc
            except (OSError, RuntimeError, TimeoutError, ValueError, TypeError, json.JSONDecodeError) as exc:
                state["phase"] = "incumbent-admission-execution-blocked"
                state["selection_status"] = "blocked"
                state["admission_stop_reason"] = pm.classify_review_error(exc)
                state["incumbent_rejected"] = [{"code": "incumbent_admission_evidence_invalid", "path": pm._compact_exception_message(exc)}]
                state.setdefault("admission_events", []).append({
                    "candidate": "incumbent", "event": "admission-execution-failed",
                    "error": {"error_type": state["admission_stop_reason"], "error": pm._compact_exception_message(exc)},
                })
                pm.atomic_json(run_path, state)
                raise ValueError("MVG incumbent admission evidence failed validation: " + pm._compact_exception_message(exc)) from exc
    state["incumbent_present"] = incumbent_present
    state["incumbent_valid"] = incumbent_valid
    return incumbent_present, incumbent_valid, incumbent_proposal


def _stage_selection_candidates(
    ctx: dict[str, Any],
    *,
    selection_incumbent_present: bool,
    incumbent_proposal: dict[str, Any] | None,
) -> tuple[Path, dict[str, str], dict[str, Any], str]:
    root, run_dir, run_path, state = ctx["root"], ctx["run_dir"], ctx["run_path"], ctx["state"]
    selection_dir = run_dir / "selection-workspace"
    selection_dir.mkdir(parents=True, exist_ok=True)
    stored_mapping = state.get("selection_anonymous_mapping")
    if (
        isinstance(stored_mapping, dict)
        and set(stored_mapping) == {"A", "B", "C"}
        and set(stored_mapping.values()) == set(pm.MVG_CANDIDATE_LABELS)
    ):
        aliases = {str(k): str(v) for k, v in stored_mapping.items()}
    else:
        shuffled = list(pm.MVG_CANDIDATE_LABELS)
        seed = int(pm.canonical_sha({"analysis_identity_sha256": state["analysis_identity_sha256"], "run_id": ctx["run_id"]}).split(":", 1)[-1][:16], 16)
        random.Random(seed).shuffle(shuffled)
        aliases = dict(zip(("A", "B", "C"), shuffled))
    state["selection_anonymous_mapping"] = dict(aliases)
    state["selection_input_candidates"] = list(state["admitted_candidates"])
    from _mvg_planning_review import review_execution_errors
    for alias, label in aliases.items():
        summary = state.get("candidate_admissions", {}).get(label) or {}
        if summary.get("status") != "admitted":
            raise ValueError(f"selector candidate is not admitted: {label}")
        try:
            source_proposal, review_path, execution_path = pm._bound_admission_artifacts(root, run_dir, summary)
        except (OSError, ValueError) as exc:
            raise ValueError(f"selector candidate workspace is invalid: {label}") from exc
        if not source_proposal.is_file():
            raise ValueError(f"selector candidate proposal is missing: {label}")
        expected_sha = str(summary.get("proposal_sha256") or "")
        if expected_sha and pm.file_sha(source_proposal) != expected_sha:
            raise ValueError(f"selector candidate proposal identity drift: {label}")
        cand_proposal = pm.load_json(source_proposal, {})
        cand_validation = pm.validate_proposal(root, state, cand_proposal)
        if not review_path.is_file() or not execution_path.is_file():
            raise ValueError(f"selector admission proof is incomplete: {label}")
        exp_proof, exp_exec = str(summary.get("proof_sha256") or ""), str(summary.get("execution_sha256") or "")
        if not exp_proof or pm.file_sha(review_path) != exp_proof or not exp_exec or pm.file_sha(execution_path) != exp_exec:
            raise ValueError(f"selector admission proof identity drift: {label}")
        cand_review, cand_exec = pm.load_json(review_path, {}), pm.load_json(execution_path, {})
        cand_errors = pm.candidate_admission_errors(root, state, cand_proposal, cand_review)
        cand_errors.extend(review_execution_errors(state, cand_proposal, cand_exec, cand_review))
        if cand_validation.get("status") != "passed" or cand_validation.get("formal_applicable") is not True:
            cand_errors.append({"code": "candidate_formal_validation_failed", "path": "proposal"})
        if cand_errors:
            raise ValueError(f"selector candidate admission proof is invalid: {label}")
        shutil.copyfile(source_proposal, selection_dir / f"{alias}.json")
    if selection_incumbent_present and incumbent_proposal is not None:
        pm.atomic_json(selection_dir / "D.json", incumbent_proposal)
    candidate_hashes = {
        alias: pm.file_sha(selection_dir / f"{alias}.json")
        for alias in (("A", "B", "C", "D") if selection_incumbent_present else ("A", "B", "C"))
    }
    sel_identity, sel_sha = pm.build_selection_input_identity(
        state["analysis_identity_sha256"], candidate_hashes,
        {label: (state.get("candidate_admissions", {}).get(label) or {}).get("lineage") for label in pm.MVG_CANDIDATE_LABELS},
        incumbent_present=selection_incumbent_present,
    )
    state["selection_input_identity"] = sel_identity
    state["selection_input_sha256"] = sel_sha
    pm.atomic_json(run_path, state)
    return selection_dir, aliases, sel_identity, sel_sha


EXPORTS = ()
