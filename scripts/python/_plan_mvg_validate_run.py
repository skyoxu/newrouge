"""Delta builder, run validation, input freshness validation, and selection unblocked guard."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _review_map(value: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(value, list):
        return {}
    return {
        str(row.get("id")): row
        for row in value
        if isinstance(row, dict) and str(row.get("id") or "").strip()
    }


def build_delta(existing: dict[str, Any], proposal: dict[str, Any]) -> dict[str, Any]:
    from update_mvg_baseline import _canonical_sha

    if pm.ROUTE_FIELD in proposal:
        errors = pm.route_errors(proposal, [row.get("requirement_id") for row in proposal.get("coverage_table", [])])
        if errors:
            raise ValueError(";".join(errors))

    desired = proposal["manifest_candidate"]
    change_reviews = pm._review_map(proposal.get("change_reviews"))
    retirement_reviews = pm._review_map(proposal.get("retirement_reviews"))

    def ops(kind: str) -> list[dict[str, Any]]:
        old_rows = {str(row["id"]): row for row in existing.get(kind, [])}
        new_rows = {str(row["id"]): row for row in desired.get(kind, [])}
        result = []
        for item_id, old in old_rows.items():
            new = new_rows.get(item_id)
            if new is None:
                review = retirement_reviews.get(item_id, {})
                result.append({
                    "id": item_id,
                    "action": "retire",
                    "reason": str(review.get("reason") or "candidate removes existing obligation"),
                    "authority_ref": review.get("authority_ref"),
                    "authority_review": review.get("authority_review"),
                })
            elif pm.canonical_sha(old) == pm.canonical_sha(new):
                result.append({"id": item_id, "action": "retain", "reason": "unchanged cumulative baseline"})
            else:
                review = change_reviews.get(item_id, {})
                updates = {key: value for key, value in new.items() if key != "id" and old.get(key) != value}
                row = {
                    "id": item_id,
                    "action": "update",
                    "reason": str(review.get("reason") or "planned cumulative update"),
                    "field_updates": updates,
                }
                if review.get("authority_ref"):
                    row["authority_ref"] = review.get("authority_ref")
                if review.get("authority_review"):
                    row["authority_review"] = review.get("authority_review")
                result.append(row)
        for item_id, new in new_rows.items():
            if item_id not in old_rows:
                result.append({
                    "id": item_id,
                    "action": "add",
                    "reason": "new planned cumulative obligation",
                    "value": new,
                })
        return result

    delta = {
        "schema_version": "newrouge.mvg-baseline-delta.v1",
        "expected_manifest_sha256": _canonical_sha(existing),
        "change_plan_sha256": pm.canonical_sha(proposal),
        "flow_operations": ops("flows"),
        "test_operations": ops("tests"),
    }
    old_coverage = existing.get("coverage") or {}
    new_coverage = desired.get("coverage") or {}
    if pm.canonical_sha(old_coverage) != pm.canonical_sha(new_coverage):
        delta["coverage_updates"] = {
            key: value for key, value in new_coverage.items()
            if old_coverage.get(key) != value
        }
        review = proposal.get("coverage_review")
        if isinstance(review, dict):
            delta["authority_ref"] = review.get("authority_ref")
            delta["authority_review"] = review.get("authority_review")
    return delta


def validate(root: Path, *, run_id: str) -> dict[str, Any]:
    try:
        run_path, state = pm._load_run(root, run_id)
    except ValueError as exc:
        # Validation is the diagnostic endpoint.  Preserve a malformed
        # recovery selection as a formal blocker instead of failing before a
        # validation report can be written.  Generation/review/apply continue
        # to fail closed through _load_run.
        if not str(exc).startswith("recovery_selection_checkpoint_invalid:"):
            raise
        run_path = pm._run_dir(root, run_id) / "run.json"
        state = pm.load_json(run_path, {})
        if state.get("schema_version") != pm.RUN_SCHEMA:
            raise
    pm._require_unblocked_selection(state)
    run_dir = run_path.parent
    pm._validate_input_freshness(root, run_dir, state)
    chain_errors = []
    from _mvg_capability_checkpoint import enabled as checkpoint_enabled
    if state.get("recovery") and checkpoint_enabled(state):
        selected = (state.get("capability_selection") or {}).get("selected") or []
        if any(not isinstance(step, dict) or not isinstance(step.get("checkpoint"), dict)
               for step in selected):
            chain_errors.append("selected_chain_invalid:recovery_selection_checkpoint_invalid")
    global_receipt = None
    if (state.get("generation_strategy") == "capability-local-selection.v1"
            and isinstance(state.get("capability_selection"), dict)
            and state.get("capability_selection")):
        from _mvg_capability_selection import verify_published_chain
        try:
            verify_published_chain(root, run_dir, state)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            chain_errors.append("selected_chain_invalid:" + str(exc))
    proposal = pm.load_json(run_dir / "proposal.json", {})
    result = pm.validate_proposal(root, state, proposal)
    from _mvg_planning_review import semantic_review_errors, review_execution_errors
    scope = state.get("planning_scope") if isinstance(state.get("planning_scope"), dict) else None
    review_errors = chain_errors + semantic_review_errors(state, proposal, pm.load_json(run_dir / "semantic-review.json", {}),
        pm.load_json(run_dir / "analysis-input/semantic-requirements.v1.json", {}),
        set(scope.get("requirement_ids", [])) if scope else None, root=root, prepared=run_dir / "analysis-input")
    review_errors.extend(review_execution_errors(state, proposal,
        pm.load_json(run_dir / "semantic-review-execution.json", {}),
        pm.load_json(run_dir / "semantic-review.json", {})))
    if (state.get("generation_strategy") == "capability-local-selection.v1"
            and isinstance(state.get("capability_selection"), dict)
            and state.get("capability_selection")):
        from _mvg_global_audit import verified_audit
        try:
            global_receipt = verified_audit(root, run_dir, state)
            if global_receipt.get("status") != "passed":
                review_errors.append("global_audit_hard_conflicts_or_evidence_gaps")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            review_errors.append("global_audit_invalid:" + str(exc))
    if review_errors:
        result["formal_applicable"] = False
        result["formal_blockers"].extend(review_errors)
    expected_manifest = proposal.get("manifest_candidate", {})
    if result["status"] == "passed":
        baseline = run_dir / "analysis-input/existing-manifest.json"
        if baseline.is_file():
            existing = pm.load_json(baseline, {})
            delta = pm.build_delta(existing, proposal)
            pm.atomic_json(run_dir / "delta.json", delta)
            from update_mvg_baseline import apply_delta
            try:
                expected_manifest = apply_delta(existing, delta, root=root, validate_final=True)
                result["delta_status"] = "passed"
            except ValueError as exc:
                result["delta_status"] = "blocked"
                result.setdefault("errors", []).append(str(exc))
                result["status"] = "blocked"
        else:
            result["delta_status"] = "not_applicable_initial_manifest"
    from _mvg_planning_completion import FIELD, build_report
    result[FIELD] = build_report(root, run_dir, state, proposal, result, global_receipt, expected_manifest)
    result["planning_complete"] = result[FIELD]["planning_complete"]
    pm.atomic_json(run_dir / "validation.json", result)
    state["phase"] = "validated" if result["planning_complete"] is True else "validation-blocked"
    pm.atomic_json(run_path, state)
    return result


def _validate_input_freshness(root: Path, run_dir: Path, state: dict[str, Any], *, check_originals=True) -> None:
    from _b_route_planning_runtime import enabled, validate_input
    if enabled(state):
        return validate_input(root, run_dir, state, check_originals=check_originals)
    prepared_index = pm.load_json(run_dir / "analysis-input/analysis-index.json", {})
    for key in ("checkpoint_strategy", "checkpoint_schema_version", "planning_completion_protocol"):
        if prepared_index.get(key) != state.get(key):
            pm.atomic_json(run_dir / "input-freshness.json", {"status": "blocked", "run_id": state.get("run_id"),
                "analysis_identity_sha256": state.get("analysis_identity_sha256"), "drift": ["run:" + key]})
            raise ValueError("MVG checkpoint protocol changed after prepare: " + key)
    prepared_strategy = prepared_index.get("generation_strategy")
    if prepared_strategy is not None and prepared_strategy != state.get("generation_strategy"):
        pm.atomic_json(run_dir / "input-freshness.json", {"status": "blocked", "run_id": state.get("run_id"),
            "analysis_identity_sha256": state.get("analysis_identity_sha256"),
            "drift": ["run:generation_strategy"]})
        raise ValueError("MVG generation strategy changed after prepare")
    # Preserve validation for runs created before the input-envelope schema.
    # New runs carry input_envelope_sha256 and must use the stricter validator.
    index = pm.load_json(run_dir / "analysis-input/analysis-index.json", {})
    requires_envelope = (
        "input_envelope_sha256" in state or "input_envelope" in index
    )
    if not isinstance(index.get("input_envelope"), dict) and requires_envelope:
        from _mvg_input_envelope import validate_envelope
        validate_envelope(root, run_dir / "analysis-input", state, check_originals=check_originals)
        return
    if not isinstance(index.get("input_envelope"), dict) and not requires_envelope:
        identity = index.get("analysis_identity_sha256")
        canonical_index = dict(index)
        canonical_index.pop("analysis_identity_sha256", None)
        canonical_index.pop("repository_identity", None)
        if pm.canonical_sha(canonical_index) != identity or identity != state.get("analysis_identity_sha256"):
            raise ValueError("MVG prepared analysis identity changed")
        authority = index.get("authority_inputs")
        if not isinstance(authority, dict) or not authority:
            raise ValueError("MVG original authority identity is incomplete; prepare again")
        drift = []
        for rel, expected in authority.items() if check_originals else []:
            path = pm.repo_path(root, rel)
            actual = pm.normalized_file_sha(path) if path.is_file() else None
            if actual != expected and (pm.file_sha(path) if path.is_file() else None) != expected:
                drift.append(rel)
        for rel, expected in (index.get("files") or {}).items():
            path = pm.repo_path(run_dir / "analysis-input", rel)
            if not path.is_file() or pm.file_sha(path) != expected:
                drift.append("analysis-input/" + rel)
        if check_originals:
            pm.atomic_json(run_dir / "input-freshness.json", {
                "status": "blocked" if drift else "current", "drift": sorted(set(drift))})
        if drift:
            raise ValueError("MVG input drift: " + ",".join(sorted(set(drift))))
        return
    from _mvg_input_envelope import validate_envelope
    validate_envelope(root, run_dir / "analysis-input", state, check_originals=check_originals)


def _require_unblocked_selection(state: dict[str, Any]) -> None:
    """Historical proposal files cannot override a blocked selection gate."""
    if state.get("selection_status") == "blocked":
        raise ValueError(str(state.get("selection_block_reason") or "MVG selection is blocked"))

EXPORTS = ('_review_map', 'build_delta', 'validate', '_validate_input_freshness', '_require_unblocked_selection',)
