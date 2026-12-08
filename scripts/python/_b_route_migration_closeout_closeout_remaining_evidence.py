"""Closeout remaining evidence."""

from __future__ import annotations

def _build_closeout_remaining_and_invariants_section(
    _owner, a_exit_delivered, cumulative_full_mvg_completed, default_b_switched, req1_sat, req2_sat,
    req3_sat, reward_flow_completed, reward_manual_pending, reward_runtime_verified,
):
    return {
        "remaining_responsibilities": [
            {
                "id": "story-5-10:a-exit-and-legacy-write-cleanup",
                "owner": "story_5_10",
                "status": "blocked",
                "blocks": ["a_write_revoked", "legacy_write_code_cleaned", "epic_5_overall_completed"],
                "description": "133 frozen legacy-A tasks (46 active A + 87 historical_evidence_not_proven) must be resolved before Story 5.10 policy revocation and normal code cleanup.",
            },
            {
                "id": "manual:reward-visual-and-feel-signoff",
                "owner": "human_reviewer",
                "status": "pending",
                "blocks": ["reward_flow_completed", "cumulative_full_mvg_completed"],
                "description": "Independent human visual, localization, and feel signoff on native Game.Godot/Scenes/Reward.tscn.",
            },
            {
                "id": "m1-full:cumulative-flows-and-non-done-tasks",
                "owner": "cumulative_milestone_owner",
                "status": "pending",
                "blocks": ["cumulative_full_mvg_completed", "whole_game_accepted"],
                "description": "Full cumulative MVG verification across all m1-full Flows on clean committed HEAD.",
            },
        ],
        "story_evidence_refs": _owner._story_evidence_refs(),
        "invariants": {
            **_owner.STATIC_INVARIANTS,
            "default_b_for_new_work_switched": default_b_switched,
            "a_exit_gate_delivered": a_exit_delivered,
            "a_write_revoked": req1_sat,
            "legacy_write_code_cleaned": req2_sat,
            "historical_read_access_valid": req3_sat,
            "reward_dual_path_runtime_verified": reward_runtime_verified,
            "reward_manual_visual_feel_pending": reward_manual_pending,
            "reward_flow_completed": reward_flow_completed,
            "cumulative_full_mvg_completed": cumulative_full_mvg_completed,
            "story_5_10_hidden_or_waived": False,
        },
    }
