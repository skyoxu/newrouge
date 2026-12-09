"""Adapter script boundaries."""

from __future__ import annotations

def _report_adapter_script_api_boundaries(
    _owner, start_len, diagnostics, sources, catalog, root, policy, plan_doc, binding3, tasks_master,
    origin_ok, gp_task, b2_ok, b3_ok, objects_ok, reward_raw_digest, reward_standalone,
    reward_embedded_in_combat,
):
    reward_gd_text = _owner.reward_core._safe_read_text(root, _owner.REWARD_GD_PATH, diagnostics)
    main_gd_text = _owner.reward_core._safe_read_text(root, _owner.MAIN_GD_PATH, diagnostics)
    reward_gd_hits = _owner._find_gd_production_forbidden_hits(reward_gd_text, allow_snapshot_def=False) if reward_gd_text is not None else []
    main_gd_hits = _owner._find_gd_production_forbidden_hits(main_gd_text, allow_snapshot_def=True) if main_gd_text is not None else []
    if reward_gd_hits:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.REWARD_GD_PATH, "zero forbidden *ForTest/mutable hooks in production RewardScene.gd", reward_gd_hits, _owner.REWARD_GD_PATH))
    if main_gd_hits:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.MAIN_GD_PATH, "zero forbidden *ForTest/mutable hooks in production Main.gd", main_gd_hits, _owner.MAIN_GD_PATH))

    ctx = {
        "catalog_present": isinstance(catalog, dict),
        "policy_present": isinstance(policy, dict),
        "plan_present": isinstance(plan_doc, dict),
        "tasks_master_present": isinstance(tasks_master, dict),
        "gp_task": gp_task,
        "binding3": binding3,
    }
    ac1 = {
        "ok": len(diagnostics) == start_len,
        "task_id": _owner.EXPECTED_CONSUMER_TASK_ID,
        "business_id": _owner.EXPECTED_BUSINESS_ID,
        "origin_b_verified": origin_ok,
        "stage4_stage5_bindings_verified": b2_ok and b3_ok and objects_ok,
        "reward_scene_standalone": reward_standalone and not reward_embedded_in_combat,
        "reward_scene_raw_digest": reward_raw_digest,
        "reward_scene_raw_digest_matches": reward_raw_digest == _owner.REWARD_SCENE_RAW_DIGEST,
        "reward_gd_production_forbidden_hits": reward_gd_hits,
        "main_gd_production_forbidden_hits": main_gd_hits,
    }
    return ac1, ctx, sources
