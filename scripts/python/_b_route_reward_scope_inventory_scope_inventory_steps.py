"""Scope inventory steps."""

from __future__ import annotations

def _read_live_scope_inventory(_owner, root_resolved, diagnostics, norm_baseline_rel):
    git_live = _owner._capture_live_git_identity(root_resolved)
    post_adoption_ctx = _owner._detect_post_adoption_context(root_resolved, diagnostics)
    decoupling_allowed = bool(
        post_adoption_ctx.get("active")
        and post_adoption_ctx.get("governed_b_task_ids")
        and _owner._committed_baseline_proves_historical_coupling(
            root_resolved,
            norm_baseline_rel or _owner.DEFAULT_BASELINE_PATH,
        )
    )
    file_digests, raw_map, parsed_json = _owner._read_tracked_files(root_resolved, diagnostics)
    source_set_audit = _owner._audit_source_set(parsed_json, diagnostics)
    reuse_gap_map = _owner._audit_ac1_reuse_gap_map(root_resolved, parsed_json, file_digests, diagnostics)
    replacement_boundary = _owner._audit_ac2_replacement_boundary(
        raw_map,
        diagnostics,
        post_adoption_decoupling_allowed=decoupling_allowed,
    )
    scope_guardrails = _owner._audit_ac3_scope_guardrails(parsed_json, raw_map, diagnostics)
    pre_task_proof = _owner._audit_ac4_pre_task_proof(
        root_resolved,
        parsed_json,
        diagnostics,
        post_adoption_ctx=post_adoption_ctx,
    )
    adopted_3b_plan_hits = _owner._scan_adopted_3b_plans(root_resolved, diagnostics)
    contract_reuse_audit = _owner._audit_ac5_contract_reuse(raw_map, diagnostics)

    live_payload_core = {
        "source_set_audit": source_set_audit,
        "reuse_gap_map": reuse_gap_map,
        "replacement_boundary": replacement_boundary,
        "scope_guardrails": scope_guardrails,
        "pre_task_proof": pre_task_proof,
        "contract_reuse_audit": contract_reuse_audit,
    }
    deterministic_baseline = _owner.build_committed_baseline(live_payload_core)
    return git_live, post_adoption_ctx, source_set_audit, reuse_gap_map, replacement_boundary, scope_guardrails, pre_task_proof, adopted_3b_plan_hits, contract_reuse_audit, deterministic_baseline
