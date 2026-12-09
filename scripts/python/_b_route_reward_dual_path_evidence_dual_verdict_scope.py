"""Dual verdict scope."""

from __future__ import annotations

def _check_dual_scope_tiers(_owner, diagnostics, env, loaded_scope):
    scope_tiers_found: set[str] = set()
    if loaded_scope is not None:
        sc_rel, sc_doc = loaded_scope
        if sc_doc.get("schema_version") != "newrouge.b-route-verification-scope.v1" or sc_doc.get("ok") is not True:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.SCHEMA_MISMATCH, _owner.codec.Stage.SCHEMA, sc_rel, "valid VerificationScope with ok=true", sc_doc.get("schema_version"), sc_rel))
        if sc_doc.get("scope_id") != env.get("scope_id") or sc_doc.get("input_set_digest") != env.get("scope_input_set_digest"):
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.DIGEST_MISMATCH,
                _owner.codec.Stage.CONTENT,
                sc_rel,
                {"scope_id": env.get("scope_id"), "input_set_digest": env.get("scope_input_set_digest")},
                {"scope_id": sc_doc.get("scope_id"), "input_set_digest": sc_doc.get("input_set_digest")},
                sc_rel,
            ))
        valid_tiers = {"existing_required", "current_new", "out_of_scope_future"}
        invalid_tiers: list[str] = []
        for obl in sc_doc.get("obligations") or []:
            if isinstance(obl, dict) and _owner._is_nonempty_str(obl.get("tier")):
                tier_val = obl["tier"]
                if tier_val not in valid_tiers:
                    invalid_tiers.append(tier_val)
                else:
                    scope_tiers_found.add(tier_val)
        fcs = sc_doc.get("flow_classifications")
        ep = sc_doc.get("execution_plan")
        fc_three_tier_ok = isinstance(fcs, list) and bool(fcs) and all(
            isinstance(fc, dict)
            and all(k in fc for k in ("has_existing_required", "has_current_new", "has_out_of_scope_future", "in_current_delivery_scope"))
            for fc in fcs
        )
        ep_buckets_ok = isinstance(ep, dict) and all(
            k in ep for k in ("executable_tests", "pending_obligations", "manual_obligations", "other_verification_obligations")
        )
        if invalid_tiers or not {"existing_required", "current_new"}.issubset(scope_tiers_found) or not fc_three_tier_ok or not ep_buckets_ok:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                sc_rel,
                "valid 3-tier VerificationScope (existing_required, current_new, out_of_scope_future schema + 4 execution_plan buckets)",
                {"tiers_found": sorted(scope_tiers_found), "invalid_tiers": invalid_tiers, "fc_three_tier_ok": fc_three_tier_ok, "ep_buckets_ok": ep_buckets_ok},
                sc_rel,
            ))
    return scope_tiers_found


def _verify_dual_receipt_snapshots(_owner, diagnostics, env, loaded_receipts):
    expected_snap = env.get("snapshot_digest")
    seen_snaps: dict[str, str] = {}
    for rec_rel, rec_doc in loaded_receipts:
        if rec_doc.get("schema_version") != "newrouge.b-route-execution-receipt.v1":
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.UNKNOWN_SCHEMA, _owner.codec.Stage.SCHEMA, rec_rel, "newrouge.b-route-execution-receipt.v1", rec_doc.get("schema_version"), rec_rel))
        snap = rec_doc.get("snapshot_digest")
        seen_snaps[rec_rel] = str(snap)
        if not _owner._is_strict_hex64(snap) or snap != expected_snap:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                rec_rel,
                {"snapshot_digest": expected_snap, "cross_snapshot_splicing_forbidden": True},
                {"snapshot_digest": snap},
                rec_rel,
            ))
        if rec_doc.get("scope_id") != env.get("scope_id") or rec_doc.get("input_set_digest") != env.get("scope_input_set_digest"):
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.DIGEST_MISMATCH,
                _owner.codec.Stage.CONTENT,
                rec_rel,
                {"scope_id": env.get("scope_id"), "input_set_digest": env.get("scope_input_set_digest")},
                {"scope_id": rec_doc.get("scope_id"), "input_set_digest": rec_doc.get("input_set_digest")},
                rec_rel,
            ))
        if rec_doc.get("flow_completed") is not False or rec_doc.get("milestone_completed") is not False or rec_doc.get("authorizes_task_status_write") is not False:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                rec_rel,
                {"flow_completed": False, "milestone_completed": False, "authorizes_task_status_write": False},
                {"flow_completed": rec_doc.get("flow_completed"), "milestone_completed": rec_doc.get("milestone_completed"), "authorizes_task_status_write": rec_doc.get("authorizes_task_status_write")},
                rec_rel,
            ))
        si = rec_doc.get("state_isolation") if isinstance(rec_doc.get("state_isolation"), dict) else {}
        if si.get("per_test_dirs_isolated") is not True or si.get("pollution_detected") is not False:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, f"{rec_rel}:state_isolation", {"per_test_dirs_isolated": True, "pollution_detected": False}, si, rec_rel))
        cov = rec_doc.get("coverage_summary") if isinstance(rec_doc.get("coverage_summary"), dict) else {}
        if cov.get("flow_count_inflation_prevented") is not True:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, f"{rec_rel}:coverage_summary", {"flow_count_inflation_prevented": True}, cov, rec_rel))
        for t in rec_doc.get("executed_tests") or []:
            if isinstance(t, dict) and not _owner._is_nonempty_str(t.get("original_executed_at")):
                diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, f"{rec_rel}:{t.get('id')}", "nonempty original_executed_at", t.get("original_executed_at"), rec_rel))

    if len(set(seen_snaps.values())) > 1:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "receipts:snapshot_digest",
            "identical snapshot_digest across all receipts (no cross-snapshot splicing)",
            seen_snaps,
            _owner.EXPECTED_EVIDENCE_PATH,
        ))
    return seen_snaps
