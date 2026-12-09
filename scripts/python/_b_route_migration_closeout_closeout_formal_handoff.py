"""Closeout formal handoff."""

from __future__ import annotations

def _build_closeout_status_and_policy_section(
    _owner, a_exit_delivered, adr_raw, b_task_ids, cat_doc, cat_raw, cumulative_full_mvg_completed,
    default_b_switched, epic_5_overall_completed, live_a_exit_status, orig_doc, orig_raw, pol_doc,
    pol_raw, req1_sat, req2_sat, req3_sat, reward_flow_completed, reward_manual_pending,
    reward_runtime_verified, s510, sb, sw_com_raw, sw_rec_doc, sw_rec_raw,
):
    return {
        "schema_version": _owner.SUMMARY_SCHEMA_VERSION,
        "story_key": _owner.STORY_KEY,
        "default_b_for_new_work_switched": default_b_switched,
        "a_exit_gate_delivered": a_exit_delivered,
        "live_a_exit_eligibility": live_a_exit_status,
        "a_write_revoked": req1_sat,
        "legacy_write_code_cleaned": req2_sat,
        "story_5_10_status": s510.get("story_5_10_status", "blocked"),
        "historical_read_access_valid": req3_sat,
        "reward_dual_path_runtime_verified": reward_runtime_verified,
        "reward_manual_visual_feel_pending": reward_manual_pending,
        "reward_flow_completed": reward_flow_completed,
        "cumulative_full_mvg_completed": cumulative_full_mvg_completed,
        "epic_5_overall_completed": epic_5_overall_completed,
        "epic_5_sprint_status_required": "in-progress" if not epic_5_overall_completed else "done",
        "policy_switch_handoff": {
            "operation_id": sw_rec_doc.get("operation_id"),
            "policy_revision": pol_doc.get("policy_revision"),
            "default_route": sb.get("default_route"),
            "a_write_allowed": sb.get("a_write_allowed"),
            "allowed_a_operations": list(sb.get("allowed_a_operations") or []),
            "policy_raw_digest": _owner.codec.raw_digest(pol_raw) if pol_raw is not None else None,
            "catalog_revision": cat_doc.get("revision"),
            "catalog_raw_digest": _owner.codec.raw_digest(cat_raw) if cat_raw is not None else None,
            "origins_revision": orig_doc.get("revision"),
            "origins_raw_digest": _owner.codec.raw_digest(orig_raw) if orig_raw is not None else None,
            "switch_record_raw_digest": _owner.codec.raw_digest(sw_rec_raw) if sw_rec_raw is not None else None,
            "switch_commit_raw_digest": _owner.codec.raw_digest(sw_com_raw) if sw_com_raw is not None else None,
            "adr_0040_raw_digest": _owner.codec.raw_digest(adr_raw) if adr_raw is not None else None,
            "preserved_b_task_ids": b_task_ids,
        },
    }


def _build_closeout_exit_and_revocation_section(
    _owner, a_exit_delivered, b_task_ids, eg, eg_counts, frozen_snap_digest, frozen_snap_path,
    legacy_a_count, live_a_exit_status, req1_sat, req2_sat, req3_sat, s510, state, story_5_10_completed,
    total_tasks,
):
    return {
        "a_exit_and_revocation_handoff": {
            "a_exit_gate_delivered": a_exit_delivered,
            "live_a_exit_eligibility": live_a_exit_status,
            "a_exit_allowed": bool(eg.get("allowed")),
            "snapshot_present_in_workspace": bool(state["snapshot_present"]),
            "total_taskmaster_tasks": total_tasks,
            "b_origin_task_count": len(b_task_ids),
            "total_legacy_a_count": legacy_a_count,
            "expected_frozen_a_count": eg_counts.get("expected_frozen_a_count"),
            "active_a_count": eg_counts.get("active_a_count"),
            "historical_evidence_not_proven_count": eg_counts.get("historical_evidence_not_proven_count"),
            "frozen_a_snapshot_ref": frozen_snap_path,
            "frozen_a_snapshot_raw_digest": frozen_snap_digest,
            "story_5_10_completed": story_5_10_completed,
            "story_5_10_status": s510.get("story_5_10_status", "blocked"),
            "story_5_10_incomplete_requirements": list(s510.get("incomplete_requirements") or []),
            "a_write_revoked": req1_sat,
            "legacy_write_code_cleaned": req2_sat,
            "historical_read_access_valid": req3_sat,
            "gate_5_9_pass_substitutes_for_5_10": False,
            "story_5_11_waives_story_5_10": False,
        },
    }
