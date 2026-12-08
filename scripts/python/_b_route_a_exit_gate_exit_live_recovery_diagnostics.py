"""Exit live recovery diagnostics."""

from __future__ import annotations

def _diagnose_exit_blockers_and_recovery(
    _owner, diagnostics, authority_missing_or_corrupt, pol_doc, root_path, active_a_blocking_exit,
    unknown_or_unproven,
):
    if active_a_blocking_exit:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "active_a_blocking_exit",
            "zero unmigrated active-A tasks without governed exit closure",
            {
                "count": len(active_a_blocking_exit),
                "sample_task_ids": [r["task_id"] for r in active_a_blocking_exit[:10]],
            },
            _owner.POLICY_PATH,
        ))
    unproven_hist_ids = [r["task_id"] for r in unknown_or_unproven if r.get("reason") == "historical_evidence_not_proven"]
    if unproven_hist_ids:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            _owner.codec.Stage.BUNDLE,
            "historical_evidence_not_proven",
            "zero legacy tasks with historical_evidence_not_proven",
            {
                "count": len(unproven_hist_ids),
                "sample_task_ids": unproven_hist_ids[:10],
            },
            _owner.POLICY_PATH,
        ))

    # 7. Check Story 5.8 default-B policy state & Story 4.10/5.7/5.8 recovery/migration counterexample proofs.
    switch_boundary = pol_doc.get("switch_boundary") if isinstance(pol_doc, dict) else None
    default_b_enabled = bool(
        not authority_missing_or_corrupt
        and isinstance(pol_doc, dict)
        and type(pol_doc.get("policy_revision")) is int
        and pol_doc["policy_revision"] >= 2
        and isinstance(switch_boundary, dict)
        and switch_boundary.get("default_route") == "B"
    )
    if not default_b_enabled and not authority_missing_or_corrupt:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            _owner.POLICY_PATH,
            {"default_route": "B", "policy_revision_min": 2},
            {
                "default_route": switch_boundary.get("default_route") if isinstance(switch_boundary, dict) else None,
                "policy_revision": pol_doc.get("policy_revision") if isinstance(pol_doc, dict) else None,
            },
            _owner.POLICY_PATH,
        ))

    recovery_check, recovery_digests = _owner._check_recovery_and_migration_proofs(root_path, diagnostics)
    return unproven_hist_ids, switch_boundary, default_b_enabled, recovery_check, recovery_digests
