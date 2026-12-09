"""Ch4 seed fixture."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _seed_chapter4_sources(_owner, root):
    src_gdd = _owner._put_bytes(root, "sources/reward-gdd.md", "# Reward Flow\n\nPlayer selects one reward and returns to map.\n")
    source_entries = [{"path": "sources/reward-gdd.md", "source_type": "markdown", "sha256": _owner.codec.raw_digest(src_gdd)}]
    manifest_digest = _owner.codec.canonical_digest(source_entries)
    source_revision = "source-set:" + manifest_digest[7:31]
    manifest_raw = _owner._put_json(root, "sources/source-manifest.json", {
        "schema_version": "chapter3.source-manifest.v1",
        "source_revision": source_revision,
        "manifest_sha256": manifest_digest,
        "sources": source_entries,
    })
    ledger_raw = _owner._put_json(root, "sources/source-blocks.json", {
        "schema_version": "newrouge.source-blocks.v1",
        "source_revision": source_revision,
        "source_manifest_sha256": manifest_digest,
        "blocks": [{"block_id": "BLK-REWARD-1", "source_path": "sources/reward-gdd.md"}],
    })
    proof_raw = _owner._put_json(root, "evidence/admission-proof.json", {"selected_candidate": "cand-1"})

    _owner._put_bytes(root, "Game.Core/Contracts/EventTypes.cs",
               'namespace Game.Core.Contracts;\n/// <summary>Canonical domain event type constants.</summary>\n'
               'public static class EventTypes { public const string RewardOffered = "core.reward.offered"; }\n')
    reward_cmd_raw = _owner._put_bytes(root, "Game.Core/Contracts/Reward/SelectRewardCommand.cs",
                                "namespace Game.Core.Contracts.Reward;\n"
                                "/// <summary>Production command to select a locked reward option.</summary>\n"
                                "public sealed record SelectRewardCommand(string RunId, int OptionIndex);\n")
    reward_state_raw = _owner._put_bytes(root, "Game.Core/Contracts/Reward/RewardReadOnlyState.cs",
                                  "using System.Collections.Generic;\nnamespace Game.Core.Contracts.Reward;\n"
                                  "/// <summary>Read-only reward state snapshot exposed by RewardStateOwner.</summary>\n"
                                  "public sealed record RewardReadOnlyState(string RunId, IReadOnlyList<string> Options, bool Locked);\n")
    adapter_raw = _owner._put_bytes(root, "Game.Godot/Adapters/RewardSceneAdapter.cs",
                             "namespace Game.Godot.Adapters;\npublic sealed class RewardSceneAdapter { public void OnSelectOption(int index) { } }\n")
    scene_raw = _owner._put_bytes(root, "Game.Godot/Scenes/RewardScene.tscn",
                           '[gd_scene load_steps=1 format=3]\n[node name="RewardScene" type="Control"]\n[node name="ConfirmButton" type="Button" parent="."]\n')
    resource_raw = _owner._put_bytes(root, "Game.Godot/Resources/RewardTheme.tres",
                              '[gd_resource type="Resource" script_class="RewardThemeResource" format=3]\n[resource]\n')
    overlay_raw = _owner._put_bytes(root, "docs/architecture/overlays/PRD-REWARD/08/08-Feature-Slice-Reward.md",
                             "---\nPRD-ID: PRD-REWARD\nTitle: Reward Feature Slice\nArch-Refs: [docs/architecture/base/08.md]\nADRs: [ADR-0040]\nTest-Refs: [Game.Core.Tests/RewardTests.cs]\n---\n\n# Reward Feature Slice\n\n- NG-0101, NG-0102\n")
    return manifest_digest, source_revision, manifest_raw, ledger_raw, proof_raw, reward_cmd_raw, reward_state_raw, adapter_raw, scene_raw, resource_raw, overlay_raw


def _seed_chapter4_task_policy(_owner, root, plan_id):
    _owner._put_json(root, ".taskmaster/tasks/tasks.json", {
        "master": {
            "tasks": [
                {"id": 101, "title": "Reward Core Commands", "description": "Core", "status": "done", "priority": "high", "dependencies": [], "details": "Story: B-ROUTE-win", "testStrategy": "xUnit"},
                {"id": 102, "title": "Reward Scene Binding", "description": "UI", "status": "in-progress", "priority": "medium", "dependencies": [101], "details": "Story: B-ROUTE-win", "testStrategy": "GdUnit4"},
            ]
        }
    })
    _owner._put_json(root, ".taskmaster/tasks/tasks_back.json", [
        {
            "id": "NG-0101", "taskmaster_id": 101, "title": "Reward Core Commands", "status": "done",
            "layer": "core", "owner": "architecture", "labels": ["b-route", "3c-compiled"],
            "contractRefs": ["core.reward.offered"], "overlay_refs": ["docs/architecture/overlays/PRD-REWARD/08/08-Feature-Slice-Reward.md"],
            "requirement_ids": ["RQ-REWARD-1"], "source_refs": [f"docs/planning/b-route/plans/{plan_id}/1.json"],
            "evidence_refs": [f"docs/planning/b-route/bindings/{plan_id}/1.json"],
            "acceptance": ["Preserve option order. Refs: Game.Core/Contracts/Reward/SelectRewardCommand.cs"],
            "semantic_review_tier": "targeted",
        },
        {
            "id": "NG-0102", "taskmaster_id": 102, "title": "Reward Scene Binding", "status": "in-progress",
            "layer": "adapter", "owner": "architecture", "labels": ["b-route", "3c-compiled"],
            "contractRefs": ["core.reward.offered"], "overlay_refs": ["docs/architecture/overlays/PRD-REWARD/08/08-Feature-Slice-Reward.md"],
            "requirement_ids": ["RQ-REWARD-1"], "source_refs": [f"docs/planning/b-route/plans/{plan_id}/1.json"],
            "evidence_refs": [f"docs/planning/b-route/bindings/{plan_id}/1.json"],
            "acceptance": ["Thin adapter forwards command. Refs: Game.Godot/Adapters/RewardSceneAdapter.cs"],
            "semantic_review_tier": "targeted",
        },
    ])
    _owner._put_json(root, ".taskmaster/tasks/tasks_gameplay.json", [])

    policy_rel = _owner.records.BASE + "policy.v1.json"
    policy_raw = _owner._put_json(root, policy_rel, {
        "schema_version": "newrouge.b-route-policy.v1",
        "policy_id": "policy-main",
        "policy_revision": 1,
        "switch_boundary": {"default_route": "A", "a_write_allowed": True, "allowed_a_operations": ["resume-task"], "authority_refs": []},
        "frozen_a_refs": [],
    })
    policy_ref = _owner._typed_ref(policy_rel, "newrouge.b-route-policy.v1", "policy-main", 1, policy_raw)
    return policy_rel, policy_raw, policy_ref


def _seed_chapter4_plan(
    _owner, root, plan_id, manifest_digest, source_revision, manifest_raw, ledger_raw, proof_raw,
):
    source_identity = {
        "manifest_ref": _owner._owned_ref("source_manifest", "sources/source-manifest.json", [("sources/source-manifest.json", manifest_raw)]),
        "ledger_ref": _owner._owned_ref("source_ledger", "sources/source-blocks.json", [("sources/source-blocks.json", ledger_raw)]),
        "source_revision": source_revision,
        "source_manifest_digest": manifest_digest,
    }
    proof_ref = _owner._owned_ref("planning_proof", "evidence/admission-proof.json", [("evidence/admission-proof.json", proof_raw)])
    reward_parts = _owner._four_parts(domain=True, adapter=True, binding=True, scene=True)
    req_ver = [{
        "requirement_id": "RQ-REWARD-1", "disposition": "flow", "flow_id": "FLOW-REWARD",
        "rationale": "Verified by reward flow.", "sink_id": None, "verification_ref": None,
        "authority_ref": None, "evidence_ids": [],
    }]
    plan_rel = _owner.records.BASE + f"plans/{plan_id}/1.json"
    plan_raw = _owner._put_json(root, plan_rel, {
        "schema_version": "newrouge.b-route-plan.v1",
        "plan_id": plan_id,
        "revision": 1,
        "source_identity": source_identity,
        "requirements": [{"requirement_id": "RQ-REWARD-1", "source_block_ids": ["BLK-REWARD-1"], "acceptance_intent": "Reward selection preserves locked order.", "non_task_sinks": []}],
        "definitions": {
            "flows": [{
                "id": "FLOW-REWARD", "requirement_ids": ["RQ-REWARD-1"],
                "entry": "EnterRewardScreen", "entry_condition": "Combat victory awards reward options.", "success_end": "ReturnToMap",
                "branches": [
                    {"kind": "failure", "rationale": "Reject invalid option.", "description": "Keep reward screen open."},
                    {"kind": "cancel", "rationale": "Allow skip reward.", "description": "Close without granting card."},
                    {"kind": "return", "rationale": "Return to map node.", "description": "Navigate back to map."},
                ],
                "handoffs": [],
                "state_owners": [{"kind": "state", "definition_id": "STATE-REWARD", "owner_plan_id": plan_id, "owner_revision": 1}],
                "parts": reward_parts,
                "observable_result": "Selected reward granted and player returns to map.",
                "verification_targets": ["RewardFlowTests"],
                "loops": [],
            }],
            "commands": [{
                "id": "CMD-SELECT-REWARD", "requirement_ids": ["RQ-REWARD-1"],
                "responsibility": "Select one locked reward option through domain command.",
                "uses": [{"kind": "state", "definition_id": "STATE-REWARD", "owner_plan_id": plan_id, "owner_revision": 1}],
            }],
            "states": [{
                "id": "STATE-REWARD", "requirement_ids": ["RQ-REWARD-1"],
                "responsibility": "Single authoritative owner of reward options.",
                "uses": [],
            }],
        },
        "logical_references": [],
        "requirement_verification": req_ver,
        "requirement_route_memberships": [{"requirement_id": "RQ-REWARD-1", "flow_id": "FLOW-REWARD", "observable_role": "Observe reward selection."}],
        "requirement_evidence": [],
        "evidence_source_refs": [],
        "coverage_table": [{k: v for k, v in r.items() if k != "evidence_ids"} for r in req_ver],
        "applicability": [{"requirement_id": "RQ-REWARD-1", "disposition": "flow", "rationale": "Verified by reward flow.", "other_verification_refs": []}],
        "adoption_proof_refs": [proof_ref],
        "lineage": {"previous_plan_ref": None, "change_summary": "Initial 3B plan for AC-1.", "identity_alignment": []},
    })
    plan_ref = _owner._typed_ref(plan_rel, "newrouge.b-route-plan.v1", plan_id, 1, plan_raw)
    return source_identity, reward_parts, plan_rel, plan_raw, plan_ref


def _seed_chapter4_committed_authority(
    _owner, root, scope_id, plan_id, policy_rel, policy_raw, policy_ref, source_identity, reward_parts,
    plan_rel, plan_raw, plan_ref,
):
    bind_rel = _owner.records.BASE + f"bindings/{plan_id}/1.json"
    bind_raw = _owner._put_json(root, bind_rel, {
        "schema_version": "newrouge.b-route-binding.v1",
        "plan_id": plan_id, "binding_revision": 1, "plan_ref": plan_ref, "stage": "3C",
        "task_mappings": [
            {"task_id": 101, "view_refs": [{"view": "back", "business_id": "NG-0101"}], "requirement_ids": ["RQ-REWARD-1"], "flow_ids": ["FLOW-REWARD"], "part_kinds": ["domain_rules"], "roles": ["producer"], "obligation_ids": ["OBL-REWARD-CORE"]},
            {"task_id": 102, "view_refs": [{"view": "back", "business_id": "NG-0102"}], "requirement_ids": ["RQ-REWARD-1"], "flow_ids": ["FLOW-REWARD"], "part_kinds": ["csharp_adapter", "binding", "scene"], "roles": ["consumer"], "obligation_ids": ["OBL-REWARD-WIRE"]},
        ],
        "parts": reward_parts,
        "implementation_objects": [],
        "obligations": [
            {"id": "OBL-REWARD-CORE", "requirement_ids": ["RQ-REWARD-1"], "flow_ids": ["FLOW-REWARD"], "test_ids": ["RewardDomainTests"], "responsibility": "Verify reward selection.", "verification_refs": []},
            {"id": "OBL-REWARD-WIRE", "requirement_ids": ["RQ-REWARD-1"], "flow_ids": ["FLOW-REWARD"], "test_ids": ["RewardAdapterTests"], "responsibility": "Verify adapter wiring.", "verification_refs": []},
        ],
        "manifest_refs": [],
        "other_verification_refs": [],
    })
    bind_ref = _owner._typed_ref(bind_rel, "newrouge.b-route-binding.v1", plan_id, 1, bind_raw)

    origins_rel = _owner.records.BASE + "task-origins.v1.json"
    origins_raw = _owner._put_json(root, origins_rel, {
        "schema_version": "newrouge.b-route-origins.v1",
        "origins_id": "task-origins", "revision": 1,
        "tasks": [
            {"task_id": 101, "source_refs": [source_identity["manifest_ref"]], "plan_refs": [plan_ref], "binding_refs": [bind_ref]},
            {"task_id": 102, "source_refs": [source_identity["manifest_ref"]], "plan_refs": [plan_ref], "binding_refs": [bind_ref]},
        ],
        "frozen_legacy_refs": [],
    })
    origins_ref = _owner._typed_ref(origins_rel, "newrouge.b-route-origins.v1", "task-origins", 1, origins_raw)

    targets_boot = [
        {"path": p, "before_digest": None, "after_digest": _owner.codec.raw_digest(r), "verification_mode": "immutable_bytes", "codec_version": None, "projection_digest": _owner.codec.raw_digest(r)}
        for p, r in ((policy_rel, policy_raw), (plan_rel, plan_raw), (bind_rel, bind_raw), (origins_rel, origins_raw))
    ]
    boot_rel = _owner.records.BASE + "commits/OP-BOOTSTRAP-3C.json"
    boot_raw = _owner._put_json(root, boot_rel, {
        "schema_version": "newrouge.b-route-commit.v1",
        "operation_id": "OP-BOOTSTRAP-3C", "revision": 1,
        "operation_digest": _owner.codec.canonical_digest({"bootstrap": "OP-BOOTSTRAP-3C", "scope": scope_id}),
        "scopes": [scope_id], "authority": [], "targets": targets_boot,
        "plan_refs": [plan_ref], "binding_refs": [bind_ref],
        "resolved_definitions": [{"kind": "state", "definition_id": "STATE-REWARD", "plan_ref": plan_ref}],
        "result": {"target_paths": [t["path"] for t in targets_boot], "scope_ids": [scope_id]},
    })
    boot_ref = _owner._typed_ref(boot_rel, "newrouge.b-route-commit.v1", "OP-BOOTSTRAP-3C", 1, boot_raw)

    _owner._put_json(root, _owner.records.CATALOG_PATH, {
        "schema_version": "newrouge.b-route-catalog.v1",
        "catalog_id": "catalog", "revision": 1,
        "policy_ref": policy_ref, "origins_ref": origins_ref,
        "scope_heads": [{"scope_id": scope_id, "plan_refs": [plan_ref], "binding_refs": [bind_ref], "receipt_ref": boot_ref}],
        "definition_owners": [
            {"kind": "command", "definition_id": "CMD-SELECT-REWARD", "plan_ref": _owner.copy.deepcopy(plan_ref)},
            {"kind": "flow", "definition_id": "FLOW-REWARD", "plan_ref": _owner.copy.deepcopy(plan_ref)},
            {"kind": "state", "definition_id": "STATE-REWARD", "plan_ref": _owner.copy.deepcopy(plan_ref)},
        ],
        "task_index": [
            {"task_id": 101, "plan_refs": [plan_ref], "binding_refs": [bind_ref]},
            {"task_id": 102, "plan_refs": [plan_ref], "binding_refs": [bind_ref]},
        ],
    })
    return bind_ref, origins_ref, boot_ref


def _build_chapter4_commit_request(
    _owner, scope_id, plan_id, op_id, reward_cmd_raw, reward_state_raw, adapter_raw, scene_raw,
    resource_raw, overlay_raw,
):
    request_doc = {
        "schema_version": _owner.ch4_binding.REQUEST_SCHEMA,
        "producer": _owner.ch4_binding.PRODUCER,
        "operation_id": op_id,
        "plan_id": plan_id,
        "scope_id": scope_id,
        "reason": "Refine reward 3C binding into Stage-4 contracts and four-part definitions.",
        "commands": [{
            "id": "CMD-SELECT-REWARD", "owner": "RewardStateOwner",
            "preconditions": ["Reward session is active and unlocked."],
            "postconditions": ["Selected option is locked and reward granted once."],
            "invariants": ["Option ordering stays immutable."],
            "responsible_task_ids": [101], "availability": "existing",
            "expected_type": "Game.Core.Contracts.Reward.SelectRewardCommand",
            "target_ref": _owner._owned_ref("contract", "Game.Core/Contracts/Reward/SelectRewardCommand.cs", [("Game.Core/Contracts/Reward/SelectRewardCommand.cs", reward_cmd_raw)]),
            "later_checks": ["type", "compile"],
            "contract_ref": "Game.Core/Contracts/Reward/SelectRewardCommand.cs",
            "handoff": "RewardSceneAdapter -> SelectRewardCommand -> RewardStateOwner",
        }],
        "read_only_states": [{
            "id": "STATE-REWARD", "single_owner": "RewardStateOwner",
            "read_only_views": ["RewardReadOnlyState"], "forbidden_direct_writers": ["adapter", "ui"],
            "responsible_task_ids": [101], "availability": "existing",
            "expected_type": "Game.Core.Contracts.Reward.RewardReadOnlyState",
            "target_ref": _owner._owned_ref("contract", "Game.Core/Contracts/Reward/RewardReadOnlyState.cs", [("Game.Core/Contracts/Reward/RewardReadOnlyState.cs", reward_state_raw)]),
            "later_checks": ["type", "compile"],
            "contract_ref": "Game.Core/Contracts/Reward/RewardReadOnlyState.cs",
            "handoff": "RewardStateOwner exposes RewardReadOnlyState snapshot",
        }],
        "adapters": [{
            "id": "ADP-REWARD-SCENE", "dependencies": ["RewardStateOwner", "SelectRewardCommand"],
            "lifecycle": "Ready -> BindSignals -> ForwardCommands -> ExitTreeUnbind",
            "arbitrates_domain_rules": False, "direct_state_mutation": False,
            "responsible_task_ids": [102], "availability": "existing",
            "expected_type": "Game.Godot.Adapters.RewardSceneAdapter",
            "target_ref": _owner._owned_ref("implementation_reference", "Game.Godot/Adapters/RewardSceneAdapter.cs", [("Game.Godot/Adapters/RewardSceneAdapter.cs", adapter_raw)]),
            "later_checks": ["type", "compile", "binding"],
        }],
        "bindings": [{
            "id": "BIND-REWARD-CONTROLS",
            "control_to_target": [{
                "control": "ConfirmButton.pressed", "target_object": "RewardSceneAdapter.OnSelectOption",
                "target_resource": "Game.Godot/Resources/RewardTheme.tres",
                "via_command": "CMD-SELECT-REWARD", "reads_state": "STATE-REWARD", "direct_state_write": False,
            }],
            "responsible_task_ids": [102], "availability": "existing",
            "expected_type": "RewardThemeResource",
            "target_ref": _owner._owned_ref("implementation_reference", "Game.Godot/Resources/RewardTheme.tres", [("Game.Godot/Resources/RewardTheme.tres", resource_raw)]),
            "later_checks": ["type", "compile", "binding"],
        }],
        "scenes_and_resources": [{
            "id": "SCENE-REWARD", "kind": "scene",
            "scene_entry": ["CombatVictory -> RewardScene"], "scene_return": ["RewardSelected -> MapScene"],
            "responsible_task_ids": [102], "availability": "existing", "expected_type": "Control",
            "target_ref": _owner._owned_ref("implementation_reference", "Game.Godot/Scenes/RewardScene.tscn", [("Game.Godot/Scenes/RewardScene.tscn", scene_raw)]),
            "later_checks": ["binding", "engine"],
        }],
        "obligations": [{
            "id": "OBL-REWARD-STAGE4", "requirement_ids": ["RQ-REWARD-1"], "flow_ids": ["FLOW-REWARD"],
            "test_ids": ["RewardStage4ContractTests"],
            "responsibility": "Verify Stage-4 command pre/post/inv and read-only state boundary.",
            "task_ids": [101, 102],
            "verification_refs": [_owner._owned_ref("overlay", "docs/architecture/overlays/PRD-REWARD/08/08-Feature-Slice-Reward.md", [("docs/architecture/overlays/PRD-REWARD/08/08-Feature-Slice-Reward.md", overlay_raw)])],
        }],
        "ui_slice": {
            "applicable": True,
            "rationale": "Reward screen has interactive selection controls.",
            "inputs": ["ConfirmButton.pressed"],
            "methods": ["RewardSceneAdapter.OnSelectOption"],
            "wiring": ["ConfirmButton.pressed -> RewardSceneAdapter.OnSelectOption -> CMD-SELECT-REWARD"],
            "human_zones": ["layout", "art", "animation"],
            "modified_zones": [],
            "direct_state_writes": [],
        },
    }
    return request_doc


def _seed_chapter4_commit_workspace(_owner, root: Path, source_root: Path) -> dict[str, Any]:
    """Create a committed 3C B-route workspace ready for real 6-stage Chapter 4 commit lifecycle."""
    _owner._copy_repo_schemas_and_adr(source_root, root)
    scope_id = "scope-e2e-win"
    plan_id = "plan-win-reward"
    op_id = "OP-WIN-CH4-01"

    manifest_digest, source_revision, manifest_raw, ledger_raw, proof_raw, reward_cmd_raw, reward_state_raw, adapter_raw, scene_raw, resource_raw, overlay_raw = _seed_chapter4_sources(
        _owner, root,
    )

    # Live triplet with BOTH done (101) and in-progress (102) tasks that MUST be preserved!
    policy_rel, policy_raw, policy_ref = _seed_chapter4_task_policy(_owner, root, plan_id)

    source_identity, reward_parts, plan_rel, plan_raw, plan_ref = _seed_chapter4_plan(
        _owner, root, plan_id, manifest_digest, source_revision, manifest_raw, ledger_raw, proof_raw,
    )

    bind_ref, origins_ref, boot_ref = _seed_chapter4_committed_authority(
        _owner, root, scope_id, plan_id, policy_rel, policy_raw, policy_ref, source_identity,
        reward_parts, plan_rel, plan_raw, plan_ref,
    )

    request_doc = _build_chapter4_commit_request(
        _owner, scope_id, plan_id, op_id, reward_cmd_raw, reward_state_raw, adapter_raw, scene_raw,
        resource_raw, overlay_raw,
    )
    req_rel = "logs/ci/test-inputs/ch4-commit-request.json"
    _owner._put_json(root, req_rel, request_doc)
    return {
        "op_id": op_id,
        "scope_id": scope_id,
        "plan_id": plan_id,
        "request_rel": req_rel,
        "request_doc": request_doc,
    }
