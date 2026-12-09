"""Bind Capability append execution to prepared MVG schemas and evidence."""
from __future__ import annotations

from copy import deepcopy
import json
import re
from pathlib import Path
from typing import Any

import _mvg_capability_generation_schema as _generation_schema
import _mvg_capability_generation_projection as _generation_projection
import _mvg_capability_generation_preflight as _generation_preflight
import _mvg_capability_generation_synthesis as _generation_synthesis
import _mvg_capability_generation_proof as _generation_proof
import _mvg_capability_generation_runtime as _generation_runtime
from _plan_mvg_runtime import _LiveModuleProxy
from _planning_skill_common import atomic_json, canonical_sha, file_sha, load_json, parse_model_json, validate_output_schema
from _mvg_capability_append import PROOF_SCHEMA, run_capability_append, preservation_errors
from _mvg_requirement_routes import FIELD, PROJECTION, membership_schema, memberships, prepared_trace, project_routes
from _mvg_requirement_accounting import (VERIFICATION, EVIDENCE, PROTOCOL_FIELD, PROTOCOL,
    project_accounting, schemas as accounting_schemas, verification_rows, evidence_rows)
from _mvg_evidence_transport import (audit_errors, audit_execution_errors, audit_prompt, audit_schema,
    compact_schema, model_context, plan_errors, plan_transport, restore_chapter5_projection, transport_proof_errors, wire_json)

_M = _LiveModuleProxy()
_M.bind(globals())

APPEND_SCHEMA = "newrouge.mvg-capability-append.v1"
INPUT_LIMIT = 850_000

_TOPOLOGY_ARTIFACT_PREPARED_PATHS = {
    "docs/planning/semantic-topology/source-blocks.v1.json": "source-blocks.v1.json",
    "docs/planning/semantic-topology/semantic-requirements.v1.json": "semantic-requirements.v1.json",
    "docs/planning/semantic-topology/capabilities.v1.json": "capabilities.v1.json",
    "docs/planning/semantic-topology/topology-edges.v1.json": "topology-edges.v1.json",
}


def _topology_artifact_sha(path: Path) -> str:
    """Match the topology validator's newline-independent JSON identity."""
    return _generation_schema._topology_artifact_sha(_M, path)


def _validate_topology_binding(prepared: Path, *, scope: dict[str, Any]) -> tuple[dict[str, Any], set[tuple[str, str]]]:
    """Validate the complete frozen topology authority before deriving a closure."""
    return _generation_schema._validate_topology_binding(_M, prepared, scope=scope)


def capability_scopes(capabilities, semantics, planning_scope, task_statuses=None, *, prepared=None,
                      accepted_requirement_ids=()):
    return _generation_schema.capability_scopes(_M, capabilities, semantics, planning_scope,
                                                task_statuses, prepared=prepared, accepted_requirement_ids=accepted_requirement_ids)


def review_projection(scope, base, proposal):
    return _generation_projection.review_projection(_M, scope, base, proposal)


def seed_proposal(state, prepared):
    return _generation_schema.seed_proposal(_M, state, prepared)


def _runner_schema_without_patterns(value):
    """Remove schema keywords unsupported by the isolated Codex CLI parser."""
    return _generation_schema._runner_schema_without_patterns(_M, value)


def append_output_schema(state, scope, base, prepared, *, evidence_paths=None):
    return _generation_schema.append_output_schema(_M, state, scope,
                                                   base, prepared, evidence_paths=evidence_paths)


def _chapter5_model_projection(chapter5, evidence):
    """Replace only duplicate fingerprint payloads; keep frozen authority intact."""
    return _generation_projection._chapter5_model_projection(_M, chapter5, evidence)


def complete_scope_context(prepared, scope, base, proposal=None, *, scope_schema=None):
    return _generation_projection.complete_scope_context(_M, prepared, scope,
                                                         base, proposal, scope_schema=scope_schema)


def _legacy_complete_scope_context(prepared, scope, base, proposal=None):
    """Rebuild the pre-scoped full-repository projection for historical proofs.

    This deliberately mirrors the frozen baseline behavior, including task-id
    comparisons and ``Path.read_text`` newline normalization.  It is only a
    recovery reader; new requests always use :func:`complete_scope_context`.
    """
    return _generation_projection._legacy_complete_scope_context(_M, prepared, scope, base, proposal)


def bounded_request(prompt, schema):
    return _generation_preflight.bounded_request(_M, prompt, schema)


def evidence_scope_errors(prepared, scope, base, proposal, context):
    """Recompute source selection from frozen authority before trusting admission."""
    return _generation_projection.evidence_scope_errors(_M, prepared, scope, base, proposal, context)


_PREFLIGHT_REQUEST_CACHE = {}


def preflight_runner_payload(attempt_root, attempt, prompt, schema, output_name):
    """Measure the isolated runner's fully wrapped, schema-bearing request."""
    return _generation_preflight.preflight_runner_payload(_M, attempt_root, attempt,
                                                          prompt, schema, output_name)


def preflight_dispatch(runner, *, workspace, prompt_path, output_path, output_schema, timeout_sec):
    """Validate the final sandbox and backend availability without model dispatch."""
    return _generation_preflight.preflight_dispatch(_M, runner, workspace=workspace, prompt_path=prompt_path,
                                                    output_path=output_path, output_schema=output_schema, timeout_sec=timeout_sec)


def dispatch_request_identity(run_dir, runner, *, workspace, prompt_path, output_path, output_schema, attempt):
    """Bind every final sandbox input and runner wrapper before reservation."""
    return _generation_preflight.dispatch_request_identity(_M, run_dir, runner, workspace=workspace,
                                                           prompt_path=prompt_path, output_path=output_path, output_schema=output_schema, attempt=attempt)


def verify_dispatch_receipts(run_dir, calls, *, state=None, check_originals=True):
    """The coordinator owns request and outcome identity; sidecars are projections."""
    return _generation_preflight.verify_dispatch_receipts(_M, run_dir, calls,
                                                          state=state, check_originals=check_originals)


def _compact_task_views(rows):
    """Encode repeated task-view fields once while preserving each exact source row."""
    return _generation_synthesis._compact_task_views(_M, rows)


def synthesis_context(payload, transport):
    """Build a compact model view while retaining complete source text in transport."""
    return _generation_synthesis.synthesis_context(_M, payload, transport)


def machine_validation_issues(validation, scope, proposal):
    """Attach deterministic object addresses without parsing reviewer prose."""
    return _generation_synthesis.machine_validation_issues(_M, validation, scope, proposal)


def repair_scope_errors(old, new, issue, scope=None):
    """Preserve valid increment rows outside the named repair dependency domain."""
    return _generation_synthesis.repair_scope_errors(_M, old, new, issue, scope)


def stage_cost_preflight(path, *, phase, evidence_calls, remaining, future, selector_calls=0,
                         unknown_future_scope_estimate=None):
    """Reject a known impossible stage; unknown future model output is never predicted."""
    return _generation_preflight.stage_cost_preflight(_M, path, phase=phase, evidence_calls=evidence_calls,
                                                      remaining=remaining, future=future, selector_calls=selector_calls, unknown_future_scope_estimate=unknown_future_scope_estimate)


def restore_inspection_cost(candidate_root, context_number, expected):
    """Recover only measured cost from this candidate's exact verified inspection."""
    return _generation_preflight.restore_inspection_cost(_M, candidate_root, context_number, expected)


def generate_append(root, state, candidate_root, *, invoke_factory, before_call, checkpoint,
                    scope_index=None, accepted_seed=None, selected_records=None, cost_budget=None, replacement=None):
    from _b_route_planning_runtime import enabled, generate_append as generate_3b
    if enabled(state):
        return generate_3b(root, state, candidate_root, invoke_factory=invoke_factory, before_call=before_call,
            checkpoint=checkpoint, scope_index=scope_index, accepted_seed=accepted_seed,
            selected_records=selected_records, cost_budget=cost_budget, replacement=replacement)
    import plan_mvg as pm
    from _mvg_planning_review import semantic_review_errors, review_execution_errors
    prepared = candidate_root / "analysis-input"
    from _mvg_input_envelope import validate_envelope
    validate_envelope(root, prepared, state)
    if state.get("formal_ready") is not True:
        raise ValueError("MVG formal generation requires current Chapter 5 readiness")
    capabilities = load_json(prepared / "capabilities.v1.json", {})
    semantics = load_json(prepared / "semantic-requirements.v1.json", {})
    from _capability_input_integrity import task_master_rows, task_master_identity
    task_statuses = {task_master_identity(row): str(row.get("status", "")).lower()
                    for row in task_master_rows(load_json(prepared / "task-master.json", {}))
                    if task_master_identity(row) is not None}
    all_scopes = capability_scopes(capabilities, semantics, state.get("planning_scope"), task_statuses, prepared=prepared)
    scopes = all_scopes
    baseline = load_json(prepared / "existing-manifest.json", None)
    original_seed = seed_proposal(state, prepared)
    seed = original_seed
    prefix = deepcopy(selected_records or [])
    if scope_index is not None:
        if not isinstance(scope_index, int) or not 0 <= scope_index < len(all_scopes):
            raise ValueError("capability_append_scope_index_invalid")
        scopes = [all_scopes[scope_index]]
        if len(prefix) != scope_index or not isinstance(accepted_seed, dict):
            raise ValueError("capability_append_selected_prefix_missing")
        seed = deepcopy(accepted_seed)
        if prefix:
            prefix_proof = admission_proof(state, original_seed, all_scopes[:scope_index], prefix, seed)
            errors = append_proof_errors(state, seed, prefix_proof, semantics,
                                         set(all_scopes[scope_index - 1]["cumulative_requirement_ids"]),
                                         root=root, prepared=prepared)
            if errors:
                raise ValueError("capability_append_selected_prefix_invalid:" + ";".join(errors))
        elif seed != original_seed:
            raise ValueError("capability_append_original_seed_changed")
    if 2 * len(scopes) > pm.MVG_CANDIDATE_INVOCATION_LIMIT:
        raise ValueError("capability_append_budget_insufficient_for_scope:"
                         f"minimum_calls={2 * len(scopes)};limit={pm.MVG_CANDIDATE_INVOCATION_LIMIT}")

    runtime = _generation_runtime.AppendGeneration(
        owner=_M, root=root, state=state, candidate_root=candidate_root, prepared=prepared,
        scopes=scopes, seed=seed, scope_index=scope_index, baseline=baseline, semantics=semantics,
        invoke_factory=invoke_factory, cost_budget=cost_budget, pm=pm, validate_envelope=validate_envelope,
        semantic_review_errors=semantic_review_errors, review_execution_errors=review_execution_errors,
    )
    result = run_capability_append(candidate_root / "capability-append", scopes=scopes, seed=seed,
        identity=state["analysis_identity_sha256"], propose=runtime.request, machine=runtime.machine, semantic=runtime.semantic,
        final_machine=runtime.final_machine,
        invocation_limit=pm.MVG_CANDIDATE_INVOCATION_LIMIT, before_call=before_call, checkpoint=checkpoint,
        repair_check=repair_scope_errors)
    if result["status"] == "admitted":
        proof = result["proof"]
        if scope_index is not None:
            proof = admission_proof(state, original_seed, all_scopes[:scope_index + 1],
                                    prefix + result["records"], result["accepted"])
            errors = append_proof_errors(state, result["accepted"], proof, semantics,
                                         set(scopes[-1]["cumulative_requirement_ids"]), root=root, prepared=prepared)
            if errors:
                raise ValueError("capability_append_combined_proof_invalid:" + ";".join(errors))
            result["proof"] = proof
        execution = {"schema_version": "newrouge.mvg-capability-admission-execution.v1",
                     "analysis_identity_sha256": state["analysis_identity_sha256"],
                     "proposal_sha256": canonical_sha(result["accepted"]), "semantic_review_sha256": canonical_sha(proof),
                     "records_sha256": canonical_sha(proof["records"]), "total_invocations": result["total_invocations"]}
        atomic_json(candidate_root / "proposal.json", result["accepted"])
        atomic_json(candidate_root / "admission-review.json", proof)
        atomic_json(candidate_root / "admission-execution.json", execution)
    return result


def admission_proof(state, seed, scopes, records, proposal):
    return _generation_proof.admission_proof(_M, state, seed, scopes, records, proposal)


def append_proof_errors(state, proposal, proof, semantics, allowed=None, *, root=None, prepared=None,
                        check_originals=True):
    """Revalidate the complete hash-bound chain without a final model call."""
    return _generation_proof.append_proof_errors(_M, state, proposal, proof, semantics,
                                                 allowed, root=root, prepared=prepared, check_originals=check_originals)


def append_execution_errors(state, proposal, execution, proof):
    return _generation_proof.append_execution_errors(_M, state, proposal, execution, proof)
