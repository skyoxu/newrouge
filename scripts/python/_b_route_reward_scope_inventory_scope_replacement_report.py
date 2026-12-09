"""Scope replacement report."""

from __future__ import annotations

def _describe_scope_replacement_boundary(
    _owner, reward_gd_rel, main_gd_rel, reward_resolve_hits, main_resolve_hits, reward_skip_hits,
    main_skip_hits, ui_for_test_hits, reward_snapshot_hits, main_snapshot_hits, reward_state_hits,
    main_state_hits, owners_preserved,
):
    return {
        "production_coupling_evidence": {
            "resolve_reward_for_test": {
                reward_gd_rel: reward_resolve_hits,
                main_gd_rel: main_resolve_hits,
            },
            "skip_remaining_rewards_for_test": {
                reward_gd_rel: reward_skip_hits,
                main_gd_rel: main_skip_hits,
            },
            "ui_for_test_hooks": {
                reward_gd_rel: ui_for_test_hits,
            },
            "mutable_dictionary_snapshot_reads": {
                reward_gd_rel: reward_snapshot_hits,
                main_gd_rel: main_snapshot_hits,
            },
            "internal_selection_state_access": {
                reward_gd_rel: reward_state_hits,
                main_gd_rel: main_state_hits,
            },
        },
        "replacement_responsibilities": {
            "controlled_production_command": {
                "owner_layer": "Game.Core",
                "bcl_only": True,
                "responsibility": (
                    "Governed production claim, pass/skip, and route-return command "
                    "replacing ResolveRewardForTest, SkipRemainingRewardsForTest, and UI *ForTest production hooks."
                ),
            },
            "immutable_readonly_state": {
                "owner_layer": "Game.Core",
                "bcl_only": True,
                "responsibility": (
                    "Immutable read-only Reward presentation snapshot replacing mutable "
                    "Dictionary state exchange from GetRewardOfferSnapshotForScene and direct "
                    "_reward_selection_state_by_context access."
                ),
            },
            "thin_csharp_scene_adapter": {
                "owner_layer": "Game.Godot",
                "scene_path": _owner.STANDALONE_REWARD_SCENE,
                "responsibility": (
                    "Thin C# adapter bridging standalone Reward.tscn controls to the "
                    "controlled production command and read-only snapshot while preserving "
                    "duplicate-submit guard, manual visual zones, and route return ownership."
                ),
            },
        },
        "preserved_domain_and_route_owners": list(_owner.CORE_REWARD_SERVICE_PATHS),
        "existing_domain_and_route_owners_preserved": owners_preserved,
        "existing_flow_declared_failed_by_naming_alone": False,
        "future_api_class_or_node_names_prefrozen": False,
    }
