"""Verification scope scope payload."""

from __future__ import annotations

from typing import Any


def _make_verification_scope_payload(
    _owner, operation, input_digest, task_inputs, proof, tasks, plans, flows, manifests,
    cumulative, delta, boundary, authority_refs, impact_binding, obligations, classifications,
    plan_view, applied, gaps, closable,
):
    result: dict[str, Any] = {
        "schema_version": _owner.SCHEMA,
        "ok": True,
        "status": "scope_built",
        "operation": operation,
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "generated_at": _owner._now(),
        "scope_id": "",
        "input_set_digest": input_digest,
        "task_input_set_digests": task_inputs,
        "request": {
            "change_roots": [{"kind": r["kind"], "id": r["id"]} for r in proof["change_roots"]],
            "impact_manifest_paths": sorted(proof.get("manifest_paths_filter") or []),
            "in_scope_task_ids": list(tasks),
            "in_scope_plan_ids": list(plans),
            "in_scope_flow_ids": list(flows),
            "manifest_paths": list(manifests),
            "cumulative_baseline_manifests": list(cumulative),
            "scope_delta": _owner.copy.deepcopy(delta),
        },
        "delivery_boundary": boundary,
        "authority_refs": authority_refs,
        "change_roots": [{"kind": r["kind"], "id": r["id"]} for r in proof["change_roots"]],
        "impact_binding": impact_binding,
        "obligations": obligations,
        "flow_classifications": classifications,
        "execution_plan": plan_view,
        "applied_delta_changes": applied,
        "blocking_gaps": gaps,
        "scope_status": "executable_ready" if closable else "blocked_incomplete_or_broken",
        "scope_closable": closable,
        "all_current_obligations_executable": closable,
        "diagnostics": [],
        "report_path": None,
        "metrics": {},
        **_owner.INVARIANT_FLAGS,
    }
    _owner._seal(result)
    _owner.schema_resources.validate(result, _owner.SCHEMA, auxiliary=True)
    return result
