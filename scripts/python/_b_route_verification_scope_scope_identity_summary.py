"""Verification scope scope identity summary."""

from __future__ import annotations

from typing import Any


def _summarize_scope_obligations(_owner, ctx, builder, scope):
    records = [builder.obligations[k] for k in sorted(builder.obligations)]
    plan_view = _owner._execution_plan(records)
    classifications = _owner._flow_classifications(records, scope["flows"])
    obligations = [_owner._finalize_obligation(rec) for rec in records]
    gaps = sorted(ctx.gaps, key=lambda g: (g["entity"], g["reason"]))
    open_current = [o for o in obligations if o["tier"] in _owner.CURRENT_TIERS and o["status"] in _owner.OPEN_STATUSES]
    closable = not open_current and not gaps
    return plan_view, classifications, obligations, gaps, closable


def _bind_scope_inputs(_owner, ctx, proof, scope, task_inputs, delta_refs):
    def descriptor(rel: str) -> dict[str, Any]:
        m = ctx.manifests[rel]
        return {"manifest_id": m["mvg_id"], "path": rel, "manifest_sha256": m["sha256"], "roles": sorted(m["roles"])}

    active_refs = [descriptor(r) for r in sorted(ctx.manifests) if "active" in ctx.manifests[r]["roles"]]
    baseline_refs = [descriptor(r) for r in sorted(ctx.manifests) if "baseline" in ctx.manifests[r]["roles"]]
    boundary = {
        "in_scope_plan_ids": sorted(scope["plans"]),
        "in_scope_task_ids": sorted(scope["tasks"]),
        "in_scope_flow_ids": sorted(scope["flows"]),
        "in_scope_requirement_ids": sorted(scope["requirements"]),
        "baseline_manifest_refs": sorted(r["path"] for r in baseline_refs),
        "active_manifest_refs": sorted(r["path"] for r in active_refs),
    }
    impact_binding = {
        "impact_proof_id": proof["impact_proof_id"],
        "impact_input_digest": proof["impact_input_digest"],
        "partition_digests": dict(sorted(proof["partition_digests"].items())),
        "conservative_expanded": bool(proof["conservative_expanded"]),
        "unknown_items": [{k: (u.get(k) if type(u.get(k)) is str and u.get(k).strip() else None)
                           for k in ("entity", "reason", "owning_stage", "authority_ref", "partition_key")}
                          for u in proof.get("unknown_items") or [] if type(u) is dict],
        "expansion_reasons": [r for r in proof.get("expansion_reasons") or [] if type(r) is str and r.strip()],
        "transitive_summary": {
            "flows": len(proof.get("impacted_flows") or []), "tasks": len(proof.get("impacted_tasks") or []),
            "tests": len(proof.get("impacted_tests") or []),
            "requirements": len(proof.get("impacted_requirements") or []),
            "obligations": len(proof.get("impacted_obligations") or []),
            "other_verification": len(proof.get("other_verification_sinks") or []),
            "implementation_objects": len(proof.get("impacted_implementation_objects") or []),
        },
    }
    authority_refs = {
        "plan_refs": _owner.copy.deepcopy(ctx.plan_refs),
        "binding_refs": _owner.copy.deepcopy(ctx.binding_refs),
        "manifest_refs": active_refs,
        "cumulative_baseline_refs": baseline_refs,
        "governed_delta_refs": delta_refs,
    }
    input_digest = _owner.codec.canonical_digest({
        "task_input_set_digests": [[t["task_id"], t["input_set_digest"]] for t in task_inputs],
        "impact_input_digest": proof["impact_input_digest"],
        "manifests": [[r, ctx.manifests[r]["sha256"]] for r in sorted(ctx.manifests)],
        "plans": [[p, ctx.plans[p]["raw_digest"]] for p in sorted(ctx.plans)],
        "bindings": [[b["path"], b["raw_digest"]] for b in sorted(ctx.binding_docs, key=lambda b: b["path"])],
        "delivery_boundary": boundary,
        "governed_delta_refs": delta_refs,
    })
    return boundary, impact_binding, authority_refs, input_digest
