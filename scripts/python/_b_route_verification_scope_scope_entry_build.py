"""Verification scope scope entry build."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_verification_scope_scope_identity_summary as _scope_identity_summary
import _b_route_verification_scope_scope_payload as _scope_payload


def _build_scope(
    _owner, root_path: Path, *, change_roots: Any, impact_proof: Any,
    impact_manifest_paths: list[str] | None, tasks: list[int], plans: list[str], flows: list[str],
    manifests: list[str], cumulative: list[str], delta: dict[str, Any] | None, operation: str,
    delta_path: str | None,
) -> dict[str, Any]:
    proof_filter: list[str] = []
    if impact_proof is not None and (change_roots is None or change_roots == []):
        impact_proof = _owner.closure._load_proof(root_path, impact_proof)
        declared = impact_proof.get("manifest_paths_filter") if type(impact_proof) is dict else None
        if type(declared) is list and all(type(p) is str and p.strip() for p in declared):
            proof_filter = _owner._normalize_manifests(root_path, declared, "impact proof manifest")
    if impact_manifest_paths is None:
        impact_manifest_paths = sorted(set(manifests) | set(cumulative) | set(proof_filter))
    # The exact manifest set of the impact proof is loaded so --impact-proof and --change-root agree on scope_id.
    manifests = sorted(set(manifests) | (set(proof_filter) - set(cumulative)))
    proof = _owner._resolve_impact(root_path, change_roots=change_roots, impact_proof=impact_proof,
                            impact_manifest_paths=impact_manifest_paths)
    ctx = _owner._Ctx(root_path)
    _owner._load_records(ctx)
    _owner._load_manifests(ctx, manifests, cumulative)
    index = _owner._Index()
    _owner._index_manifests(ctx, index)
    _owner._index_records(ctx, index)
    _owner._guard_reclassification(ctx, index)
    scope = _owner._delivery_scope(ctx, index, tasks, plans, flows)
    builder = _owner._Builder(ctx, index, proof, scope)
    builder.build_other_verification()
    candidate_flows = builder.candidate_flows() | builder.linked_mvg_flows()
    builder.build_tests(candidate_flows)
    builder.build_flows_without_tests(candidate_flows)
    builder.build_binding_obligations(candidate_flows)
    builder.build_impl_objects()
    applied, delta_refs = _owner._apply_delta(ctx, index, builder, delta, delta_path)
    builder.build_manual(candidate_flows | {f for o in builder.obligations.values() for f in o["flow_ids"]})
    task_inputs = _owner._task_input_sets(ctx, tasks)
    for item in task_inputs:
        tid = item["task_id"]
        if item["route"] == "B" and tid not in index.mapping_flows_by_task and tid not in index.mapping_reqs_by_task:
            ctx.gap(f"task:{tid}", "missing_stage5_binding")
    for fid in flows:
        owner = index.plan_flow_owner.get(fid)
        if owner and owner[0] not in ctx.bindings:
            ctx.gap(f"flow:{fid}", "missing_stage5_binding")

    plan_view, classifications, obligations, gaps, closable = _scope_identity_summary._summarize_scope_obligations(_owner,
        ctx, builder, scope,
    )
    boundary, impact_binding, authority_refs, input_digest = _scope_identity_summary._bind_scope_inputs(_owner,
        ctx, proof, scope, task_inputs, delta_refs,
    )
    return _scope_payload._make_verification_scope_payload(_owner,
        operation, input_digest, task_inputs, proof, tasks, plans, flows, manifests, cumulative, delta,
        boundary, authority_refs, impact_binding, obligations, classifications, plan_view, applied, gaps, closable,
    )
