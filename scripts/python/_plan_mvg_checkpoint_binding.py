"""Apply checkpoint projection/binding and insufficient-candidate selection blocker."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _apply_checkpoint_projection(state: dict[str, Any]) -> dict[str, Any]:
    projection = {key: deepcopy(state.get(key)) for key in (
        "run_id", "analysis_identity_sha256", "generation_strategy", "checkpoint_strategy",
        "checkpoint_schema_version", "capability_selection", "selected_admission_review",
        "selection_status", "selected_candidate")}
    if "planning_completion_protocol" in state:
        projection.update({key: deepcopy(state.get(key)) for key in ("planning_completion_protocol", "manifest_path")})
    projection.update({key: deepcopy(state[key]) for key in (
        "global_audit", "global_conflict_report", "reopen_history", "reopen_contexts") if key in state})
    return projection


def _freeze_apply_checkpoint_binding(root: Path, run_dir: Path, state: dict[str, Any]) -> dict[str, Any] | None:
    """Freeze selected authority in the same atomic write as the apply journal."""
    import hashlib
    from _mvg_capability_checkpoint import enabled
    if not enabled(state):
        return None
    from _mvg_capability_selection import verify_published_chain, candidate_root
    verify_published_chain(root, run_dir, state)
    evidence = {}

    def bind(path: Path, expected: str | None = None, *, canonical: bool = False) -> None:
        resolved = path.resolve()
        if not resolved.is_relative_to(run_dir.resolve()) or not resolved.is_file():
            raise ValueError("MVG checkpoint journal evidence missing: " + str(path))
        raw = resolved.read_bytes()
        raw_sha = "sha256:" + hashlib.sha256(raw).hexdigest()
        actual = pm.canonical_sha(json.loads(raw.decode("utf-8"))) if canonical else raw_sha
        if expected is not None and actual != expected:
            raise ValueError("MVG checkpoint journal evidence changed: " + str(path))
        evidence[resolved.relative_to(root.resolve()).as_posix()] = raw_sha

    selected = state["selected_admission_review"]
    bind(run_dir / "proposal.json", selected["proposal_sha256"], canonical=True)
    bind(pm.repo_path(root, selected["path"]), selected["proof_sha256"])
    bind(pm.repo_path(root, selected["execution_path"]), selected["execution_sha256"])
    from _mvg_global_audit import historical_states
    for saved in [state] + historical_states(run_dir, state):
        saved_review = saved.get("selected_admission_review")
        if saved_review:
            bind(pm.repo_path(root, saved_review["path"]), saved_review["proof_sha256"])
            bind(pm.repo_path(root, saved_review["execution_path"]), saved_review["execution_sha256"])
        for step in saved["capability_selection"]["selected"]:
            pointer = step["checkpoint"]
            bind(pm.repo_path(run_dir, pointer["path"]), pointer["payload_sha256"], canonical=True)
            if step.get("kind") == "adoption":
                bind(pm.repo_path(run_dir, step["receipt_path"]), step["receipt_sha256"])
                continue  # Original source chain is independently reverified by adoption replay.
            for name in ("selection", "receipt"):
                bind(pm.repo_path(run_dir, step[name + "_path"]), step[name + "_sha256"])
            comparison = pm.repo_path(run_dir, step["receipt_path"]).parent
            bind(comparison / "accepted-seed.json", step["input_identity"]["base_sha256"], canonical=True)
            for alias, label in step["aliases"].items():
                admission = step["admissions"][label]
                proposal = pm.repo_path(run_dir, admission["proposal_path"])
                bind(comparison / (alias + ".json"), pm.canonical_sha(pm.load_json(proposal)), canonical=True)
            for label, admission in step["admissions"].items():
                for name in ("proposal", "proof", "execution"):
                    bind(pm.repo_path(run_dir, admission[name + "_path"]), admission[name + "_sha256"])
                bind(pm.repo_path(run_dir, admission["workspace"]) / "capability-append/append-ledger.json")
                bind(candidate_root(run_dir, label, admission.get("generation", 1)) / "lineage-execution.json")
        for key in ("global_audit", "global_conflict_report"):
            pointer = saved.get(key)
            if pointer:
                bind(pm.repo_path(run_dir, pointer["path"]), pointer["sha256"])
        for call in saved["capability_selection"].get("calls", []):
            request = call.get("request_identity")
            if request:
                for path in pm.repo_path(run_dir, request["workspace"]).rglob("*"):
                    if path.is_file():
                        bind(path)
                outcome = run_dir / "dispatch-receipts" / f"dispatch-{call['number']}.json"
                if outcome.is_file():
                    bind(outcome)
    for history in state.get("reopen_history", []):
        bind(pm.repo_path(run_dir, history["path"]), history["sha256"])
        bind(pm.repo_path(run_dir, history["plan"]["path"]), history["plan"]["sha256"])
    for prepared in run_dir.rglob("analysis-input"):
        if prepared.is_dir():
            for path in prepared.rglob("*"):
                if path.is_file():
                    bind(path)
    for name in ("semantic-review.json", "semantic-review-execution.json", "validation.json", "delta.json"):
        path = run_dir / name
        if path.is_file():
            bind(path)
    projection = pm._apply_checkpoint_projection(state)
    return {"schema_version": "newrouge.mvg-apply-checkpoint-binding.v1", "projection": projection,
        "projection_sha256": pm.canonical_sha(projection), "evidence": evidence}


def _validate_apply_checkpoint_binding(root: Path, run_dir: Path, state: dict[str, Any], journal: dict[str, Any]) -> None:
    """Check frozen run evidence without rejecting the journal's own output writes."""
    binding = journal.get("result", {}).get("_mvg_checkpoint_binding")
    index = pm.load_json(run_dir / "analysis-input/analysis-index.json", {})
    required = (state.get("checkpoint_strategy") is not None or index.get("checkpoint_strategy") is not None)
    if binding is None:
        if required:
            raise ValueError("MVG checkpoint journal binding missing")
        return
    if (not isinstance(binding, dict)
            or binding.get("schema_version") != "newrouge.mvg-apply-checkpoint-binding.v1"
            or binding.get("projection_sha256") != pm.canonical_sha(binding.get("projection"))
            or binding.get("projection") != pm._apply_checkpoint_projection(state)
            or not isinstance(binding.get("evidence"), dict) or not binding["evidence"]):
        raise ValueError("MVG checkpoint journal binding changed")
    for relative, expected in binding["evidence"].items():
        path = pm.repo_path(root, relative)
        if (not path.is_relative_to(run_dir.resolve()) or not path.is_file() or pm.file_sha(path) != expected):
            raise ValueError("MVG checkpoint journal evidence changed: " + relative)


def _block_selection_for_insufficient_admitted_candidates(
    run_dir: Path, state: dict[str, Any], results: list[dict[str, Any]]
) -> None:
    """Persist the explicit selection gate when three candidates are unavailable."""
    admitted = []
    for row in results:
        label = str(row.get("label") or "")
        if row.get("admitted") and label in pm.MVG_CANDIDATE_LABELS and label not in admitted:
            admitted.append(label)
    reason = "selection_blocked_insufficient_admitted_candidates"
    state.update(
        phase="selection-blocked-insufficient-admitted-candidates",
        selection_status="blocked",
        selection_block_reason=reason,
        admitted_candidates=admitted,
        retired_candidates=[str(row.get("label")) for row in results if not row.get("admitted")],
    )
    for field in ("selected_candidate", "selection_alias", "selection_path", "selection_receipt",
                  "selection_input_candidates", "selection_input_identity", "selection_input_sha256",
                  "selection_execution", "selected_admission_review", "selection_incumbent_path",
                  "selection_incumbent_status", "selection_schema", "model_execution"):
        state.pop(field, None)
    execution_path = run_dir / "model-execution.json"
    try:
        receipt = pm.load_json(execution_path, {}) if execution_path.is_file() else {}
    except (OSError, ValueError, UnicodeError) as exc:
        receipt = {"previous_receipt_error": pm._compact_exception_message(exc)}
    if not isinstance(receipt, dict):
        receipt = {}
    for field in ("selected_candidate", "selected_alias", "selection_status", "selection_error"):
        receipt.pop(field, None)
    receipt.update({
        "schema_version": "newrouge.mvg-planning-model-execution.v1",
        "backend": state.get("model_backend") or receipt.get("backend"),
        "candidate_attempts": state.get("candidate_attempts", {}),
        "selection_status": "blocked",
        "selection_error": reason,
        "admitted_candidates": admitted,
        "required_admitted_candidates": len(pm.MVG_CANDIDATE_LABELS),
        "candidate_count": len(results),
        "candidate_failures": {
            str(row.get("label")): row.get("summary") or row.get("error")
            for row in results if not row.get("admitted")
        },
    })
    pm.atomic_json(execution_path, receipt)
    pm.atomic_json(run_dir / "run.json", state)
    detail = ("; MVG candidate replacement budget exhausted"
              if state.get("admission_stop_reason") == "replacement_round_budget_exhausted" else "")
    raise ValueError(
        f"{reason}: expected {len(pm.MVG_CANDIDATE_LABELS)} admitted candidates, got {len(admitted)}{detail}"
    )

EXPORTS = ('_apply_checkpoint_projection', '_freeze_apply_checkpoint_binding', '_validate_apply_checkpoint_binding', '_block_selection_for_insufficient_admitted_candidates',)
