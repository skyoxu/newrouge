"""Dual verification."""

from __future__ import annotations

from _b_route_reward_dual_path_evidence_dual_input_authorities import _read_dual_governance_and_receipts
from _b_route_reward_dual_path_evidence_dual_input_evidence import _read_dual_path_evidence_bundle
from pathlib import Path
from typing import Any


def _assemble_dual_path_report(
    _owner, root_resolved, pl_id, diagnostics, norm_ev, before_knowledge, catalog_doc, policy_doc,
    origins_doc, loaded_scope, scope_report, loaded_receipts, receipts, ev_safe, ev_invariants,
):
    ac1 = _owner._verify_ac1(root_resolved, ev_safe, loaded_receipts, diagnostics)
    ac2 = _owner._verify_ac2(root_resolved, pl_id, ev_safe, catalog_doc, origins_doc, diagnostics)
    ac3 = _owner._verify_ac3(ev_safe, diagnostics)
    ac4 = _owner._verify_ac4(ev_safe, loaded_scope, loaded_receipts, diagnostics)
    ac5 = _owner._verify_ac5(root_resolved, ev_safe, diagnostics)
    ac6, default_b_enabled = _owner._verify_ac6(root_resolved, ev_safe, policy_doc, catalog_doc, before_knowledge, diagnostics)
    ac7 = _owner._verify_ac7(ev_safe, diagnostics)

    ok = len(diagnostics) == 0
    clean_clone_mode = (scope_report is None) and (not receipts) and (not (root_resolved / "logs" / "ci").exists())
    invariants_out = {
        "dual_path_evidence_verified": bool(ok),
        "automated_flow_passed": bool(ac3.get("automated_flow_passed")) and ok,
        "runtime_verified": bool(ok and isinstance(ev_invariants, dict) and ev_invariants.get("runtime_verified") is True),
        "default_b_enabled": default_b_enabled,
        **_owner.STATIC_INVARIANTS,
    }
    return {
        "schema_version": _owner.SCHEMA_VERSION,
        "story_key": _owner.STORY_KEY_ID,
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "reason_code": None if ok else diagnostics[0]["reason_code"],
        "captured_at": _owner.dt.datetime.now(_owner.dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "plan_id": pl_id,
        "evidence_path": norm_ev,
        "clean_clone_mode": clean_clone_mode,
        "producer_task_id": _owner.EXPECTED_PRODUCER_TASK_ID,
        "consumer_task_id": _owner.EXPECTED_CONSUMER_TASK_ID,
        "flow_id": _owner.EXPECTED_FLOW_ID,
        "logical_flow_key": _owner.EXPECTED_LOGICAL_FLOW_KEY,
        "ac1_real_windows_godot_csharp_runtime_and_challenge_proof": ac1,
        "ac2_dual_path_lineage_and_single_flow_identity": ac2,
        "ac3_reward_behaviors_and_manual_boundary_preservation": ac3,
        "ac4_verification_scope_reuse_isolation_and_milestone_boundary": ac4,
        "ac5_twenty_three_ac_br_item_audit": ac5,
        "ac6_pre_switch_review_summary_and_policy_boundary": ac6,
        "ac7_seven_dimension_evidence_matrix_and_class_separation": ac7,
        "diagnostics": diagnostics,
        **invariants_out,
        "invariants": dict(invariants_out),
    }


def verify_reward_dual_path_evidence(_owner, root: Path | str, *, plan_id: str, evidence_path: str, scope_report: str | None, receipts: tuple[str, ...] | list[str]) -> dict[str, Any]:
    """Execute fast read-only Story 5.7 verification covering AC-1 through AC-7."""
    root_resolved = _owner.observability._validate_root(root)
    pl_id = _owner.reward_core.validate_id_arg(plan_id, "plan_id")
    diagnostics: list[dict[str, _owner.Any]] = []

    norm_ev, before_knowledge, evidence_doc = _read_dual_path_evidence_bundle(
        _owner, root_resolved, diagnostics, evidence_path,
    )

    catalog_doc, policy_doc, origins_doc, loaded_scope, loaded_receipts, ev_safe, ev_invariants = _read_dual_governance_and_receipts(
        _owner, root_resolved, diagnostics, norm_ev, evidence_doc, scope_report, receipts,
    )

    return _assemble_dual_path_report(
        _owner, root_resolved, pl_id, diagnostics, norm_ev, before_knowledge, catalog_doc, policy_doc,
        origins_doc, loaded_scope, scope_report, loaded_receipts, receipts, ev_safe, ev_invariants,
    )
