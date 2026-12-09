"""Closeout summary construction."""

from __future__ import annotations

from _b_route_migration_closeout_closeout_formal_handoff import _build_closeout_exit_and_revocation_section
from _b_route_migration_closeout_closeout_formal_handoff import _build_closeout_status_and_policy_section
from _b_route_migration_closeout_closeout_remaining_evidence import _build_closeout_remaining_and_invariants_section
from _b_route_migration_closeout_closeout_reward_and_observability import _build_closeout_reward_and_observability_section
from pathlib import Path
from typing import Any


def _read_closeout_summary_governance(_owner, state):
    pol_raw = state["pol_raw"]
    pol_doc = state["pol_doc"] if isinstance(state["pol_doc"], dict) else {}
    orig_raw = state["orig_raw"]
    orig_doc = state["orig_doc"] if isinstance(state["orig_doc"], dict) else {}
    cat_raw = state["cat_raw"]
    cat_doc = state["cat_doc"] if isinstance(state["cat_doc"], dict) else {}
    sw_rec_raw = state["sw_rec_raw"]
    sw_rec_doc = state["sw_rec_doc"] if isinstance(state["sw_rec_doc"], dict) else {}
    sw_com_raw = state["sw_com_raw"]
    ev_raw = state["ev_raw"]
    ev_doc = state["ev_doc"] if isinstance(state["ev_doc"], dict) else {}
    base_raw = state["base_raw"]
    adr_raw = state["adr_raw"]
    master_doc = state["master_doc"] if isinstance(state["master_doc"], dict) else {}
    eg = state["eg"]
    s510 = state["s510"]
    obs = state["obs"]
    sprint = state["sprint"]
    sdk_info = state["sdk_info"]

    sb = pol_doc.get("switch_boundary") if isinstance(pol_doc.get("switch_boundary"), dict) else {}
    frozen_refs = pol_doc.get("frozen_a_refs") if isinstance(pol_doc.get("frozen_a_refs"), list) else []
    frozen_snap_path = None
    frozen_snap_digest = None
    if frozen_refs and isinstance(frozen_refs[0], dict):
        files = frozen_refs[0].get("files")
        if isinstance(files, list) and files and isinstance(files[0], dict):
            frozen_snap_path = files[0].get("path")
            frozen_snap_digest = files[0].get("raw_digest")

    master_tasks = ((master_doc.get("master") or {}).get("tasks") or []) if isinstance(master_doc, dict) else []
    b_task_ids = sorted(
        row["task_id"]
        for row in (orig_doc.get("tasks") or [])
        if isinstance(row, dict) and type(row.get("task_id")) is int
    )
    total_tasks = len(master_tasks)
    legacy_a_count = sum(
        1 for row in master_tasks
        if isinstance(row, dict) and type(row.get("id")) is int and row["id"] not in set(b_task_ids)
    )
    return pol_raw, pol_doc, orig_raw, orig_doc, cat_raw, cat_doc, sw_rec_raw, sw_rec_doc, sw_com_raw, ev_raw, ev_doc, base_raw, adr_raw, eg, s510, obs, sprint, sdk_info, sb, frozen_snap_path, frozen_snap_digest, b_task_ids, total_tasks, legacy_a_count


def _read_closeout_summary_evidence(_owner, ev_doc, eg, s510, obs, sprint):
    ev_env = ev_doc.get("environment_and_snapshot") if isinstance(ev_doc.get("environment_and_snapshot"), dict) else {}
    ev_lineage = ev_doc.get("dual_path_lineage") if isinstance(ev_doc.get("dual_path_lineage"), dict) else {}
    ev_pre = ev_doc.get("pre_switch_review_summary") if isinstance(ev_doc.get("pre_switch_review_summary"), dict) else {}
    ev_timing = ev_pre.get("timing_and_dispatches") if isinstance(ev_pre.get("timing_and_dispatches"), dict) else {}
    ev_quality = ev_pre.get("quality_and_verdict_gates") if isinstance(ev_pre.get("quality_and_verdict_gates"), dict) else {}
    ev_rem = ev_pre.get("remaining_obligations_before_flow_or_milestone_completion")
    ev_rem_ids = [
        item.get("id")
        for item in (ev_rem if isinstance(ev_rem, list) else [])
        if isinstance(item, dict) and type(item.get("id")) is str
    ]
    expected_ac_ids, ac_locators, _ac_issues = _owner._extract_ac_br_locators(ev_doc)

    eg_counts = eg.get("counts") if isinstance(eg.get("counts"), dict) else {}
    s510_reqs = s510.get("requirements") if isinstance(s510.get("requirements"), dict) else {}
    req1_sat = bool((s510_reqs.get("policy_revocation_committed") or {}).get("satisfied"))
    req2_sat = bool((s510_reqs.get("legacy_write_code_cleanup_verified") or {}).get("satisfied"))
    req3_sat = bool((s510_reqs.get("historical_read_access_verified") or {}).get("satisfied"))

    obs_timing = obs.get("timing_and_cost_summary") if isinstance(obs.get("timing_and_cost_summary"), dict) else {}
    obs_inv = obs.get("invariants") if isinstance(obs.get("invariants"), dict) else {}
    obs_qf = obs.get("quality_floor") if isinstance(obs.get("quality_floor"), dict) else {}

    statuses = sprint.get("statuses") if isinstance(sprint.get("statuses"), dict) else {}
    s510_sprint = statuses.get(_owner.STORY_5_10_KEY)
    epic5_sprint = statuses.get("epic-5")
    tracked_story_keys = (
        "4-9-对齐全部生产者消费者与治理文档",
        "4-10-在windows故障与共享变更下核对端到端结论",
        "5-1-固定奖励真实变更与存量复用边界",
        "5-2-在无变更task时正式采纳奖励规划",
        "5-3-以存量增量路径承接真实任务和实施绑定",
        "5-4-实现奖励受控生产命令与只读状态边界",
        "5-5-将原生reward场景接入必要c-薄适配",
        "5-6-使奖励重入与continue沿既有存档边界恢复",
        "5-7-以windows真实输入完成奖励双路径取证",
        "5-8-在证据齐备后切换新增需求默认入口为b",
        "5-9-核对a退出资格并交付统一门禁能力",
    )
    return ev_env, ev_lineage, ev_timing, ev_quality, ev_rem_ids, expected_ac_ids, ac_locators, eg_counts, req1_sat, req2_sat, req3_sat, obs_timing, obs_inv, obs_qf, statuses, s510_sprint, epic5_sprint, tracked_story_keys


def _determine_migration_closeout_status(
    _owner, state, pol_doc, sw_rec_doc, eg, s510, sb, ev_env, ev_quality, ev_rem_ids,
):
    default_b_switched = bool(
        sb.get("default_route") == "B"
        and pol_doc.get("policy_revision") == 2
        and sw_rec_doc.get("operation_id") == _owner.default_switch.DEFAULT_OPERATION_ID
    )
    reward_runtime_verified = bool(
        ev_env.get("run1_runtime_verified") is True
        and ev_env.get("run2_runtime_verified") is True
        and ev_env.get("godot_genuine") is True
        and ev_env.get("dotnet_genuine") is True
        and ev_env.get("protocol_fixture_only") is False
        and ev_env.get("windows_os_proves_os_mouse_input") is False
    )
    reward_manual_pending = bool(
        ev_quality.get("manual_pending") is True
        and "manual:reward-visual-and-feel-signoff" in ev_rem_ids
    )
    reward_flow_completed = bool(ev_quality.get("flow_completed"))
    cumulative_full_mvg_completed = bool(ev_quality.get("cumulative_full_mvg_completed"))
    story_5_10_completed = bool(s510.get("story_5_10_completed"))
    epic_5_overall_completed = bool(
        default_b_switched
        and story_5_10_completed
        and reward_flow_completed
        and cumulative_full_mvg_completed
    )

    a_exit_delivered = bool(state.get("a_exit_gate_delivered"))
    live_a_exit_status = eg.get("eligibility_status")
    return default_b_switched, reward_runtime_verified, reward_manual_pending, reward_flow_completed, cumulative_full_mvg_completed, story_5_10_completed, epic_5_overall_completed, a_exit_delivered, live_a_exit_status


def _build_summary_from_state(_owner, state: dict[str, Any]) -> dict[str, Any]:
    """Construct 100% deterministic migration closeout summary (zero volatile timestamps or run floats)."""
    pol_raw, pol_doc, orig_raw, orig_doc, cat_raw, cat_doc, sw_rec_raw, sw_rec_doc, sw_com_raw, ev_raw, ev_doc, base_raw, adr_raw, eg, s510, obs, sprint, sdk_info, sb, frozen_snap_path, frozen_snap_digest, b_task_ids, total_tasks, legacy_a_count = _read_closeout_summary_governance(
        _owner, state,
    )

    ev_env, ev_lineage, ev_timing, ev_quality, ev_rem_ids, expected_ac_ids, ac_locators, eg_counts, req1_sat, req2_sat, req3_sat, obs_timing, obs_inv, obs_qf, statuses, s510_sprint, epic5_sprint, tracked_story_keys = _read_closeout_summary_evidence(
        _owner, ev_doc, eg, s510, obs, sprint,
    )

    default_b_switched, reward_runtime_verified, reward_manual_pending, reward_flow_completed, cumulative_full_mvg_completed, story_5_10_completed, epic_5_overall_completed, a_exit_delivered, live_a_exit_status = _determine_migration_closeout_status(
        _owner, state, pol_doc, sw_rec_doc, eg, s510, sb, ev_env, ev_quality, ev_rem_ids,
    )
    return {
        **_build_closeout_status_and_policy_section(
            _owner, a_exit_delivered, adr_raw, b_task_ids, cat_doc, cat_raw,
            cumulative_full_mvg_completed, default_b_switched, epic_5_overall_completed,
            live_a_exit_status, orig_doc, orig_raw, pol_doc, pol_raw, req1_sat, req2_sat, req3_sat,
            reward_flow_completed, reward_manual_pending, reward_runtime_verified, s510, sb, sw_com_raw,
            sw_rec_doc, sw_rec_raw,
        ),
        **_build_closeout_exit_and_revocation_section(
            _owner, a_exit_delivered, b_task_ids, eg, eg_counts, frozen_snap_digest, frozen_snap_path,
            legacy_a_count, live_a_exit_status, req1_sat, req2_sat, req3_sat, s510, state,
            story_5_10_completed, total_tasks,
        ),
        **_build_closeout_reward_and_observability_section(
            _owner, ac_locators, base_raw, cumulative_full_mvg_completed, epic5_sprint, ev_env,
            ev_lineage, ev_raw, ev_timing, expected_ac_ids, obs_inv, obs_qf, obs_timing,
            reward_flow_completed, reward_manual_pending, reward_runtime_verified, s510_sprint, sdk_info,
            sprint, statuses, tracked_story_keys,
        ),
        **_build_closeout_remaining_and_invariants_section(
            _owner, a_exit_delivered, cumulative_full_mvg_completed, default_b_switched, req1_sat,
            req2_sat, req3_sat, reward_flow_completed, reward_manual_pending, reward_runtime_verified,
        ),
    }


def build_migration_closeout_summary(_owner, root: Path | str) -> dict[str, Any]:
    """Build deterministic Story 5.11 migration closeout summary for docs/planning/b-route/migration-closeout.v1.json."""
    root_path = _owner.observability._validate_root(root)
    state = _owner._collect_live_closeout_state(root_path)
    return _owner._build_summary_from_state(state)
