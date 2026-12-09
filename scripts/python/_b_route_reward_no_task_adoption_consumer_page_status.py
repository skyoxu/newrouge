"""Consumer page status."""

from __future__ import annotations

def _verify_page_gate_status(_owner, diagnostics, root, page_state, strict_pre_3c):
    gates = page_state.get("stage_gates") or {}
    g3a = gates.get("stage_3a_sources") or {}
    g3b = gates.get("stage_3b_planning") or {}
    g3c = gates.get("stage_3c_tasks") or {}
    has_retained_3a = _owner._safe_path(root, _owner.RETAINED_3A_AUDIT_REPORT, allow_logs=True).is_file()
    page_ok = (
        page_state.get("ok") is True
        and page_state.get("recommendation_only") is True
        and page_state.get("ui_contract_only_not_godot_gameplay") is True
        and page_state.get("runtime_verified") is False
        and (not strict_pre_3c or page_state.get("default_b_enabled") is False)
        and g3a.get("allowed") is True
        and g3b.get("requires_tasks") is False
        and g3b.get("requires_chapter5_readiness") is False
        and g3b.get("allow_unready_permitted") is False
        and g3b.get("draft_permitted") is False
        and (not has_retained_3a or g3b.get("allowed") is True)
        and g3c.get("allowed") is True
    )
    if not page_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "planning_page",
            "ok=True, stage_3a/3c allowed, stage_3b requires_tasks=False & no draft/allow_unready, runtime_verified=False",
            {"ok": page_state.get("ok"), "status": page_state.get("status"),
             "g3a": g3a.get("allowed"), "g3b": g3b.get("allowed"), "g3c": g3c.get("allowed")},
            _owner.CATALOG_PATH,
        ))
    return g3a, g3b, g3c


def _verify_reward_observability_receipts(_owner, diagnostics, op_obs, retained_3b_obs, retained_3a_obs):
    op_timing = op_obs.get("timing_and_cost_summary") or {}
    gov_thresh = op_obs.get("governance_thresholds") or {}
    isolated_obs_probe = _owner._run_isolated_observability_probe()
    obs_ok = (
        op_obs.get("ok") is True
        and op_timing.get("billed_cost") == "unknown"
        and op_obs.get("runtime_verified") is False
        and op_obs.get("default_b_enabled") is False
        and gov_thresh.get("speed_is_gate", False) is False
        and gov_thresh.get("cost_is_gate", False) is False
        and isolated_obs_probe["ok"] is True
    )
    if retained_3b_obs is not None:
        t3b = retained_3b_obs.get("timing_and_cost_summary") or {}
        obs_ok = obs_ok and retained_3b_obs.get("ok") is True and t3b.get("billed_cost") == "unknown"
    if retained_3a_obs is not None:
        t3a = retained_3a_obs.get("timing_and_cost_summary") or {}
        obs_ok = obs_ok and retained_3a_obs.get("ok") is True and t3a.get("billed_cost") == "unknown"

    if not obs_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "observability",
            "ok=True, active elapsed/dispatch correlation/reuse verified, billed_cost='unknown', zero speed/cost gate",
            {"op_ok": op_obs.get("ok"), "billed_cost": op_timing.get("billed_cost"),
             "isolated_probe": isolated_obs_probe},
            None,
        ))
    return op_timing, isolated_obs_probe
