"""Journal accounting and frozen authority validation before MVG apply resume."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _validate_journal_envelope_and_proposal(
    root: Path,
    run_dir: Path,
    prepared: Path,
    state: dict[str, Any],
    journal: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], set[str]]:
    from _mvg_planning_review import review_execution_errors, semantic_review_errors
    from _mvg_requirement_accounting import boundary_errors, verification_rows
    from _mvg_requirement_routes import authority_ids

    index = pm.load_json(prepared / "analysis-index.json", {})
    if journal.get("schema_version") != "newrouge.planning-apply-journal.v1" or journal.get("status") not in {"pending", "complete"}:
        raise ValueError("MVG journal accounting transaction invalid")
    if not isinstance(index, dict) or not isinstance(index.get("authority_inputs"), dict) or journal.get("authority_inputs") != index["authority_inputs"]:
        raise ValueError("MVG journal accounting authority binding invalid")
    if "input_envelope" in index or "input_envelope_sha256" in state:
        from _mvg_input_envelope import validate_envelope
        validate_envelope(root, prepared, state, check_originals=False)
    else:
        original = {k: v for k, v in index.items() if k not in {"analysis_identity_sha256", "repository_identity"}}
        if pm.canonical_sha(original) != state.get("analysis_identity_sha256"):
            raise ValueError("MVG journal prepared analysis identity changed")
        for relative, expected in index.get("files", {}).items():
            path = pm.repo_path(prepared, relative)
            if not path.is_file() or pm.file_sha(path) != expected:
                raise ValueError("MVG journal prepared evidence changed:" + relative)
    proposal = pm.load_json(run_dir / "proposal.json", {})
    semantics = pm.load_json(prepared / "semantic-requirements.v1.json", {})
    capabilities = pm.load_json(prepared / "capabilities.v1.json", {})
    if (
        not isinstance(proposal, dict) or not isinstance(semantics, dict)
        or not isinstance(semantics.get("requirements"), list)
        or not isinstance(capabilities, dict) or not isinstance(capabilities.get("capabilities"), list)
        or any(not isinstance(row, dict) for row in semantics["requirements"])
        or any(not isinstance(row, dict) or not isinstance(row.get("requirement_ids"), list) for row in capabilities["capabilities"])
    ):
        raise ValueError("MVG journal accounting frozen object invalid")
    required = authority_ids(semantics, capabilities)
    scope = state.get("planning_scope")
    if isinstance(scope, dict):
        required &= set(scope.get("requirement_ids", []))
    errors = boundary_errors(proposal, required, root=root, prepared=prepared, check_originals=False)
    if proposal.get("planning_status") != "ready_for_validation":
        errors.append("planning_status_not_ready")
    if not isinstance(proposal.get("gaps"), list) or proposal["gaps"]:
        errors.append("unresolved_planning_gaps")
    errors += [
        "requirement_source_gap:" + str(row.get("requirement_id"))
        for row in verification_rows(proposal)
        if isinstance(row, dict) and row.get("disposition") == "source_gap"
    ]
    if proposal.get("schema_version") != pm.PROPOSAL_SCHEMA or proposal.get("analysis_identity_sha256") != state.get("analysis_identity_sha256"):
        errors.append("journal_proposal_identity_invalid")
    review_doc = pm.load_json(run_dir / "semantic-review.json", {})
    errors += semantic_review_errors(state, proposal, review_doc, semantics, required, root=root, prepared=prepared, check_originals=False)
    errors += review_execution_errors(state, proposal, pm.load_json(run_dir / "semantic-review-execution.json", {}), review_doc)
    if errors:
        raise ValueError("MVG journal accounting invalid:" + ";".join(errors))
    return index, proposal, required


def _validate_journal_targets_and_result(
    state: dict[str, Any],
    index: dict[str, Any],
    journal: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], str]:
    from _mvg_requirement_accounting import PROTOCOL, PROTOCOL_FIELD

    result = journal.get("result")
    entries = journal.get("entries")
    expected_trace = (pm.FORMAL_TRACE_ROOT / (str(state["run_id"]) + ".json")).as_posix()
    expected_manifest = state.get("manifest_path")
    if (
        not isinstance(result, dict) or not isinstance(entries, list) or len(entries) != 2
        or any(not isinstance(row, dict) or not isinstance(row.get("path"), str) or not isinstance(row.get("payload"), dict) for row in entries)
        or {row["path"] for row in entries} != {expected_trace, expected_manifest}
        or result.get("trace_path") != expected_trace or result.get("manifest_path") != expected_manifest
    ):
        raise ValueError("MVG journal accounting target binding invalid")
    if (
        result.get("status") != "applied" or not isinstance(result.get("manifest_sha256"), str)
        or not isinstance(result.get("post_apply_task_readiness"), list)
        or any(not isinstance(row, dict) for row in result["post_apply_task_readiness"])
        or not isinstance(result.get("handoff_review_required_tasks"), list)
        or any(not isinstance(task, str) for task in result["handoff_review_required_tasks"])
        or ("planning_complete" in result and result["planning_complete"] is not True)
        or ("runtime_verified" in result and result["runtime_verified"] is not False)
        or ("chapter6_ready" in result and result["chapter6_ready"] is not False)
    ):
        raise ValueError("MVG journal accounting result invalid")
    if index.get(PROTOCOL_FIELD) == PROTOCOL and any(
        result.get(field) is not expected
        for field, expected in (("planning_complete", True), ("runtime_verified", False), ("chapter6_ready", False))
    ):
        raise ValueError("MVG journal accounting result protocol fields missing")
    if any(
        row.get("mutable_json_keys_after_complete", [])
        not in ([], ["handoff_bindings"] if row["path"] == expected_trace else [])
        for row in entries
    ):
        raise ValueError("MVG journal accounting mutable target binding invalid")
    targets = {row["path"]: row["payload"] for row in entries}
    return result, targets[expected_trace], targets[expected_manifest], str(expected_manifest)


def _validate_apply_accounting(
    root: Path,
    run_dir: Path,
    state: dict[str, Any],
    journal: dict[str, Any],
) -> None:
    """Validate frozen accounting and bind both transaction payloads before writes."""
    from _mvg_planning_completion import (
        FIELD,
        PROTOCOL as COMPLETION_PROTOCOL,
        PROTOCOL_FIELD as COMPLETION_PROTOCOL_FIELD,
        bound_report,
    )
    from _mvg_requirement_accounting import PROTOCOL, PROTOCOL_FIELD, boundary_errors, freeze_accounting_sources

    prepared = run_dir / "analysis-input"
    index, proposal, required = _validate_journal_envelope_and_proposal(root, run_dir, prepared, state, journal)
    result, trace, manifest, expected_manifest = _validate_journal_targets_and_result(state, index, journal)
    report = trace.get(FIELD)
    required_report = index.get(COMPLETION_PROTOCOL_FIELD) == COMPLETION_PROTOCOL or report is not None or FIELD in result
    if required_report:
        validation = pm.load_json(run_dir / "validation.json", {})
        if (
            report is None or result.get(FIELD) != report or validation.get(FIELD) != report
            or bound_report(trace, manifest, expected_manifest).get("planning_complete") is not True
            or report.get("binding", {}).get("audit_ref") != state.get("global_audit")
        ):
            raise ValueError("MVG journal final completion binding invalid")
    errors = boundary_errors(trace, required, root=root, prepared=prepared, check_originals=False)
    projected = (
        pm.project_routes(proposal)
        if "requirement_route_memberships" in trace or index.get("requirement_routes_protocol") is not None
        else deepcopy(proposal)
    )
    if any(trace.get(key) != value or key not in trace for key, value in projected.items()):
        errors.append("journal_trace_proposal_binding_invalid")
    baseline = pm.load_json(prepared / "existing-manifest.json", None)
    if baseline is not None:
        from update_mvg_baseline import apply_delta
        delta = pm.build_delta(baseline, proposal)
        if pm.load_json(run_dir / "delta.json", None) != delta:
            errors.append("journal_delta_proposal_binding_invalid")
        expected = apply_delta(baseline, delta, root=root, validate_final=True)
    else:
        expected = proposal.get("manifest_candidate")
    digest = pm.text_sha(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    if (
        manifest != expected
        or trace.get("applied_manifest_candidate") != manifest
        or trace.get("applied_manifest_path") != expected_manifest
        or trace.get("applied_manifest_sha256") != digest
        or result.get("manifest_sha256") != digest
    ):
        errors.append("journal_manifest_proposal_binding_invalid")
    if index.get(PROTOCOL_FIELD) == PROTOCOL:
        if trace.get(PROTOCOL_FIELD) != PROTOCOL:
            errors.append("journal_accounting_protocol_changed")
        if trace.get("requirement_accounting_sources") != freeze_accounting_sources(proposal, prepared)["requirement_accounting_sources"]:
            errors.append("journal_accounting_sources_binding_invalid")
    if errors:
        raise ValueError("MVG journal accounting invalid:" + ";".join(errors))


EXPORTS = ("_validate_apply_accounting",)
