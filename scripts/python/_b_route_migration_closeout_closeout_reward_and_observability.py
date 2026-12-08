"""Closeout reward and observability."""

from __future__ import annotations

def _build_closeout_reward_and_observability_section(
    _owner, ac_locators, base_raw, cumulative_full_mvg_completed, epic5_sprint, ev_env, ev_lineage,
    ev_raw, ev_timing, expected_ac_ids, obs_inv, obs_qf, obs_timing, reward_flow_completed,
    reward_manual_pending, reward_runtime_verified, s510_sprint, sdk_info, sprint, statuses,
    tracked_story_keys,
):
    return {
        "reward_dual_path_handoff": {
            "evidence_path": _owner.REWARD_EVIDENCE_PATH,
            "evidence_raw_digest": _owner.codec.raw_digest(ev_raw) if ev_raw is not None else None,
            "baseline_path": _owner.REWARD_BASELINE_PATH,
            "baseline_raw_digest": _owner.codec.raw_digest(base_raw) if base_raw is not None else None,
            "plan_id": ev_lineage.get("plan_id"),
            "single_flow_id": ev_lineage.get("single_flow_id"),
            "logical_flow_key": ev_lineage.get("logical_flow_key"),
            "environment": {
                "os_platform": ev_env.get("os_platform"),
                "godot_version": ev_env.get("godot_version"),
                "godot_genuine": bool(ev_env.get("godot_genuine")),
                "dotnet_version": ev_env.get("dotnet_version"),
                "dotnet_genuine": bool(ev_env.get("dotnet_genuine")),
                "csproj_path": sdk_info.get("csproj_path"),
                "godot_net_sdk_4_5_1_declared": bool(sdk_info.get("sdk_4_5_1_declared")),
                "protocol_fixture_only": bool(ev_env.get("protocol_fixture_only")),
                "windows_os_proves_os_mouse_input": bool(ev_env.get("windows_os_proves_os_mouse_input")),
            },
            "ac_br_count": len(ac_locators),
            "ac_br_ids": expected_ac_ids,
            "ac_br_locators": ac_locators,
            "manual_pending_obligation_id": "manual:reward-visual-and-feel-signoff",
            "reward_dual_path_runtime_verified": reward_runtime_verified,
            "reward_manual_visual_feel_pending": reward_manual_pending,
            "reward_flow_completed": reward_flow_completed,
            "cumulative_full_mvg_completed": cumulative_full_mvg_completed,
        },
        "observability_handoff": {
            "billed_cost": obs_timing.get("billed_cost", "unknown"),
            "speedup_or_cost_gate_enforced": bool(
                obs_inv.get("speedup_gate_enforced") or obs_inv.get("cost_reduction_gate_enforced")
            ),
            "second_state_machine_created": bool(obs_inv.get("second_state_machine")),
            "process_metrics_can_offset_quality_floor": bool(obs_qf.get("process_metrics_can_offset")),
            "reward_run1_elapsed_seconds": ev_timing.get("run1_elapsed_seconds"),
            "reward_run1_observed_dispatches": ev_timing.get("run1_observed_dispatches"),
            "reward_run2_elapsed_seconds": ev_timing.get("run2_elapsed_seconds"),
            "reward_run2_observed_dispatches": ev_timing.get("run2_observed_dispatches"),
            "reward_run2_reused_test_count": ev_timing.get("run2_reused_test_count"),
            "reward_run2_build_reuse_count": ev_timing.get("run2_build_reuse_count"),
            "rework_returns_count": ev_timing.get("rework_returns_count"),
        },
        "sprint_status_truth": {
            "path": _owner.SPRINT_STATUS_PATH,
            "present": bool(sprint.get("present")),
            "story_statuses": {k: statuses.get(k) for k in tracked_story_keys},
            "story_5_10_status": s510_sprint,
            "epic_5_status": epic5_sprint,
            "epic_5_sprint_status_required": "in-progress",
        },
    }
