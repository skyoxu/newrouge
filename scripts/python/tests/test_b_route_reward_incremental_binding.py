#!/usr/bin/env python3
"""Unit and integration tests for Story 5.3 Reward incremental Task & Stage-4/5 binding."""
from __future__ import annotations

import argparse
import ast
import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_PYTHON = REPO_ROOT / "scripts" / "python"
if str(SCRIPTS_PYTHON) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_PYTHON))

import _b_route_chapter4_binding as ch4_svc
import _b_route_codec as codec
import _b_route_commit_projection as commit_projection
import _b_route_records as records
import _b_route_reward_incremental_binding as reward_bind
import _b_route_source_audit as source_audit
import _b_route_stage5_obligations as s5_svc
import _chapter5_contract_bindings as contract_bindings
import dev_cli
import dev_cli_builders
import reconcile_b_route_chapter5_readiness as ch5_cli
import verify_b_route_reward_incremental_binding as verify_cli


def _encode(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=True, allow_nan=False, indent=2) + "\n").encode("utf-8")


def _write_bytes(dest: Path, rel: str, raw: bytes) -> None:
    target = dest.joinpath(*rel.split("/"))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)


def _owned_ref_for(root: Path, owner: str, rel: str) -> dict:
    if owner == "contract":
        cs = records._Bytes({}, root).contracts()
        bound = contract_bindings.resolve_contract(Path("."), rel, sources=cs)
        assert bound is not None
        fpaths = sorted({r["path"] for r in bound.get("bindings", []) if isinstance(r, dict) and r.get("path")})
        return {
            "owner": owner,
            "ref": rel,
            "files": [{"path": p, "raw_digest": codec.raw_digest(cs[p])} for p in fpaths],
        }
    raw = (root / rel).read_bytes()
    return {
        "owner": owner,
        "ref": rel,
        "files": [{"path": rel, "raw_digest": codec.raw_digest(raw)}],
    }


def _stage_synthesized_post_5_3_repo(dest: Path, *, with_readiness_logs: bool = True) -> None:
    """Build a schema-valid post-5.3 workspace from REPO_ROOT when live catalog is still at rev 1."""
    reward_bind._seed_clean_stage5_workspace(REPO_ROOT, dest, reward_bind.DEFAULT_PLAN_ID)

    # Copy Story 5.2 rev-1 receipt and plan, compacting unreferenced logs/ pins in synthesized fixture
    plan_id = reward_bind.DEFAULT_PLAN_ID
    plan_rel = f"docs/planning/b-route/plans/{plan_id}/1.json"
    adopt_rel = f"docs/planning/b-route/commits/{reward_bind.DEFAULT_ADOPTION_OPERATION_ID}.json"
    for rel in (plan_rel, adopt_rel, reward_bind.POLICY_PATH):
        _write_bytes(dest, rel, (REPO_ROOT / rel).read_bytes())
    synth_ref_logs: set[str] = set()
    for f_rel in (plan_rel, reward_bind.POLICY_PATH, reward_bind.ORIGINS_PATH):
        fp = dest / f_rel
        if fp.is_file():
            reward_bind._collect_log_refs_in_formal_doc(
                codec.strict_json_loads(fp.read_bytes()), synth_ref_logs
            )
    adopt_doc_synth = codec.strict_json_loads((dest / adopt_rel).read_bytes())
    adopt_doc_synth["authority"] = [
        pin for pin in adopt_doc_synth["authority"]
        if not str(pin.get("path", "")).startswith("logs/") or pin.get("path") in synth_ref_logs
    ]
    _write_bytes(dest, adopt_rel, commit_projection.serialized(adopt_doc_synth))

    plan_raw = (dest / plan_rel).read_bytes()
    plan_doc = codec.strict_json_loads(plan_raw)
    plan_ref = commit_projection.reference(plan_rel, plan_raw)

    policy_raw = (dest / reward_bind.POLICY_PATH).read_bytes()
    policy_ref = commit_projection.reference(reward_bind.POLICY_PATH, policy_raw)

    # Ensure base 1..133 tasks exist and synthesize governed 134 (producer) & 135 (consumer)
    tm_before_raw = (REPO_ROOT / reward_bind.TASKS_MASTER_PATH).read_bytes()
    tb_before_raw = (REPO_ROOT / reward_bind.TASKS_BACK_PATH).read_bytes()
    tg_before_raw = (REPO_ROOT / reward_bind.TASKS_GAMEPLAY_PATH).read_bytes()

    tm_doc = codec.strict_json_loads(tm_before_raw)
    tb_doc = codec.strict_json_loads(tb_before_raw)
    tg_doc = codec.strict_json_loads(tg_before_raw)

    tm_doc["master"]["tasks"] = [r for r in tm_doc["master"]["tasks"] if r["id"] <= 133]
    tb_doc = [r for r in tb_doc if r["taskmaster_id"] <= 133]
    tg_doc = [r for r in tg_doc if r["taskmaster_id"] <= 133]

    prod_reqs = [
        "RQ-b023f383557a44c58cb257f2b6423191",
        "RQ-7258b9ff0d8143abb5043f4a1be0717d",
        "RQ-2e9059d66cb6412998562654864d72bb",
        "RQ-7542d890ab244da18e4337b76bb7bfff",
        "RQ-b338bebdaccc4fbba73e78bf878fc4ee",
    ]
    all_reqs = sorted({r["requirement_id"] for r in plan_doc["requirements"]})
    other_reqs = {"RQ-9f626520531f469baf53297cc6943a95", "RQ-6e256744b6e642c1881e7e4f29ac147c", "RQ-5dd6dfcf1478454fb8223dacacb31b02"}

    tm_doc["master"]["tasks"].extend([
        {
            "id": 134,
            "title": "Implement BCL-only Reward production commands, immutable presentation snapshot, and deterministic persistence rules",
            "description": "Pure C# BCL-only Game.Core governed Reward production commands and snapshot boundary.",
            "status": "pending",
            "priority": "P1",
            "dependencies": [84, 114],
            "overlay": reward_bind.OVERLAY_CONTRACTS_PATH,
            "contractRefs": [
                "core.autosave.written",
                "core.reward.offer.locked",
                "core.reward.offer.presented",
                "core.reward.offer.selected",
                "core.reward.offer.skipped",
                "core.run.continue.blocked",
            ],
            "subtasks": [],
        },
        {
            "id": 135,
            "title": "Implement standalone Reward.tscn C# thin adapter, production *ForTest decoupling, and GdUnit4 real-input verification",
            "description": "Standalone Reward.tscn thin C# adapter and GdUnit4 verification.",
            "status": "pending",
            "priority": "P1",
            "dependencies": [61, 83, 85, 115, 128, 134],
            "overlay": reward_bind.OVERLAY_CONTRACTS_PATH,
            "contractRefs": [
                "core.reward.offer.locked",
                "core.reward.offer.presented",
                "core.reward.offer.selected",
                "core.reward.offer.skipped",
                "core.run.continue.blocked",
            ],
            "subtasks": [],
        },
    ])
    back_id_by_tm = {r["taskmaster_id"]: r["id"] for r in tb_doc}
    gp_id_by_tm = {r["taskmaster_id"]: r["id"] for r in tg_doc}
    tb_doc.append({
        "id": "BR-T0134",
        "taskmaster_id": 134,
        "title": "Implement BCL-only Reward production commands, immutable presentation snapshot, and deterministic persistence rules",
        "description": "Pure C# BCL-only Game.Core governed Reward production commands and snapshot boundary.",
        "layer": "core",
        "priority": "P1",
        "status": "pending",
        "depends_on": [back_id_by_tm[84], back_id_by_tm[114]],
        "adr_refs": ["ADR-0004", "ADR-0005", "ADR-0021", "ADR-0032"],
        "chapter_refs": ["CH04", "CH05", "CH06", "CH07"],
        "overlay_refs": [reward_bind.OVERLAY_CONTRACTS_PATH, reward_bind.OVERLAY_SLICE_PATH],
        "contractRefs": [
            "core.autosave.written",
            "core.reward.offer.locked",
            "core.reward.offer.presented",
            "core.reward.offer.selected",
            "core.reward.offer.skipped",
            "core.run.continue.blocked",
        ],
        "semantic_refs": prod_reqs,
        "acceptance": [
            f"{rid}: Governed BCL-only Reward domain rule verified. Refs: Game.Core.Tests/Integration/MvgRewardOfferIntegrationTests.cs"
            for rid in prod_reqs
        ],
        "test_refs": ["Game.Core.Tests/Integration/MvgRewardOfferIntegrationTests.cs"],
        "test_strategy": ["unit", "integration"],
        "semantic_review_tier": "full",
    })
    tg_doc.append({
        "id": "GM-T0135",
        "taskmaster_id": 135,
        "title": "Implement standalone Reward.tscn C# thin adapter, production *ForTest decoupling, and GdUnit4 real-input verification",
        "description": "Standalone Reward.tscn thin C# adapter and GdUnit4 verification.",
        "layer": "adapter",
        "priority": "P1",
        "status": "pending",
        "depends_on": [gp_id_by_tm[61], gp_id_by_tm[83], gp_id_by_tm[85], gp_id_by_tm[115], gp_id_by_tm[128], "134"],
        "adr_refs": ["ADR-0004", "ADR-0005", "ADR-0021", "ADR-0032"],
        "chapter_refs": ["CH04", "CH05", "CH06", "CH07"],
        "overlay_refs": [reward_bind.OVERLAY_CONTRACTS_PATH, reward_bind.OVERLAY_SLICE_PATH],
        "contractRefs": [
            "core.reward.offer.locked",
            "core.reward.offer.presented",
            "core.reward.offer.selected",
            "core.reward.offer.skipped",
            "core.run.continue.blocked",
        ],
        "semantic_refs": all_reqs,
        "acceptance": [
            (
                f"{rid}: Non-flow governance/manual sink verified. Refs: {reward_bind.INCREMENTAL_GDD_PATH}"
                if rid in other_reqs
                else f"{rid}: Standalone Reward.tscn thin adapter verified. Refs: Tests.Godot/tests/Integration/Mvg/test_reward_input_journey.gd"
            )
            for rid in all_reqs
        ],
        "test_refs": [
            "Tests.Godot/tests/Integration/Mvg/test_reward_input_journey.gd",
            "Tests.Godot/tests/Integration/Mvg/test_reward_claim_idempotency.gd",
            "Tests.Godot/tests/Scenes/Reward/test_reward_scene_route_roundtrip.gd",
        ],
        "test_strategy": ["gdunit4", "integration"],
        "semantic_review_tier": "full",
    })

    tm_after_raw = commit_projection.serialized(tm_doc)
    tb_after_raw = commit_projection.serialized(tb_doc)
    tg_after_raw = commit_projection.serialized(tg_doc)
    _write_bytes(dest, reward_bind.TASKS_MASTER_PATH, tm_after_raw)
    _write_bytes(dest, reward_bind.TASKS_BACK_PATH, tb_after_raw)
    _write_bytes(dest, reward_bind.TASKS_GAMEPLAY_PATH, tg_after_raw)

    ref_crit = _owned_ref_for(dest, "manifest", reward_bind.MVG_CRITICAL_PATH)
    ref_full = _owned_ref_for(dest, "manifest", reward_bind.MVG_FULL_PATH)
    ref_pilot = _owned_ref_for(dest, "manifest", reward_bind.MVG_PILOT_PATH)
    ref_gdd = _owned_ref_for(dest, "other_verification", reward_bind.INCREMENTAL_GDD_PATH)
    ref_ov_c = _owned_ref_for(dest, "overlay", reward_bind.OVERLAY_CONTRACTS_PATH)
    ref_ov_s = _owned_ref_for(dest, "overlay", reward_bind.OVERLAY_SLICE_PATH)
    ref_scene = _owned_ref_for(dest, "implementation_reference", reward_bind.EXPECTED_SCENE_PATH)
    ref_lock = _owned_ref_for(dest, "implementation_reference", "Game.Core/Contracts/Offers/OfferLockSnapshot.cs")
    ref_save = _owned_ref_for(dest, "implementation_reference", "Game.Core/Contracts/Save/AutosaveSnapshot.cs")

    # Build 3C binding (1.json)
    b1_doc = {
        "schema_version": "newrouge.b-route-binding.v1",
        "plan_id": plan_id,
        "binding_revision": 1,
        "plan_ref": copy.deepcopy(plan_ref),
        "stage": "3C",
        "task_mappings": [
            {
                "task_id": 134,
                "view_refs": [{"view": "back", "business_id": "BR-T0134"}],
                "requirement_ids": prod_reqs,
                "flow_ids": [reward_bind.EXPECTED_FLOW_ID],
                "part_kinds": ["domain_rules", "binding"],
                "roles": ["producer"],
                "obligation_ids": ["OBL-3C-CORE"],
            },
            {
                "task_id": 135,
                "view_refs": [{"view": "gameplay", "business_id": "GM-T0135"}],
                "requirement_ids": all_reqs,
                "flow_ids": [reward_bind.EXPECTED_FLOW_ID],
                "part_kinds": ["csharp_adapter", "binding", "scene"],
                "roles": ["consumer"],
                "obligation_ids": ["OBL-3C-ADAPTER"],
            },
        ],
        "parts": [
            {"kind": "domain_rules", "applicability": "applicable", "rationale": "Core rules.", "responsibilities": ["Commands."]},
            {"kind": "csharp_adapter", "applicability": "applicable", "rationale": "Thin adapter.", "responsibilities": ["Adapter."]},
            {"kind": "binding", "applicability": "applicable", "rationale": "Contract reuse.", "responsibilities": ["Reuse."]},
            {"kind": "scene", "applicability": "applicable", "rationale": "Native Reward.tscn.", "responsibilities": ["Scene."]},
        ],
        "implementation_objects": [],
        "obligations": [
            {
                "id": "OBL-3C-CORE",
                "requirement_ids": prod_reqs,
                "flow_ids": [reward_bind.EXPECTED_FLOW_ID],
                "test_ids": ["reward-core"],
                "responsibility": "Core reward verification.",
                "verification_refs": [ref_full],
            },
            {
                "id": "OBL-3C-ADAPTER",
                "requirement_ids": all_reqs,
                "flow_ids": [reward_bind.EXPECTED_FLOW_ID],
                "test_ids": ["reward-input", "reward-idempotency", "reward-route"],
                "responsibility": "Thin adapter verification.",
                "verification_refs": [ref_full, ref_gdd],
            },
        ],
        "manifest_refs": [ref_full],
        "other_verification_refs": [ref_gdd],
    }
    b1_rel = f"docs/planning/b-route/bindings/{plan_id}/1.json"
    b1_raw = commit_projection.serialized(b1_doc)
    _write_bytes(dest, b1_rel, b1_raw)
    b1_ref = commit_projection.reference(b1_rel, b1_raw)

    # Build Stage-4 binding (2.json) via real ch4_svc._build_stage4_binding
    ch4_req = {
        "schema_version": ch4_svc.REQUEST_SCHEMA,
        "producer": ch4_svc.PRODUCER,
        "operation_id": reward_bind.DEFAULT_CH4_OPERATION_ID,
        "plan_id": plan_id,
        "scope_id": reward_bind.EXPECTED_LOGICAL_FLOW_KEY,
        "reason": "Stage-4 REUSE adequacy binding.",
        "commands": [
            {
                "id": cid,
                "owner": "RewardProductionStateOwner",
                "preconditions": ["Reward context active."],
                "postconditions": ["Deterministic single writeback or rejection."],
                "invariants": ["BCL-only Game.Core."],
                "responsible_task_ids": [134],
                "availability": "planned",
                "expected_type": "Game.Core.Services.Reward.RewardProductionCommandService",
                "target_ref": None,
                "later_checks": ["type", "compile"],
                "contract_ref": "Game.Core/Contracts/Events/RewardOfferSelectedEvent.cs",
                "handoff": f"RewardSceneThinAdapter -> {cid}",
            }
            for cid in reward_bind.REQUIRED_COMMAND_IDS
        ],
        "read_only_states": [
            {
                "id": "reward-offer-lock-state",
                "single_owner": "RewardProductionStateOwner",
                "read_only_views": ["OfferLockSnapshot"],
                "forbidden_direct_writers": ["adapter", "ui"],
                "responsible_task_ids": [134],
                "availability": "existing",
                "expected_type": "Game.Core.Contracts.Offers.OfferLockSnapshot",
                "target_ref": ref_lock,
                "later_checks": ["type", "compile"],
                "contract_ref": "Game.Core/Contracts/Offers/OfferLockSnapshot.cs",
                "handoff": "Immutable lock snapshot.",
            },
            {
                "id": "reward-presentation-snapshot-state",
                "single_owner": "RewardProductionStateOwner",
                "read_only_views": ["RewardPresentationSnapshot"],
                "forbidden_direct_writers": ["adapter", "ui"],
                "responsible_task_ids": [134],
                "availability": "planned",
                "expected_type": "Game.Core.Services.Reward.RewardPresentationSnapshot",
                "target_ref": None,
                "later_checks": ["type", "compile"],
                "contract_ref": "Game.Core/Contracts/Events/RewardOfferPresentedEvent.cs",
                "handoff": "Immutable presentation snapshot.",
            },
            {
                "id": "reward-persistence-and-route-state",
                "single_owner": "RewardProductionStateOwner",
                "read_only_views": ["AutosaveSnapshot"],
                "forbidden_direct_writers": ["adapter", "ui"],
                "responsible_task_ids": [134],
                "availability": "existing",
                "expected_type": "Game.Core.Contracts.Save.AutosaveSnapshot",
                "target_ref": ref_save,
                "later_checks": ["type", "compile"],
                "contract_ref": "Game.Core/Contracts/Save/AutosaveSnapshot.cs",
                "handoff": "Two-boundary autosave.",
            },
        ],
        "adapters": [{
            "id": "ADP-REWARD-THIN-SCENE",
            "dependencies": ["RewardProductionStateOwner", *reward_bind.REQUIRED_COMMAND_IDS],
            "lifecycle": "EnterTree -> RenderImmutableSnapshot -> ForwardGovernedCommands -> ExitTree",
            "arbitrates_domain_rules": False,
            "direct_state_mutation": False,
            "responsible_task_ids": [135],
            "availability": "planned",
            "expected_type": "Game.Godot.Scripts.Reward.RewardSceneThinAdapter",
            "target_ref": None,
            "later_checks": ["type", "compile", "binding"],
        }],
        "bindings": [{
            "id": "BIND-REWARD-SCENE-CONTROLS",
            "control_to_target": [
                {
                    "control": "RewardScene/VBox/CardList/CardSlot1..3/Body/ArtButton.pressed",
                    "target_object": "RewardSceneThinAdapter.OnSelectCandidate",
                    "target_resource": reward_bind.EXPECTED_SCENE_PATH,
                    "via_command": "reward-enter-and-lock-offers",
                    "reads_state": "reward-presentation-snapshot-state",
                    "direct_state_write": False,
                },
                {
                    "control": "RewardScene/VBox/Actions/ConfirmButton.pressed",
                    "target_object": "RewardSceneThinAdapter.OnConfirmPressed",
                    "target_resource": reward_bind.EXPECTED_SCENE_PATH,
                    "via_command": "reward-confirm-command",
                    "reads_state": "reward-presentation-snapshot-state",
                    "direct_state_write": False,
                },
                {
                    "control": "RewardScene/VBox/Actions/SkipButton.pressed",
                    "target_object": "RewardSceneThinAdapter.OnSkipPressed",
                    "target_resource": reward_bind.EXPECTED_SCENE_PATH,
                    "via_command": "reward-skip-command",
                    "reads_state": "reward-presentation-snapshot-state",
                    "direct_state_write": False,
                },
                {
                    "control": "RewardScene/CardChoiceOverlay/Shell/ChoiceVBox/ChoiceActions/BackButton.pressed",
                    "target_object": "RewardSceneThinAdapter.OnRouteReturnRequested",
                    "target_resource": reward_bind.EXPECTED_SCENE_PATH,
                    "via_command": "reward-route-return-command",
                    "reads_state": "reward-persistence-and-route-state",
                    "direct_state_write": False,
                },
            ],
            "responsible_task_ids": [135],
            "availability": "existing",
            "expected_type": "Control",
            "target_ref": ref_scene,
            "later_checks": ["type", "compile", "binding"],
        }],
        "scenes_and_resources": [{
            "id": "SCENE-REWARD-NATIVE",
            "kind": "scene",
            "scene_entry": ["CombatEndedEvent -> Game.Godot/Scenes/Reward.tscn"],
            "scene_return": ["RewardRouteOwnershipService -> Map or Boss Settlement"],
            "responsible_task_ids": [135],
            "availability": "existing",
            "expected_type": "Control",
            "target_ref": ref_scene,
            "later_checks": ["binding", "engine"],
        }],
        "obligations": [
            {
                "id": "OBL-REWARD-STAGE4-CORE-CONTRACTS",
                "requirement_ids": prod_reqs,
                "flow_ids": [reward_bind.EXPECTED_FLOW_ID],
                "test_ids": ["reward-core"],
                "responsibility": "Verify REUSE adequacy over M1 BCL-only contracts.",
                "task_ids": [134],
                "verification_refs": [ref_ov_c, ref_ov_s],
            },
            {
                "id": "OBL-REWARD-STAGE4-THIN-ADAPTER",
                "requirement_ids": all_reqs,
                "flow_ids": [reward_bind.EXPECTED_FLOW_ID],
                "test_ids": ["reward-input", "reward-idempotency", "reward-route"],
                "responsibility": "Verify Reward.tscn thin C# adapter and protected human zones.",
                "task_ids": [135],
                "verification_refs": [ref_ov_c, ref_ov_s, ref_gdd],
            },
        ],
        "ui_slice": {
            "applicable": True,
            "rationale": "Standalone Reward.tscn thin adapter.",
            "inputs": ["ArtButton.pressed", "ConfirmButton.pressed", "SkipButton.pressed", "BackButton.pressed"],
            "methods": ["OnSelectCandidate", "OnConfirmPressed", "OnSkipPressed", "OnRouteReturnRequested"],
            "wiring": ["ConfirmButton.pressed -> OnConfirmPressed -> reward-confirm-command"],
            "human_zones": ["layout", "art", "animation"],
            "modified_zones": [],
            "direct_state_writes": [],
        },
    }
    cat_base = codec.strict_json_loads((REPO_ROOT / reward_bind.CATALOG_PATH).read_bytes())
    b2_doc, _ = ch4_svc._build_stage4_binding(
        root=dest,
        request=ch4_req,
        plan=plan_doc,
        plan_ref=plan_ref,
        prior_binding=b1_doc,
        catalog=cat_base,
        binding_revision=2,
        virtual_files={},
        event_types_map={},
    )
    b2_rel = f"docs/planning/b-route/bindings/{plan_id}/2.json"
    b2_raw = commit_projection.serialized(b2_doc)
    _write_bytes(dest, b2_rel, b2_raw)
    b2_ref = commit_projection.reference(b2_rel, b2_raw)

    # Build Stage-5 binding (3.json) preserving Stage-4 implementation_objects & parts
    flow_reqs = [
        "RQ-b023f383557a44c58cb257f2b6423191",
        "RQ-7258b9ff0d8143abb5043f4a1be0717d",
        "RQ-45e61ab3814642c3a22651bdc3471e35",
        "RQ-2e9059d66cb6412998562654864d72bb",
        "RQ-7542d890ab244da18e4337b76bb7bfff",
        "RQ-b338bebdaccc4fbba73e78bf878fc4ee",
    ]
    gov_reqs = ["RQ-9f626520531f469baf53297cc6943a95", "RQ-6e256744b6e642c1881e7e4f29ac147c"]
    man_reqs = ["RQ-5dd6dfcf1478454fb8223dacacb31b02"]

    def _s5_obl(oid: str, cat: str, rids: list[str], fids: list[str], tids: list[str], vrefs: list[dict], resp: str, *, exempt: str | None = None) -> dict:
        meta: dict = {
            "category": cat,
            "manifest_flow_ids": [reward_bind.EXPECTED_LOGICAL_FLOW_KEY] if fids else [],
            "non_catalog_flow_ids": [],
            "out_of_scope_future_flow_ids": [],
            "planned_test_ids": [],
            "has_new_obligation": True,
            "newly_assigned_task_ids": [134, 135] if fids else [135],
            "requires_reverification_on_done": True,
            "dedup_key": f"{plan_id}:{oid}",
        }
        if fids:
            meta["flow_manifest_aliases"] = {reward_bind.EXPECTED_FLOW_ID: reward_bind.EXPECTED_LOGICAL_FLOW_KEY}
        if exempt:
            meta["exemption_basis"] = exempt
            meta["exemption_rationale"] = "3B applicability routes non-Flow requirement to dedicated sink."
        return {
            "id": oid,
            "requirement_ids": rids,
            "flow_ids": fids,
            "test_ids": tids,
            "responsibility": resp + " | " + s5_svc.STAGE5_OBL_PREFIX + json.dumps(meta, separators=(",", ":"), sort_keys=True),
            "verification_refs": vrefs,
        }

    b3_doc = copy.deepcopy(b2_doc)
    b3_doc["binding_revision"] = 3
    b3_doc["stage"] = "5"
    b3_doc["manifest_refs"] = [ref_crit, ref_full, ref_pilot]
    b3_doc["other_verification_refs"] = [ref_gdd]
    b3_doc["obligations"] = [
        _s5_obl(
            "OBL-REWARD-STAGE5-EXISTING-MVG",
            "existing_required",
            flow_reqs,
            [reward_bind.EXPECTED_FLOW_ID],
            list(reward_bind.REQUIRED_MVG_TEST_IDS),
            [ref_crit, ref_full, ref_pilot],
            "Retain cumulative MVG baseline tests.",
        ),
        _s5_obl(
            "OBL-REWARD-STAGE5-CURRENT-NEW",
            "current_new",
            flow_reqs,
            [reward_bind.EXPECTED_FLOW_ID],
            ["reward-core", "reward-input", "reward-idempotency", "reward-route"],
            [ref_full, ref_pilot],
            "Verify incremental BCL-only commands and thin scene adapter.",
        ),
        _s5_obl(
            "OBL-REWARD-STAGE5-GOV-SCOPE",
            "current_new",
            gov_reqs,
            [],
            [],
            [ref_gdd],
            "Verify governance:b-route-reward-scope-verify.",
            exempt="3b_applicability",
        ),
        _s5_obl(
            "OBL-REWARD-STAGE5-MANUAL-SIGNOFF",
            "current_new",
            man_reqs,
            [],
            [],
            [ref_gdd],
            "Verify manual:reward-visual-and-feel-signoff.",
            exempt="3b_applicability",
        ),
    ]
    b3_doc["task_mappings"] = [
        {
            "task_id": 134,
            "view_refs": [{"view": "back", "business_id": "BR-T0134"}],
            "requirement_ids": prod_reqs,
            "flow_ids": [reward_bind.EXPECTED_FLOW_ID],
            "part_kinds": ["domain_rules", "binding"],
            "roles": ["producer"],
            "obligation_ids": ["OBL-REWARD-STAGE5-EXISTING-MVG", "OBL-REWARD-STAGE5-CURRENT-NEW"],
        },
        {
            "task_id": 135,
            "view_refs": [{"view": "gameplay", "business_id": "GM-T0135"}],
            "requirement_ids": all_reqs,
            "flow_ids": [reward_bind.EXPECTED_FLOW_ID],
            "part_kinds": ["csharp_adapter", "binding", "scene"],
            "roles": ["consumer"],
            "obligation_ids": [
                "OBL-REWARD-STAGE5-EXISTING-MVG",
                "OBL-REWARD-STAGE5-CURRENT-NEW",
                "OBL-REWARD-STAGE5-GOV-SCOPE",
                "OBL-REWARD-STAGE5-MANUAL-SIGNOFF",
            ],
        },
    ]
    b3_rel = f"docs/planning/b-route/bindings/{plan_id}/3.json"
    b3_raw = commit_projection.serialized(b3_doc)
    _write_bytes(dest, b3_rel, b3_raw)
    b3_ref = commit_projection.reference(b3_rel, b3_raw)

    src_refs = [plan_doc["source_identity"]["manifest_ref"], plan_doc["source_identity"]["ledger_ref"]]
    orig_base = codec.strict_json_loads((REPO_ROOT / reward_bind.ORIGINS_PATH).read_bytes())
    origins_doc = {
        "schema_version": "newrouge.b-route-origins.v1",
        "origins_id": "task-origins",
        "revision": 3,
        "tasks": [
            {"task_id": 134, "source_refs": copy.deepcopy(src_refs), "plan_refs": [copy.deepcopy(plan_ref)], "binding_refs": [copy.deepcopy(b3_ref)]},
            {"task_id": 135, "source_refs": copy.deepcopy(src_refs), "plan_refs": [copy.deepcopy(plan_ref)], "binding_refs": [copy.deepcopy(b3_ref)]},
        ],
        "frozen_legacy_refs": copy.deepcopy(orig_base.get("frozen_legacy_refs") or []),
    }
    origins_raw = commit_projection.serialized(origins_doc)
    _write_bytes(dest, reward_bind.ORIGINS_PATH, origins_raw)
    origins_ref = commit_projection.reference(reward_bind.ORIGINS_PATH, origins_raw)

    # Collect all authority pins needed to seal 1.json, 2.json, 3.json, policy.v1.json, and task-origins.v1.json
    auth_pins_map: dict[str, str] = {}
    for doc_item in (plan_doc, b1_doc, b2_doc, b3_doc, origins_doc, codec.strict_json_loads(policy_raw)):
        for child in records._walk(doc_item):
            if set(child) == {"owner", "ref", "files"}:
                for frow in child["files"]:
                    auth_pins_map[frow["path"]] = frow["raw_digest"]
    auth_pins = [
        {"path": k, "before_digest": v, "after_digest": v}
        for k, v in sorted(auth_pins_map.items())
    ]

    scopes_all = sorted(
        {
            h["scope_id"]
            for h in cat_base["scope_heads"]
            if str(h.get("scope_id") or "").startswith(("plan:", "flow:"))
        }
        | {reward_bind.EXPECTED_LOGICAL_FLOW_KEY, "task:134", "task:135"}
    )
    c3c_doc = {
        "schema_version": "newrouge.b-route-commit.v1",
        "operation_id": reward_bind.DEFAULT_3C_OPERATION_ID,
        "revision": 1,
        "operation_digest": codec.canonical_digest({"op": reward_bind.DEFAULT_3C_OPERATION_ID}),
        "scopes": scopes_all,
        "authority": auth_pins,
        "targets": [
            {
                "path": reward_bind.TASKS_MASTER_PATH,
                "before_digest": codec.raw_digest(tm_before_raw),
                "after_digest": codec.raw_digest(tm_after_raw),
                "verification_mode": "task_definition_projection",
                "codec_version": records.PROJECTION_CODEC,
                "projection_digest": records.task_document_digest(reward_bind.TASKS_MASTER_PATH, tm_after_raw),
            },
            {
                "path": reward_bind.TASKS_BACK_PATH,
                "before_digest": codec.raw_digest(tb_before_raw),
                "after_digest": codec.raw_digest(tb_after_raw),
                "verification_mode": "task_definition_projection",
                "codec_version": records.PROJECTION_CODEC,
                "projection_digest": records.task_document_digest(reward_bind.TASKS_BACK_PATH, tb_after_raw),
            },
            {
                "path": reward_bind.TASKS_GAMEPLAY_PATH,
                "before_digest": codec.raw_digest(tg_before_raw),
                "after_digest": codec.raw_digest(tg_after_raw),
                "verification_mode": "task_definition_projection",
                "codec_version": records.PROJECTION_CODEC,
                "projection_digest": records.task_document_digest(reward_bind.TASKS_GAMEPLAY_PATH, tg_after_raw),
            },
            {
                "path": b1_rel,
                "before_digest": None,
                "after_digest": codec.raw_digest(b1_raw),
                "verification_mode": "immutable_bytes",
                "codec_version": None,
                "projection_digest": codec.raw_digest(b1_raw),
            },
        ],
        "plan_refs": [copy.deepcopy(plan_ref)],
        "binding_refs": [copy.deepcopy(b1_ref)],
        "resolved_definitions": copy.deepcopy(cat_base["definition_owners"]),
        "result": {
            "target_paths": [reward_bind.TASKS_MASTER_PATH, reward_bind.TASKS_BACK_PATH, reward_bind.TASKS_GAMEPLAY_PATH, b1_rel],
            "scope_ids": scopes_all,
        },
    }
    c3c_rel = f"docs/planning/b-route/commits/{reward_bind.DEFAULT_3C_OPERATION_ID}.json"
    c3c_raw = commit_projection.serialized(c3c_doc)
    _write_bytes(dest, c3c_rel, c3c_raw)

    ch4_rcpt_doc = {
        "schema_version": "newrouge.b-route-commit.v1",
        "operation_id": reward_bind.DEFAULT_CH4_OPERATION_ID,
        "revision": 1,
        "operation_digest": codec.canonical_digest({"op": reward_bind.DEFAULT_CH4_OPERATION_ID}),
        "scopes": scopes_all,
        "authority": auth_pins,
        "targets": [{
            "path": b2_rel,
            "before_digest": None,
            "after_digest": codec.raw_digest(b2_raw),
            "verification_mode": "immutable_bytes",
            "codec_version": None,
            "projection_digest": codec.raw_digest(b2_raw),
        }],
        "plan_refs": [copy.deepcopy(plan_ref)],
        "binding_refs": [copy.deepcopy(b2_ref)],
        "resolved_definitions": copy.deepcopy(cat_base["definition_owners"]),
        "result": {"target_paths": [b2_rel], "scope_ids": scopes_all},
    }
    ch4_rel = f"docs/planning/b-route/commits/{reward_bind.DEFAULT_CH4_OPERATION_ID}.json"
    _write_bytes(dest, ch4_rel, commit_projection.serialized(ch4_rcpt_doc))

    s5_rcpt_doc = {
        "schema_version": "newrouge.b-route-commit.v1",
        "operation_id": reward_bind.DEFAULT_STAGE5_OPERATION_ID,
        "revision": 1,
        "operation_digest": codec.canonical_digest({"op": reward_bind.DEFAULT_STAGE5_OPERATION_ID}),
        "scopes": scopes_all,
        "authority": auth_pins,
        "targets": [
            {
                "path": reward_bind.POLICY_PATH,
                "before_digest": codec.raw_digest(policy_raw),
                "after_digest": codec.raw_digest(policy_raw),
                "verification_mode": "immutable_bytes",
                "codec_version": None,
                "projection_digest": codec.raw_digest(policy_raw),
            },
            {
                "path": plan_rel,
                "before_digest": codec.raw_digest(plan_raw),
                "after_digest": codec.raw_digest(plan_raw),
                "verification_mode": "immutable_bytes",
                "codec_version": None,
                "projection_digest": codec.raw_digest(plan_raw),
            },
            {
                "path": b3_rel,
                "before_digest": None,
                "after_digest": codec.raw_digest(b3_raw),
                "verification_mode": "immutable_bytes",
                "codec_version": None,
                "projection_digest": codec.raw_digest(b3_raw),
            },
            {
                "path": reward_bind.ORIGINS_PATH,
                "before_digest": codec.raw_digest((REPO_ROOT / reward_bind.ORIGINS_PATH).read_bytes()),
                "after_digest": codec.raw_digest(origins_raw),
                "verification_mode": "immutable_bytes",
                "codec_version": None,
                "projection_digest": codec.raw_digest(origins_raw),
            },
            {
                "path": reward_bind.TASKS_MASTER_PATH,
                "before_digest": codec.raw_digest(tm_after_raw),
                "after_digest": codec.raw_digest(tm_after_raw),
                "verification_mode": "task_definition_projection",
                "codec_version": records.PROJECTION_CODEC,
                "projection_digest": records.task_document_digest(reward_bind.TASKS_MASTER_PATH, tm_after_raw),
            },
            {
                "path": reward_bind.TASKS_BACK_PATH,
                "before_digest": codec.raw_digest(tb_after_raw),
                "after_digest": codec.raw_digest(tb_after_raw),
                "verification_mode": "task_definition_projection",
                "codec_version": records.PROJECTION_CODEC,
                "projection_digest": records.task_document_digest(reward_bind.TASKS_BACK_PATH, tb_after_raw),
            },
            {
                "path": reward_bind.TASKS_GAMEPLAY_PATH,
                "before_digest": codec.raw_digest(tg_after_raw),
                "after_digest": codec.raw_digest(tg_after_raw),
                "verification_mode": "task_definition_projection",
                "codec_version": records.PROJECTION_CODEC,
                "projection_digest": records.task_document_digest(reward_bind.TASKS_GAMEPLAY_PATH, tg_after_raw),
            },
        ],
        "plan_refs": [copy.deepcopy(plan_ref)],
        "binding_refs": [copy.deepcopy(b3_ref)],
        "resolved_definitions": copy.deepcopy(cat_base["definition_owners"]),
        "result": {
            "target_paths": [
                reward_bind.POLICY_PATH,
                plan_rel,
                b3_rel,
                reward_bind.ORIGINS_PATH,
                reward_bind.TASKS_MASTER_PATH,
                reward_bind.TASKS_BACK_PATH,
                reward_bind.TASKS_GAMEPLAY_PATH,
            ],
            "scope_ids": scopes_all,
        },
    }
    s5_rel = f"docs/planning/b-route/commits/{reward_bind.DEFAULT_STAGE5_OPERATION_ID}.json"
    s5_raw = commit_projection.serialized(s5_rcpt_doc)
    _write_bytes(dest, s5_rel, s5_raw)
    s5_ref = commit_projection.reference(s5_rel, s5_raw)

    new_heads = [
        {
            "scope_id": sid,
            "plan_refs": [copy.deepcopy(plan_ref)],
            "binding_refs": [copy.deepcopy(b3_ref)],
            "receipt_ref": copy.deepcopy(s5_ref),
        }
        for sid in scopes_all
    ]

    cat_v4 = {
        "schema_version": "newrouge.b-route-catalog.v1",
        "catalog_id": "catalog",
        "revision": 4,
        "policy_ref": policy_ref,
        "origins_ref": origins_ref,
        "scope_heads": new_heads,
        "definition_owners": copy.deepcopy(cat_base["definition_owners"]),
        "task_index": [
            {"task_id": 134, "plan_refs": [copy.deepcopy(plan_ref)], "binding_refs": [copy.deepcopy(b3_ref)]},
            {"task_id": 135, "plan_refs": [copy.deepcopy(plan_ref)], "binding_refs": [copy.deepcopy(b3_ref)]},
        ],
    }
    _write_bytes(dest, reward_bind.CATALOG_PATH, commit_projection.serialized(cat_v4))

    if with_readiness_logs:
        for tid in (134, 135):
            dec_rel = f"logs/ci/synth-decisions/task-{tid}.json"
            _write_bytes(dest, dec_rel, _encode(reward_bind._build_ch5_decisions_for_task(dest, tid, plan_id)))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = ch5_cli.main(["--root", str(dest), "--stage", "reconcile", "--task-id", str(tid), "--decisions", dec_rel])
            assert rc == 0, f"reconcile {tid} failed: {buf.getvalue()}"


def _snapshot_tree_bytes(root: Path) -> dict[str, bytes]:
    snap: dict[str, bytes] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            snap[p.relative_to(root).as_posix()] = p.read_bytes()
    return snap


def _materialize_tree_bytes(dest: Path, snap: dict[str, bytes]) -> None:
    for rel, raw in snap.items():
        _write_bytes(dest, rel, raw)


class RewardIncrementalBindingTests(unittest.TestCase):
    _SYNTH_WITH_LOGS: dict[str, bytes] = {}
    _SYNTH_CLEAN: dict[str, bytes] = {}
    _REAL_CLEAN_RES: dict[str, object] | None = None

    @classmethod
    def setUpClass(cls) -> None:
        with tempfile.TemporaryDirectory(prefix="test_s53_cls_logs_") as td_logs:
            root_logs = Path(td_logs).resolve()
            _stage_synthesized_post_5_3_repo(root_logs, with_readiness_logs=True)
            cls._SYNTH_WITH_LOGS = _snapshot_tree_bytes(root_logs)
            cls._SYNTH_CLEAN = {
                rel: raw for rel, raw in cls._SYNTH_WITH_LOGS.items() if not rel.startswith("logs/")
            }
        live_cat = codec.strict_json_loads((REPO_ROOT / reward_bind.CATALOG_PATH).read_bytes())
        if type(live_cat.get("revision")) is int and live_cat["revision"] >= 4:
            with tempfile.TemporaryDirectory(prefix="test_s53_cls_real_clean_") as td_real_clean:
                real_clean_root = Path(td_real_clean).resolve()
                reward_bind._seed_clean_stage5_workspace(
                    REPO_ROOT, real_clean_root, reward_bind.DEFAULT_PLAN_ID
                )
                assert not (real_clean_root / "logs").exists()
                cls._REAL_CLEAN_RES = reward_bind.verify_reward_incremental_binding(real_clean_root)

    def test_post_5_3_incremental_binding_passes_all_five_acs(self) -> None:
        # a) Real REPO_ROOT clean-clone (zero logs/, proves real committed repo passes clean-clone CI)
        if self._REAL_CLEAN_RES is not None:
            live_res = self._REAL_CLEAN_RES
            self.assertTrue(live_res["ok"], msg=json.dumps(live_res["diagnostics"], indent=2))
            self.assertEqual("passed", live_res["status"])
            self.assertEqual(
                "clean_clone_formal_only",
                live_res["ac4_stage5_readiness_and_chapter6_gate"]["log_retention_mode"],
            )
            self.assertFalse(live_res["runtime_verified"])
            self.assertFalse(live_res["default_b_enabled"])
            self.assertFalse(live_res["old_done_satisfies_new_obligations"])

        with tempfile.TemporaryDirectory(prefix="test_s53_post_") as td:
            fx_root = Path(td).resolve()
            _materialize_tree_bytes(fx_root, self._SYNTH_WITH_LOGS)
            res = reward_bind.verify_reward_incremental_binding(fx_root)
            self.assertTrue(res["ok"], msg=json.dumps(res["diagnostics"], indent=2))
            self.assertEqual("retained_local_logs", res["ac4_stage5_readiness_and_chapter6_gate"]["log_retention_mode"])
            self.assertFalse(res["old_done_satisfies_new_obligations"])
            live_gate = res["ac4_stage5_readiness_and_chapter6_gate"]["live_gate_summary"]
            self.assertFalse(live_gate["134"]["old_done_covers_new_obligations"])
            self.assertFalse(live_gate["135"]["old_done_covers_new_obligations"])
            self.assertTrue(res["ac1_incremental_gap_and_legacy_preservation"]["ok"])
            self.assertTrue(res["ac2_dual_lineage_and_shared_publication"]["ok"])
            self.assertTrue(res["ac3_stage4_production_boundary_and_bcl_reuse"]["ok"])
            self.assertTrue(res["ac4_stage5_readiness_and_chapter6_gate"]["ok"])
            self.assertTrue(res["ac5_replay_recovery_and_ungoverned_edit_block"]["ok"])

            # Story 5.4-5.11 status evolution with retained readiness logs still passes
            tm_evolved = codec.strict_json_loads((fx_root / reward_bind.TASKS_MASTER_PATH).read_bytes())
            for r in tm_evolved["master"]["tasks"]:
                if r["id"] == 134:
                    r["status"] = "done"
                elif r["id"] == 135:
                    r["status"] = "in-progress"
            _write_bytes(fx_root, reward_bind.TASKS_MASTER_PATH, commit_projection.serialized(tm_evolved))
            res_evolved = reward_bind.verify_reward_incremental_binding(fx_root)
            self.assertTrue(res_evolved["ok"], msg=json.dumps(res_evolved["diagnostics"], indent=2))
            self.assertEqual(
                "done",
                res_evolved["ac4_stage5_readiness_and_chapter6_gate"]["live_gate_summary"]["134"]["skipped_non_pending_status"],
            )

        # Clean-clone mode (zero logs/ directory) + Story 5.4-5.11 status advance forward-compatibility
        with tempfile.TemporaryDirectory(prefix="test_s53_clean_") as td_clean:
            clean_root = Path(td_clean).resolve()
            _materialize_tree_bytes(clean_root, self._SYNTH_CLEAN)
            tm = codec.strict_json_loads((clean_root / reward_bind.TASKS_MASTER_PATH).read_bytes())
            for r in tm["master"]["tasks"]:
                if r["id"] == 134:
                    r["status"] = "done"
                elif r["id"] == 135:
                    r["status"] = "in-progress"
            _write_bytes(clean_root, reward_bind.TASKS_MASTER_PATH, commit_projection.serialized(tm))

            res_clean = reward_bind.verify_reward_incremental_binding(clean_root)
            self.assertTrue(res_clean["ok"], msg=json.dumps(res_clean["diagnostics"], indent=2))
            self.assertEqual("clean_clone_formal_only", res_clean["ac4_stage5_readiness_and_chapter6_gate"]["log_retention_mode"])

    def test_clean_clone_from_repo_root_without_logs_passes(self) -> None:
        if self._REAL_CLEAN_RES is not None:
            res_repo_clean = self._REAL_CLEAN_RES
        else:
            with tempfile.TemporaryDirectory(prefix="test_s53_repo_clean_") as td_repo_clean:
                repo_clean = Path(td_repo_clean).resolve()
                _materialize_tree_bytes(repo_clean, self._SYNTH_CLEAN)
                self.assertFalse((repo_clean / "logs").exists())
                res_repo_clean = reward_bind.verify_reward_incremental_binding(repo_clean)
        self.assertTrue(res_repo_clean["ok"], msg=json.dumps(res_repo_clean["diagnostics"], indent=2))
        self.assertEqual(
            "clean_clone_formal_only",
            res_repo_clean["ac4_stage5_readiness_and_chapter6_gate"]["log_retention_mode"],
        )
        self.assertFalse(res_repo_clean["old_done_satisfies_new_obligations"])

    def test_negative_tamper_four_split_and_ungoverned_edits_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory(prefix="test_s53_neg_") as td:
            fx_root = Path(td).resolve()
            _materialize_tree_bytes(fx_root, self._SYNTH_CLEAN)

            # 1. Mutating legacy Reward task 84 status from done -> pending blocks AC-1
            orig_tm = (fx_root / reward_bind.TASKS_MASTER_PATH).read_bytes()
            tm_bad = codec.strict_json_loads(orig_tm)
            for r in tm_bad["master"]["tasks"]:
                if r["id"] == 84:
                    r["status"] = "pending"
            _write_bytes(fx_root, reward_bind.TASKS_MASTER_PATH, commit_projection.serialized(tm_bad))
            res_leg = reward_bind.verify_reward_incremental_binding(fx_root, include_contract_probes=False)
            self.assertFalse(res_leg["ok"])
            self.assertFalse(res_leg["ac1_incremental_gap_and_legacy_preservation"]["ok"])
            self.assertTrue(res_leg["old_done_satisfies_new_obligations"])
            (fx_root / reward_bind.TASKS_MASTER_PATH).write_bytes(orig_tm)

            # 2. Introducing Godot.* into Game.Core/Contracts blocks AC-3
            lock_cs = fx_root / "Game.Core/Contracts/Offers/OfferLockSnapshot.cs"
            orig_cs = lock_cs.read_bytes()
            lock_cs.write_bytes(b"using Godot;\n" + orig_cs)
            res_godot = reward_bind.verify_reward_incremental_binding(fx_root, include_contract_probes=False)
            self.assertFalse(res_godot["ok"])
            self.assertFalse(res_godot["ac3_stage4_production_boundary_and_bcl_reuse"]["ok"])
            lock_cs.write_bytes(orig_cs)

            # 2b. XML PackageReference to Godot in Game.Core.csproj blocks AC-3, while XML comment does not
            csproj_p = fx_root / reward_bind.CORE_CSPROJ_PATH
            orig_csproj = csproj_p.read_bytes()
            csproj_comment = orig_csproj.replace(b"</Project>", b"<!-- Godot BCL-only note -->\n</Project>")
            csproj_p.write_bytes(csproj_comment)
            res_comment = reward_bind.verify_reward_incremental_binding(fx_root, include_contract_probes=False)
            self.assertTrue(res_comment["ac3_stage4_production_boundary_and_bcl_reuse"]["ok"])
            csproj_bad = orig_csproj.replace(
                b"</Project>",
                b'<ItemGroup><PackageReference Include="GodotSharp" Version="4.5.1" /></ItemGroup>\n</Project>',
            )
            csproj_p.write_bytes(csproj_bad)
            res_csproj_bad = reward_bind.verify_reward_incremental_binding(fx_root, include_contract_probes=False)
            self.assertFalse(res_csproj_bad["ok"])
            self.assertFalse(res_csproj_bad["ac3_stage4_production_boundary_and_bcl_reuse"]["ok"])
            csproj_p.write_bytes(orig_csproj)

            # 3. Breaking reverse task_index parity in catalog.v1.json blocks AC-2
            cat_p = fx_root / reward_bind.CATALOG_PATH
            orig_cat = cat_p.read_bytes()
            cat_bad = codec.strict_json_loads(orig_cat)
            cat_bad["task_index"] = []
            cat_p.write_bytes(commit_projection.serialized(cat_bad))
            res_idx = reward_bind.verify_reward_incremental_binding(fx_root, include_contract_probes=False)
            self.assertFalse(res_idx["ok"])
            self.assertFalse(res_idx["ac2_dual_lineage_and_shared_publication"]["ok"])
            cat_p.write_bytes(orig_cat)

    def test_cli_forbids_mutation_draft_flags_and_skip_contract_probes(self) -> None:
        for flag in verify_cli.FORBIDDEN_MUTATION_FLAGS:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = verify_cli.main(["--root", str(REPO_ROOT), flag])
            self.assertEqual(2, rc, msg=f"Flag {flag} must exit 2")
            out = codec.strict_json_loads(buf.getvalue().encode("utf-8"))
            self.assertFalse(out["ok"])
            self.assertEqual("conflict", out["reason_code"])

        buf_skip = io.StringIO()
        with contextlib.redirect_stdout(buf_skip):
            rc_skip = verify_cli.main(["--root", str(REPO_ROOT), "--skip-contract-probes"])
        self.assertEqual(2, rc_skip)

        for attr in dev_cli_builders.REWARD_BINDING_VERIFY_FORBIDDEN_FLAGS:
            ns = argparse.Namespace(root=str(REPO_ROOT), **{attr: True})
            with self.assertRaises(ValueError):
                dev_cli_builders.build_b_route_reward_binding_verify_cmd(ns)

        # Exclusive report path checks
        with tempfile.TemporaryDirectory(prefix="test_s53_rep_") as td_rep:
            rroot = Path(td_rep).resolve()
            with self.assertRaises(codec.CodecError):
                reward_bind.validate_binding_report_path(rroot, "docs/bad-report.json")
            with self.assertRaises(codec.CodecError):
                reward_bind.validate_binding_report_path(rroot, "logs/ci/b-route-operations/reserved.json")
            valid_rel = "logs/ci/2026-11-28/b-route-reward-binding/unit-report.json"
            written = reward_bind.write_binding_report(rroot, valid_rel, {"ok": True})
            self.assertTrue(written.is_file())
            # Overwrite forbidden
            with self.assertRaises(codec.CodecError):
                reward_bind.validate_binding_report_path(rroot, valid_rel)

        # AST purity: zero json.loads in Story 5.3 modules, and zero transitive import from _b_route_source_audit
        for mod_rel in (
            "scripts/python/_b_route_reward_incremental_binding.py",
            "scripts/python/verify_b_route_reward_incremental_binding.py",
        ):
            src = (REPO_ROOT / mod_rel).read_text(encoding="utf-8")
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                    self.assertFalse(
                        node.value.id == "json" and node.attr == "loads",
                        msg=f"Forbidden json.loads found in {mod_rel}",
                    )
        ident = source_audit.tool_identity(
            REPO_ROOT,
            REPO_ROOT / "scripts/python/gemini_isolated_model_runner.py",
            "google/gemini-4-carbon-high",
            "full-block",
        )
        self.assertNotIn("scripts/python/_b_route_reward_incremental_binding.py", ident["tools"])
        self.assertNotIn("scripts/python/verify_b_route_reward_incremental_binding.py", ident["tools"])

        # dev_cli parser integration
        parser = dev_cli.build_parser()
        parsed = parser.parse_args(["b-route-reward-binding-verify", "--root", str(REPO_ROOT)])
        self.assertEqual("b-route-reward-binding-verify", parsed.cmd)


if __name__ == "__main__":
    unittest.main()
