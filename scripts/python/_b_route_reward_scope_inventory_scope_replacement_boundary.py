"""Scope replacement boundary."""

from __future__ import annotations

from _b_route_reward_scope_inventory_scope_replacement_report import _describe_scope_replacement_boundary
from pathlib import Path
from typing import Any


def _verify_scope_original_couplings(
    _owner, reward_gd_rel, main_gd_rel, raw_map, reward_resolve_hits, main_resolve_hits,
    reward_skip_hits, main_skip_hits, ui_for_test_hits, reward_snapshot_hits, main_snapshot_hits,
    reward_state_hits, main_state_hits, post_adoption_decoupling_allowed, diagnostics,
):
    if not post_adoption_decoupling_allowed:
        if not reward_resolve_hits or not main_resolve_hits:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                _owner.codec.Stage.CONTENT,
                "ResolveRewardForTest",
                "production ResolveRewardForTest coupling evidence in RewardScene.gd and Main.gd",
                {
                    "reward_scene_hits": len(reward_resolve_hits),
                    "main_gd_hits": len(main_resolve_hits),
                },
                reward_gd_rel,
            ))
        if not reward_skip_hits or not main_skip_hits:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                _owner.codec.Stage.CONTENT,
                "SkipRemainingRewardsForTest",
                "production SkipRemainingRewardsForTest coupling evidence in RewardScene.gd and Main.gd",
                {
                    "reward_scene_hits": len(reward_skip_hits),
                    "main_gd_hits": len(main_skip_hits),
                },
                reward_gd_rel,
            ))
        if not ui_for_test_hits:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                _owner.codec.Stage.CONTENT,
                "ui_for_test_hooks",
                "production UI *ForTest hook coupling evidence in RewardScene.gd",
                {"reward_scene_hits": len(ui_for_test_hits)},
                reward_gd_rel,
            ))
        if not reward_snapshot_hits or not main_snapshot_hits:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                _owner.codec.Stage.CONTENT,
                "GetRewardOfferSnapshotForScene",
                "mutable dictionary snapshot boundary evidence in RewardScene.gd and Main.gd",
                {
                    "reward_scene_hits": len(reward_snapshot_hits),
                    "main_gd_hits": len(main_snapshot_hits),
                },
                main_gd_rel,
            ))
        if not reward_state_hits or not main_state_hits:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                _owner.codec.Stage.CONTENT,
                "_reward_selection_state_by_context",
                "internal selection state coupling evidence in RewardScene.gd and Main.gd",
                {
                    "reward_scene_hits": len(reward_state_hits),
                    "main_gd_hits": len(main_state_hits),
                },
                reward_gd_rel,
            ))

    owners_preserved = all(
        p in raw_map and len(raw_map[p]) > 0 for p in _owner.CORE_REWARD_SERVICE_PATHS
    )
    if not owners_preserved:
        missing_owners = [
            p for p in _owner.CORE_REWARD_SERVICE_PATHS if p not in raw_map or len(raw_map[p]) == 0
        ]
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            "preserved_domain_and_route_owners",
            list(_owner.CORE_REWARD_SERVICE_PATHS),
            {"missing_or_empty": missing_owners},
            _owner.CORE_REWARD_SERVICE_PATHS[0],
        ))
    return owners_preserved


def _committed_baseline_proves_historical_coupling(_owner, root: Path, baseline_rel: str) -> bool:
    """Return True iff committed baseline exists, is self-consistent, and records pre-adoption coupling."""
    try:
        raw_base = _owner._safe_read_bytes(root, baseline_rel, allow_logs=False)
        committed_doc = _owner.codec.strict_json_loads(raw_base)
    except (_owner.codec.CodecError, UnicodeDecodeError, ValueError, OSError):
        return False
    if type(committed_doc) is not dict:
        return False
    committed_dg = committed_doc.get("content_digest")
    body_copy = {k: v for k, v in committed_doc.items() if k != "content_digest"}
    if committed_dg != _owner.codec.canonical_digest(body_copy):
        return False
    rb = committed_doc.get("replacement_boundary")
    if type(rb) is not dict:
        return False
    pce = rb.get("production_coupling_evidence")
    if type(pce) is not dict:
        return False
    reward_gd_rel = "Game.Godot/Scripts/RewardScene.gd"
    main_gd_rel = "Game.Godot/Scripts/Main.gd"
    checks = (
        (pce.get("resolve_reward_for_test"), (reward_gd_rel, main_gd_rel)),
        (pce.get("skip_remaining_rewards_for_test"), (reward_gd_rel, main_gd_rel)),
        (pce.get("ui_for_test_hooks"), (reward_gd_rel,)),
        (pce.get("mutable_dictionary_snapshot_reads"), (reward_gd_rel, main_gd_rel)),
        (pce.get("internal_selection_state_access"), (reward_gd_rel, main_gd_rel)),
    )
    for bucket, req_keys in checks:
        if type(bucket) is not dict:
            return False
        for rk in req_keys:
            hits = bucket.get(rk)
            if type(hits) is not list or len(hits) == 0:
                return False
    return True


def _audit_ac2_replacement_boundary(_owner, raw_map: dict[str, bytes], diagnostics: list[dict[str, Any]], *, post_adoption_decoupling_allowed: bool) -> dict[str, Any]:
    reward_gd_rel = "Game.Godot/Scripts/RewardScene.gd"
    main_gd_rel = "Game.Godot/Scripts/Main.gd"
    reward_gd_raw = raw_map.get(reward_gd_rel, b"")
    main_gd_raw = raw_map.get(main_gd_rel, b"")

    reward_resolve_hits = _owner._find_line_hits(reward_gd_raw, "ResolveRewardForTest") if reward_gd_raw else []
    main_resolve_hits = _owner._find_line_hits(main_gd_raw, "ResolveRewardForTest") if main_gd_raw else []
    reward_skip_hits = _owner._find_line_hits(reward_gd_raw, "SkipRemainingRewardsForTest") if reward_gd_raw else []
    main_skip_hits = _owner._find_line_hits(main_gd_raw, "SkipRemainingRewardsForTest") if main_gd_raw else []
    ui_for_test_hits = _owner._find_ui_for_test_hits(reward_gd_raw) if reward_gd_raw else []
    reward_snapshot_hits = _owner._find_line_hits(reward_gd_raw, "GetRewardOfferSnapshotForScene") if reward_gd_raw else []
    main_snapshot_hits = _owner._find_line_hits(main_gd_raw, "GetRewardOfferSnapshotForScene") if main_gd_raw else []
    reward_state_hits = _owner._find_line_hits(reward_gd_raw, "_reward_selection_state_by_context") if reward_gd_raw else []
    main_state_hits = _owner._find_line_hits(main_gd_raw, "_reward_selection_state_by_context") if main_gd_raw else []

    owners_preserved = _verify_scope_original_couplings(
        _owner, reward_gd_rel, main_gd_rel, raw_map, reward_resolve_hits, main_resolve_hits,
        reward_skip_hits, main_skip_hits, ui_for_test_hits, reward_snapshot_hits, main_snapshot_hits,
        reward_state_hits, main_state_hits, post_adoption_decoupling_allowed, diagnostics,
    )

    return _describe_scope_replacement_boundary(
        _owner, reward_gd_rel, main_gd_rel, reward_resolve_hits, main_resolve_hits, reward_skip_hits,
        main_skip_hits, ui_for_test_hits, reward_snapshot_hits, main_snapshot_hits, reward_state_hits,
        main_state_hits, owners_preserved,
    )
