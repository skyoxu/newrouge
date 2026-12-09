"""Closeout reconciliation."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_reconciled_switch_authority(
    _owner, diagnostics, state, pol_raw, pol_doc, orig_raw, orig_doc, cat_raw, cat_doc, sw_rec_doc,
    fresh_summary,
):
    formal_ok = False
    if (
        pol_raw is not None
        and orig_raw is not None
        and cat_raw is not None
        and isinstance(pol_doc, dict)
        and isinstance(orig_doc, dict)
        and isinstance(cat_doc, dict)
        and isinstance(sw_rec_doc, dict)
    ):
        pol_vr = _owner.records.validate_record(pol_raw, path=_owner.POLICY_PATH)
        orig_vr = _owner.records.validate_record(orig_raw, path=_owner.ORIGINS_PATH)
        cat_vr = _owner.records.validate_record(cat_raw, path=_owner.CATALOG_PATH)
        sb = pol_doc.get("switch_boundary") or {}
        pref = cat_doc.get("policy_ref") or {}
        formal_ok = bool(
            state["bundle_res"].get("ok") is True
            and state["sw_ver"].get("ok") is True
            and pol_vr.ok
            and orig_vr.ok
            and cat_vr.ok
            and pol_doc.get("policy_revision") == 2
            and sb.get("default_route") == "B"
            and sb.get("a_write_allowed") is True
            and pref.get("digest") == _owner.codec.raw_digest(pol_raw)
            and sw_rec_doc.get("operation_id") == _owner.default_switch.DEFAULT_OPERATION_ID
            and (sw_rec_doc.get("policy") or {}).get("raw_digest") == _owner.codec.raw_digest(pol_raw)
        )
    if not formal_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            _owner.POLICY_PATH,
            "valid Story 5.8 OP-b-route-default-switch-58 policy_revision=2 default_route=B a_write_allowed=true",
            fresh_summary.get("policy_switch_handoff"),
            _owner.POLICY_PATH,
        ))
    return formal_ok


def _verify_reconciled_reward_evidence(_owner, diagnostics, state, ev_doc, sdk_info):
    ac_ids, ac_locators, ac_issues = _owner._extract_ac_br_locators(ev_doc if isinstance(ev_doc, dict) else {})
    ev_env = (ev_doc.get("environment_and_snapshot") or {}) if isinstance(ev_doc, dict) else {}
    ev_pre = (ev_doc.get("pre_switch_review_summary") or {}) if isinstance(ev_doc, dict) else {}
    ev_q = ev_pre.get("quality_and_verdict_gates") or {}
    ev_rem = ev_pre.get("remaining_obligations_before_flow_or_milestone_completion") or []
    ev_rem_ids = [r.get("id") for r in ev_rem if isinstance(r, dict)]
    reward_ok = bool(
        state["dp_ver"].get("ok") is True
        and isinstance(ev_doc, dict)
        and ev_doc.get("schema_version") == _owner.dual_path.EVIDENCE_SCHEMA_VERSION
        and "Windows" in str(ev_env.get("os_platform", ""))
        and "4.5.1" in str(ev_env.get("godot_version", ""))
        and ev_env.get("godot_genuine") is True
        and ev_env.get("dotnet_genuine") is True
        and sdk_info.get("sdk_4_5_1_declared") is True
        and ev_env.get("protocol_fixture_only") is False
        and ev_env.get("windows_os_proves_os_mouse_input") is False
        and ev_env.get("run1_runtime_verified") is True
        and ev_env.get("run2_runtime_verified") is True
        and ev_q.get("manual_pending") is True
        and ev_q.get("flow_completed") is False
        and ev_q.get("cumulative_full_mvg_completed") is False
        and "manual:reward-visual-and-feel-signoff" in ev_rem_ids
        and len(ac_locators) == 23
        and not ac_issues
    )
    if not reward_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            _owner.codec.Stage.BUNDLE,
            _owner.REWARD_EVIDENCE_PATH,
            "valid Windows + Godot.NET.Sdk 4.5.1 + C# + 23 AC-BR-01..23 evidence with manual pending and flow_completed=false",
            {"ac_count": len(ac_locators), "ac_issues": ac_issues, "sdk_info": sdk_info},
            _owner.REWARD_EVIDENCE_PATH,
        ))
    return ac_ids, ac_locators, reward_ok


def _verify_reconciled_a_exit_and_revocation(_owner, diagnostics, state, eg, s510):
    eg_counts = eg.get("counts") or {}
    if state["snapshot_present"]:
        gate_59_ok = bool(
            state["a_exit_gate_delivered"] is True
            and eg.get("ok") is True
            and eg.get("allowed") is False
            and eg.get("eligibility_status") == "blocked"
            and eg_counts.get("active_a_count") == 46
            and eg_counts.get("historical_evidence_not_proven_count") == 87
            and eg_counts.get("total_legacy_a_count") == 133
            and eg_counts.get("b_origin_task_count") == 2
        )
    else:
        gate_59_ok = bool(
            state["a_exit_gate_delivered"] is True
            and eg.get("ok") is True
            and eg.get("allowed") is False
            and eg.get("eligibility_status") in ("blocked", "unknown")
        )
    if not gate_59_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "story_5_9_a_exit_gate",
            "live A-exit gate blocked (46 active A + 87 historical_evidence_not_proven) or fail-closed unknown in clean clone",
            {"eligibility_status": eg.get("eligibility_status"), "allowed": eg.get("allowed"), "counts": eg_counts},
            _owner.POLICY_PATH,
        ))

    s510_reqs = s510.get("requirements") or {}
    story_510_ok = bool(
        s510.get("ok") is True
        and s510.get("story_5_10_completed") is False
        and s510.get("story_5_10_status") == "blocked"
        and s510.get("a_write_compatibility_retired") is False
        and (s510_reqs.get("policy_revocation_committed") or {}).get("satisfied") is False
        and (s510_reqs.get("legacy_write_code_cleanup_verified") or {}).get("satisfied") is False
        and (s510_reqs.get("historical_read_access_verified") or {}).get("satisfied") is True
    )
    if not story_510_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            _owner.STORY_5_10_KEY,
            "Story 5.10 honestly blocked (a_write_revoked=false, legacy_write_code_cleaned=false, historical_read_access_valid=true)",
            s510,
            _owner.SPRINT_STATUS_PATH,
        ))
    return gate_59_ok, story_510_ok


def _verify_reconciled_observability_labels(_owner, diagnostics, obs):
    obs_timing = obs.get("timing_and_cost_summary") or {}
    obs_inv = obs.get("invariants") or {}
    obs_qf = obs.get("quality_floor") or {}
    observability_ok = bool(
        obs_timing.get("billed_cost") == "unknown"
        and obs_inv.get("speedup_gate_enforced") is False
        and obs_inv.get("cost_reduction_gate_enforced") is False
        and obs_inv.get("second_state_machine") is False
        and obs_qf.get("process_metrics_can_offset") is False
    )
    if not observability_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "b_route_observability",
            "billed_cost=unknown, speedup_or_cost_gate_enforced=false, second_state_machine_created=false",
            {"billed_cost": obs_timing.get("billed_cost"), "invariants": obs_inv},
            None,
        ))
    return observability_ok


def _verify_reconciled_sprint_status(_owner, diagnostics, sprint):
    statuses = sprint.get("statuses") or {}
    sprint_5_10 = statuses.get(_owner.STORY_5_10_KEY)
    sprint_epic_5 = statuses.get("epic-5")
    prereq_stories_ok = all(
        statuses.get(k) == "done"
        for k in (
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
    )
    sprint_ok = bool(
        sprint.get("present") is True
        and sprint_5_10 == "blocked"
        and sprint_epic_5 == "in-progress"
        and prereq_stories_ok
    )
    if not sprint_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            _owner.SPRINT_STATUS_PATH,
            "sprint-status.yaml keeps 5-10=blocked, epic-5=in-progress, and 4.9/4.10/5.1-5.9=done",
            {
                "present": sprint.get("present"),
                "story_5_10_status": sprint_5_10,
                "epic_5_status": sprint_epic_5,
                "prereq_stories_ok": prereq_stories_ok,
            },
            _owner.SPRINT_STATUS_PATH,
        ))
    return sprint_ok


def _verify_reconciled_summary_and_alignment(
    _owner, diagnostics, state, fresh_summary, verify_committed_summary, root_path,
):
    committed_ok = True
    committed_detail: dict[str, _owner.Any] = {"checked": verify_committed_summary}
    if verify_committed_summary:
        committed_ok = False
        comm_raw, comm_doc = _owner._read_json(root_path, _owner.CLOSEOUT_SUMMARY_PATH, optional=True)
        if comm_raw is None or not isinstance(comm_doc, dict):
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.FILE_NOT_FOUND,
                _owner.codec.Stage.BUNDLE,
                _owner.CLOSEOUT_SUMMARY_PATH,
                "committed docs/planning/b-route/migration-closeout.v1.json",
                "missing_or_invalid",
                _owner.CLOSEOUT_SUMMARY_PATH,
            ))
        else:
            committed_detail["committed_raw_digest"] = _owner.codec.raw_digest(comm_raw)
            committed_detail["committed_canonical_digest"] = _owner.codec.canonical_digest(comm_doc)
            committed_detail["fresh_canonical_digest"] = _owner.codec.canonical_digest(fresh_summary)
            honest_committed_flags = bool(
                comm_doc.get("schema_version") == _owner.SUMMARY_SCHEMA_VERSION
                and comm_doc.get("default_b_for_new_work_switched") is True
                and comm_doc.get("a_exit_gate_delivered") is True
                and comm_doc.get("live_a_exit_eligibility") == "blocked"
                and comm_doc.get("a_write_revoked") is False
                and comm_doc.get("legacy_write_code_cleaned") is False
                and comm_doc.get("story_5_10_status") == "blocked"
                and comm_doc.get("historical_read_access_valid") is True
                and comm_doc.get("reward_dual_path_runtime_verified") is True
                and comm_doc.get("reward_manual_visual_feel_pending") is True
                and comm_doc.get("reward_flow_completed") is False
                and comm_doc.get("cumulative_full_mvg_completed") is False
                and comm_doc.get("epic_5_overall_completed") is False
                and comm_doc.get("epic_5_sprint_status_required") == "in-progress"
            )
            if state["snapshot_present"]:
                parity_ok = _owner.codec.canonical_digest(comm_doc) == _owner.codec.canonical_digest(fresh_summary)
            else:
                comm_h = comm_doc.get("a_exit_and_revocation_handoff") or {}
                parity_ok = (
                    _owner.codec.canonical_digest(_owner._strip_snapshot_only_fields(comm_doc))
                    == _owner.codec.canonical_digest(_owner._strip_snapshot_only_fields(fresh_summary))
                    and comm_h.get("live_a_exit_eligibility") == "blocked"
                    and comm_h.get("active_a_count") == 46
                    and comm_h.get("historical_evidence_not_proven_count") == 87
                    and comm_h.get("total_legacy_a_count") == 133
                    and comm_h.get("a_exit_allowed") is False
                )
            committed_ok = bool(honest_committed_flags and parity_ok)
            committed_detail["honest_committed_flags"] = honest_committed_flags
            committed_detail["parity_ok"] = parity_ok
            if not committed_ok:
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.DIGEST_MISMATCH,
                    _owner.codec.Stage.BUNDLE,
                    _owner.CLOSEOUT_SUMMARY_PATH,
                    "committed migration-closeout.v1.json matching live deterministic state and honest flags",
                    committed_detail,
                    _owner.CLOSEOUT_SUMMARY_PATH,
                ))

    align_ok = bool(state["ca_ver"].get("ok") is True)
    if not align_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "b_route_consumer_alignment",
            "audit_b_route_consumer_alignment ok=True",
            {"ok": state["ca_ver"].get("ok")},
            "docs/workflows/b-route-consumer-alignment.md",
        ))
    return committed_ok, committed_detail, align_ok


def _verify_live_reconciliation(_owner, root_path: Path, state: dict[str, Any], fresh_summary: dict[str, Any], *, verify_committed_summary: bool) -> tuple[dict[str, bool], list[dict[str, Any]], dict[str, Any]]:
    """AC-4 & AC-5: Honest live migration closeout reconciliation and committed summary check."""
    diagnostics: list[dict[str, _owner.Any]] = list(state.get("sub_diags") or [])
    pol_raw, pol_doc = state["pol_raw"], state["pol_doc"]
    orig_raw, orig_doc = state["orig_raw"], state["orig_doc"]
    cat_raw, cat_doc = state["cat_raw"], state["cat_doc"]
    sw_rec_doc = state["sw_rec_doc"]
    ev_doc = state["ev_doc"]
    eg = state["eg"]
    s510 = state["s510"]
    obs = state["obs"]
    sprint = state["sprint"]
    sdk_info = state["sdk_info"]

    # 1. Formal records + Story 5.8 default-B switch truth.
    formal_ok = _verify_reconciled_switch_authority(
        _owner, diagnostics, state, pol_raw, pol_doc, orig_raw, orig_doc, cat_raw, cat_doc, sw_rec_doc,
        fresh_summary,
    )

    # 2. Story 5.7 Reward dual-path evidence + Windows + Godot.NET.Sdk 4.5.1 + C# + all 23 AC-BR-01..23 locators.
    ac_ids, ac_locators, reward_ok = _verify_reconciled_reward_evidence(
        _owner, diagnostics, state, ev_doc, sdk_info,
    )

    # 3. Story 5.9 A-exit gate + Story 5.10 bounded block & 3-requirement completion truth.
    gate_59_ok, story_510_ok = _verify_reconciled_a_exit_and_revocation(
        _owner, diagnostics, state, eg, s510,
    )

    # 4. Story 4.8 observability invariants (billed_cost="unknown", zero speedup/cost gate, zero 2nd state machine).
    observability_ok = _verify_reconciled_observability_labels(_owner, diagnostics, obs)

    # 5. sprint-status.yaml MUST keep 5-10=blocked and epic-5=in-progress (fail closed on premature done!).
    sprint_ok = _verify_reconciled_sprint_status(_owner, diagnostics, sprint)

    # 6. Committed docs/planning/b-route/migration-closeout.v1.json parity check.
    committed_ok, committed_detail, align_ok = _verify_reconciled_summary_and_alignment(
        _owner, diagnostics, state, fresh_summary, verify_committed_summary, root_path,
    )

    checks = {
        "policy_and_default_b_switch_valid": formal_ok,
        "consumer_alignment_valid": align_ok,
        "reward_dual_path_and_23_ac_br_valid": reward_ok,
        "a_exit_gate_live_blocked_truth": gate_59_ok,
        "story_5_10_honestly_blocked_truth": story_510_ok,
        "observability_honest_invariants": observability_ok,
        "sprint_status_preserves_5_10_blocked_and_epic_5_in_progress": sprint_ok,
        "committed_summary_deterministic_parity": committed_ok,
    }
    return checks, diagnostics, {
        "snapshot_present_in_workspace": bool(state["snapshot_present"]),
        "ac_br_count": len(ac_locators),
        "ac_br_ids": ac_ids,
        "committed_summary": committed_detail,
    }
