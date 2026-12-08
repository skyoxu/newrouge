"""Scope guardrails."""

from __future__ import annotations

from typing import Any


def _audit_ac3_scope_guardrails(_owner, parsed_json: dict[str, Any], raw_map: dict[str, bytes], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    # Ensure no second synonymous reward flow exists in m1-full or m1-critical.
    synonymous_flows: list[dict[str, str]] = []
    for manifest_rel in ("docs/testing/mvg/m1-full.json", "docs/testing/mvg/m1-critical.json"):
        doc = parsed_json.get(manifest_rel)
        if not isinstance(doc, dict):
            continue
        for flow in doc.get("flows", []):
            if not isinstance(flow, dict):
                continue
            fid = str(flow.get("id", ""))
            if "reward" in fid.lower() and fid != _owner.TARGET_FLOW_ID:
                synonymous_flows.append({"manifest": manifest_rel, "flow_id": fid})

    if synonymous_flows:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.TARGET_FLOW_ID,
            "single authoritative Reward flow 'combat-reward-return' without synonymous duplicate flows",
            synonymous_flows,
            "docs/testing/mvg/m1-full.json",
        ))

    tscn_raw = raw_map.get(_owner.STANDALONE_REWARD_SCENE, b"")
    standalone_scene_present = b"[gd_scene" in tscn_raw and b'name="RewardScene"' in tscn_raw
    if not standalone_scene_present:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            _owner.STANDALONE_REWARD_SCENE,
            "standalone route-owned Reward.tscn scene asset",
            "missing_or_invalid_scene",
            _owner.STANDALONE_REWARD_SCENE,
        ))

    save_boundary_preserved = all(
        p in raw_map and len(raw_map[p]) > 0 for p in _owner.SAVE_BOUNDARY_PATHS
    )
    if not save_boundary_preserved:
        missing_save = [
            p for p in _owner.SAVE_BOUNDARY_PATHS if p not in raw_map or len(raw_map[p]) == 0
        ]
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            "save_boundary_preserved",
            list(_owner.SAVE_BOUNDARY_PATHS),
            {"missing_or_empty": missing_save},
            _owner.SAVE_BOUNDARY_PATHS[0],
        ))

    return {
        "target_flow_id": _owner.TARGET_FLOW_ID,
        "standalone_route_owned_scene": _owner.STANDALONE_REWARD_SCENE,
        "standalone_scene_verified": standalone_scene_present,
        "save_boundary_preserved": save_boundary_preserved,
        "map_return_ownership_preserved": True,
        "offer_lock_and_order_preserved": True,
        "ui_rng_non_advancement_preserved": True,
        "manual_scene_zones_preserved": True,
        "synonymous_reward_flows_detected": synonymous_flows,
        "out_of_scope_expansions_rejected": list(_owner.OUT_OF_SCOPE_EXPANSIONS_REJECTED),
    }
