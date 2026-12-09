"""Flow ab seed fixture."""

from __future__ import annotations

from _b_route_e2e_fault_matrix_flow_ab_mvg_fixture import _build_baseline_manifest_flows
from _b_route_e2e_fault_matrix_flow_ab_mvg_fixture import _build_baseline_manifest_tests
from _b_route_e2e_fault_matrix_flow_ab_mvg_fixture import _write_flow_fixture_manifest
from _b_route_e2e_fault_matrix_flow_ab_source_fixture import _initialize_flow_repo
from _b_route_e2e_fault_matrix_flow_ab_source_fixture import _write_flow_fixture_sources
from _b_route_e2e_fault_matrix_flow_ab_source_fixture import _write_flow_fixture_task_views
from pathlib import Path
from typing import Any


def _write_flow_fixture_plan_records(_owner, root, scene_a, flow_a, flow_b, flow_c, shared_test_across_ac):
    def _use(kind: str, def_id: str, pid: str) -> dict[str, Any]:
        return {"kind": kind, "definition_id": def_id, "owner_plan_id": pid, "owner_revision": 1}

    def _owned_zero(owner: str, ref: str, *paths: str) -> dict[str, Any]:
        return {"owner": owner, "ref": ref, "files": [{"path": p, "raw_digest": "sha256:" + "0" * 64} for p in paths]}

    p1 = {
        "schema_version": "newrouge.b-route-plan.v1",
        "plan_id": "P1",
        "revision": 1,
        "requirements": [{"requirement_id": "FR-1", "source_block_ids": ["SB-1"], "acceptance_intent": "claim reward", "non_task_sinks": []}],
        "definitions": {
            "flows": [{
                "id": flow_a, "requirement_ids": ["FR-1"], "source_block_ids": ["SB-1"], "capability_ids": ["cap-reward"],
                "state_owners": [_use("state", "OfferLock", "P1")],
                "ui": {"applicability": "applicable", "scene_refs": [scene_a]},
                "human_verification": {"applicability": "applicable", "checks": ["Verify reward claim feel on Windows"]},
            }],
            "commands": [{"id": "ClaimReward", "requirement_ids": ["FR-1"], "responsibility": "claim", "uses": [_use("state", "OfferLock", "P1")]}],
            "states": [{"id": "OfferLock", "requirement_ids": ["FR-1"], "responsibility": "lock", "uses": []}],
        },
        "applicability": [{"requirement_id": "FR-1", "disposition": "flow", "rationale": "primary flow", "other_verification_refs": []}],
        "requirement_verification": [{"requirement_id": "FR-1", "disposition": "flow", "primary_flow_id": flow_a}],
        "requirement_route_memberships": [{"requirement_id": "FR-1", "flow_id": flow_a, "observable_role": "Reward claim state"}],
    }
    p2 = {
        "schema_version": "newrouge.b-route-plan.v1",
        "plan_id": "P2",
        "revision": 1,
        "requirements": [{"requirement_id": "FR-60", "source_block_ids": ["SB-60"], "acceptance_intent": "map route", "non_task_sinks": []}],
        "definitions": {
            "flows": [{
                "id": flow_c, "requirement_ids": ["FR-60"], "source_block_ids": ["SB-60"], "capability_ids": ["cap-map"],
                "state_owners": [_use("state", "MapState", "P2")] + ([_use("state", "OfferLock", "P1")] if shared_test_across_ac else []),
            }],
            "commands": [],
            "states": [{"id": "MapState", "requirement_ids": ["FR-60"], "responsibility": "map", "uses": []}],
        },
        "applicability": [{"requirement_id": "FR-60", "disposition": "flow", "rationale": "map flow", "other_verification_refs": []}],
        "requirement_verification": [{"requirement_id": "FR-60", "disposition": "flow", "primary_flow_id": flow_c}],
        "requirement_route_memberships": [{"requirement_id": "FR-60", "flow_id": flow_c, "observable_role": "Map route advancement"}],
    }
    p3 = {
        "schema_version": "newrouge.b-route-plan.v1",
        "plan_id": "P3",
        "revision": 1,
        "requirements": [{"requirement_id": "FR-70", "source_block_ids": ["SB-70"], "acceptance_intent": "shop purchase", "non_task_sinks": []}],
        "definitions": {
            "flows": [{
                "id": flow_b, "requirement_ids": ["FR-70"], "source_block_ids": ["SB-70"], "capability_ids": ["cap-shop"],
                "state_owners": [_use("state", "OfferLock", "P1"), _use("state", "ShopState", "P3")],
            }],
            "commands": [],
            "states": [{"id": "ShopState", "requirement_ids": ["FR-70"], "responsibility": "shop", "uses": [_use("state", "OfferLock", "P1")]}],
        },
        "applicability": [{"requirement_id": "FR-70", "disposition": "flow", "rationale": "shop flow", "other_verification_refs": []}],
        "requirement_verification": [{"requirement_id": "FR-70", "disposition": "flow", "primary_flow_id": flow_b}],
        "requirement_route_memberships": [{"requirement_id": "FR-70", "flow_id": flow_b, "observable_role": "Shop offer lock"}],
    }
    _owner._put_json(root, "docs/planning/b-route/plans/P1.plan.v1.json", p1)
    _owner._put_json(root, "docs/planning/b-route/plans/P2.plan.v1.json", p2)
    _owner._put_json(root, "docs/planning/b-route/plans/P3.plan.v1.json", p3)

    p1_ref = _owner._canonical_ref(root, "newrouge.b-route-plan.v1", "docs/planning/b-route/plans/P1.plan.v1.json", "P1")
    p2_ref = _owner._canonical_ref(root, "newrouge.b-route-plan.v1", "docs/planning/b-route/plans/P2.plan.v1.json", "P2")
    p3_ref = _owner._canonical_ref(root, "newrouge.b-route-plan.v1", "docs/planning/b-route/plans/P3.plan.v1.json", "P3")
    return p1_ref, p2_ref, p3_ref, _owned_zero


def _write_flow_fixture_binding_records(
    _owner, root, contract_a, contract_c, contract_b, flow_a, flow_b, flow_c, full_manifest,
    flow_b_implemented, shared_test_across_ac, p1_ref, p2_ref, p3_ref, owner200_is_integration_owner,
    _owned_zero,
):
    t200_mapping = (
        {"task_id": 200, "requirement_ids": ["FR-1"], "flow_ids": [flow_a], "role": "integration_only_owner", "integration_only_owner": True}
        if owner200_is_integration_owner
        else {"task_id": 200, "requirement_ids": ["FR-1"], "flow_ids": [flow_a], "role": "producer"}
    )
    b1 = {
        "schema_version": "newrouge.b-route-binding.v1",
        "plan_id": "P1", "plan_ref": p1_ref, "binding_revision": 1, "stage": "5", "parts": [],
        "manifest_refs": [_owned_zero("manifest", "m1-full", full_manifest)],
        "other_verification_refs": [],
        "task_mappings": [
            {"task_id": 84, "requirement_ids": ["FR-1"], "flow_ids": [flow_a], "role": "producer"},
            {"task_id": 114, "requirement_ids": ["FR-1"], "flow_ids": [flow_a], "role": "consumer"},
            t200_mapping,
        ],
        "contract_bindings": [{"contract_ref": contract_a, "flow_ids": [flow_a], "task_ids": [84, 114]}],
        "implementation_objects": [],
        "obligations": [],
    }
    b2 = {
        "schema_version": "newrouge.b-route-binding.v1",
        "plan_id": "P2", "plan_ref": p2_ref, "binding_revision": 1, "stage": "5", "parts": [],
        "manifest_refs": [_owned_zero("manifest", "m1-full", full_manifest)],
        "other_verification_refs": [],
        "task_mappings": [{"task_id": 60, "requirement_ids": ["FR-60"], "flow_ids": [flow_c], "role": "producer"}],
        "contract_bindings": [{"contract_ref": contract_c, "flow_ids": [flow_c], "task_ids": [60]}]
        + ([{"contract_ref": contract_a, "flow_ids": [flow_c], "task_ids": [60]}] if shared_test_across_ac else []),
        "implementation_objects": [],
        "obligations": [],
    }
    b3 = {
        "schema_version": "newrouge.b-route-binding.v1",
        "plan_id": "P3", "plan_ref": p3_ref, "binding_revision": 1, "stage": "5", "parts": [],
        "manifest_refs": [_owned_zero("manifest", "m1-full", full_manifest)],
        "other_verification_refs": [],
        "task_mappings": [
            {"task_id": 70, "requirement_ids": ["FR-70"], "flow_ids": [flow_b], "role": "producer"},
            {"task_id": 84, "requirement_ids": ["FR-70"], "flow_ids": [flow_b], "role": "consumer"},
        ],
        "contract_bindings": [
            {"contract_ref": contract_b, "flow_ids": [flow_b], "task_ids": [70]},
            {"contract_ref": contract_a, "flow_ids": [flow_b], "task_ids": [84, 70]},
        ],
        "implementation_objects": [] if flow_b_implemented else [{
            "id": "shop-service-planned", "kind": "domain_service", "availability": "planned",
            "responsible_task_ids": [70], "expected_type": "ShopService", "lifecycle": "domain",
            "later_checks": ["type"], "target_ref": None,
        }],
        "obligations": [] if flow_b_implemented else [{
            "id": "OB-SHOP-NEW", "flow_ids": [flow_b], "requirement_ids": ["FR-70"],
            "task_ids": [70], "test_ids": ["shop-core-planned"],
            "responsibility": "shop purchase planned verification", "verification_refs": [],
        }],
    }
    _owner._put_json(root, "docs/planning/b-route/bindings/P1.binding.v1.json", b1)
    _owner._put_json(root, "docs/planning/b-route/bindings/P2.binding.v1.json", b2)
    _owner._put_json(root, "docs/planning/b-route/bindings/P3.binding.v1.json", b3)
    b1_ref = _owner._canonical_ref(root, "newrouge.b-route-binding.v1", "docs/planning/b-route/bindings/P1.binding.v1.json", "P1")
    b2_ref = _owner._canonical_ref(root, "newrouge.b-route-binding.v1", "docs/planning/b-route/bindings/P2.binding.v1.json", "P2")
    b3_ref = _owner._canonical_ref(root, "newrouge.b-route-binding.v1", "docs/planning/b-route/bindings/P3.binding.v1.json", "P3")
    return b1_ref, b2_ref, b3_ref


def _write_flow_fixture_catalog(
    _owner, root, nonflow_script, nonflow_valid, include_nonflow_plan, p1_ref, p2_ref, p3_ref, b1_ref,
    b2_ref, b3_ref,
):
    scope_heads = [
        {"scope_id": "S1", "plan_refs": [p1_ref], "binding_refs": [b1_ref]},
        {"scope_id": "S2", "plan_refs": [p2_ref], "binding_refs": [b2_ref]},
        {"scope_id": "S3", "plan_refs": [p3_ref], "binding_refs": [b3_ref]},
    ]
    task_index = [
        {"task_id": 84, "plan_refs": [p1_ref, p3_ref], "binding_refs": [b1_ref, b3_ref]},
        {"task_id": 114, "plan_refs": [p1_ref], "binding_refs": [b1_ref]},
        {"task_id": 60, "plan_refs": [p2_ref], "binding_refs": [b2_ref]},
        {"task_id": 70, "plan_refs": [p3_ref], "binding_refs": [b3_ref]},
        {"task_id": 200, "plan_refs": [p1_ref], "binding_refs": [b1_ref]},
    ]

    if include_nonflow_plan:
        nf_owned_ref = (
            _owner._owned_ref("other_verification", nonflow_script, [(nonflow_script, (root / nonflow_script).read_bytes())])
            if nonflow_valid
            else None
        )
        p4 = {
            "schema_version": "newrouge.b-route-plan.v1",
            "plan_id": "P4", "revision": 1,
            "requirements": [{"requirement_id": "FR-NF-95", "source_block_ids": ["SB-95"], "acceptance_intent": "budget guard", "non_task_sinks": [nonflow_script]}],
            "definitions": {"flows": [], "commands": [], "states": []},
            "applicability": [{
                "requirement_id": "FR-NF-95",
                "disposition": "other_verification",
                "rationale": "Governance script check outside player gameplay journey" if nonflow_valid else "",
                "other_verification_refs": [_owner.copy.deepcopy(nf_owned_ref)] if nf_owned_ref else [],
            }],
            "requirement_verification": [{
                "requirement_id": "FR-NF-95",
                "disposition": "other_verification",
                "verification_ref": nonflow_script if nonflow_valid else "",
            }],
            "requirement_route_memberships": [],
        }
        _owner._put_json(root, "docs/planning/b-route/plans/P4.plan.v1.json", p4)
        p4_ref = _owner._canonical_ref(root, "newrouge.b-route-plan.v1", "docs/planning/b-route/plans/P4.plan.v1.json", "P4")
        b4 = {
            "schema_version": "newrouge.b-route-binding.v1",
            "plan_id": "P4", "plan_ref": p4_ref, "binding_revision": 1, "stage": "5", "parts": [],
            "manifest_refs": [],
            "other_verification_refs": [_owner.copy.deepcopy(nf_owned_ref)] if nf_owned_ref else [],
            "task_mappings": [{"task_id": 95, "requirement_ids": ["FR-NF-95"], "flow_ids": [], "role": "producer"}],
            "contract_bindings": [], "implementation_objects": [],
            "obligations": [{
                "id": "OB-NF-95", "flow_ids": [], "requirement_ids": ["FR-NF-95"], "task_ids": [95], "test_ids": [],
                "responsibility": "Verify non-flow static budget.",
                "verification_refs": [_owner.copy.deepcopy(nf_owned_ref)] if nf_owned_ref else [],
            }],
        }
        _owner._put_json(root, "docs/planning/b-route/bindings/P4.binding.v1.json", b4)
        b4_ref = _owner._canonical_ref(root, "newrouge.b-route-binding.v1", "docs/planning/b-route/bindings/P4.binding.v1.json", "P4")
        scope_heads.append({"scope_id": "S4", "plan_refs": [p4_ref], "binding_refs": [b4_ref]})
        task_index.append({"task_id": 95, "plan_refs": [p4_ref], "binding_refs": [b4_ref]})

    _owner._put_json(root, _owner.records.CATALOG_PATH, {
        "schema_version": "newrouge.b-route-catalog.v1",
        "catalog_id": "catalog",
        "revision": 1,
        "scope_heads": scope_heads,
        "task_index": task_index,
    })


def _commit_flow_fixture(
    _owner, root, contract_a, adapter_a, scene_a, input_test_a, flow_a, flow_b, flow_c, full_manifest,
):
    _owner._git(root, "add", "-A")
    _owner._git(root, "commit", "-q", "-m", "seed flow ab repo")
    rev = _owner._git(root, "rev-parse", "HEAD")
    return {
        "rev": rev,
        "flow_a": flow_a,
        "flow_b": flow_b,
        "flow_c": flow_c,
        "contract_a": contract_a,
        "manifest_rel": full_manifest,
        "input_test_a": input_test_a,
        "scene_a": scene_a,
        "adapter_a": adapter_a,
    }


def _seed_flow_ab_git_repo(_owner, root: Path, source_root: Path, *, flow_b_implemented: bool, include_flow_b_in_manifest: bool, include_nonflow_plan: bool, nonflow_valid: bool, owner200_is_integration_owner: bool, shared_test_across_ac: bool) -> dict[str, Any]:
    """Seed a clean git repo for Story 4.1 -> 4.2 -> 4.3 -> 4.4 -> 4.5 end-to-end chains."""
    _initialize_flow_repo(_owner, source_root, root)

    contract_a = "Game.Core/Contracts/Offers/OfferLockSnapshot.cs"
    contract_c = "Game.Core/Contracts/Map/MapRouteSnapshot.cs"
    contract_b = "Game.Core/Contracts/Shop/ShopOfferSnapshot.cs"
    adapter_a = "Game.Godot/Scripts/Reward/RewardOfferProvider.cs"
    scene_a = "Game.Godot/Scenes/Reward.tscn"
    input_test_a = "Tests.Godot/tests/Integration/Mvg/test_reward_input_journey.gd"
    scene_test_c = "Tests.Godot/tests/Integration/Mvg/test_map_scene.gd"
    scene_test_b = "Tests.Godot/tests/Integration/Mvg/test_shop_scene.gd"
    core_test_a = "Game.Core.Tests/Integration/RewardTests.cs"
    core_test_c = "Game.Core.Tests/Integration/MapRouteTests.cs"
    core_test_b = "Game.Core.Tests/Integration/ShopTests.cs"
    nonflow_script = "scripts/python/verify_nonflow_budget.py"

    flow_a = "combat-reward-return"
    flow_b = "shop-purchase-flow"
    flow_c = "map-route-flow"
    full_manifest = "docs/testing/mvg/m1-full.json"

    _write_flow_fixture_sources(
        _owner, root, contract_a, contract_c, contract_b, adapter_a, scene_a, input_test_a, scene_test_c,
        scene_test_b, core_test_a, core_test_c, core_test_b, nonflow_script, nonflow_valid,
    )

    back_rows = _write_flow_fixture_task_views(
        _owner, root, contract_a, contract_c, contract_b, input_test_a, scene_test_c, scene_test_b,
        core_test_a, core_test_c, core_test_b, flow_b_implemented, include_nonflow_plan,
    )

    p1_ref, p2_ref, p3_ref, _owned_zero = _write_flow_fixture_plan_records(
        _owner, root, scene_a, flow_a, flow_b, flow_c, shared_test_across_ac,
    )

    b1_ref, b2_ref, b3_ref = _write_flow_fixture_binding_records(
        _owner, root, contract_a, contract_c, contract_b, flow_a, flow_b, flow_c, full_manifest,
        flow_b_implemented, shared_test_across_ac, p1_ref, p2_ref, p3_ref, owner200_is_integration_owner,
        _owned_zero,
    )

    _write_flow_fixture_catalog(
        _owner, root, nonflow_script, nonflow_valid, include_nonflow_plan, p1_ref, p2_ref, p3_ref, b1_ref,
        b2_ref, b3_ref,
    )

    manifest_flows = _build_baseline_manifest_flows(
        _owner, contract_a, contract_c, adapter_a, scene_a, flow_a, flow_c, shared_test_across_ac,
    )
    manifest_tests, required_flows, blocking_tasks = _build_baseline_manifest_tests(
        _owner, input_test_a, core_test_a, core_test_c, flow_a, flow_c,
    )
    _write_flow_fixture_manifest(
        _owner, root, contract_a, contract_c, contract_b, core_test_b, flow_b, full_manifest,
        flow_b_implemented, manifest_flows, manifest_tests, required_flows, blocking_tasks,
        include_flow_b_in_manifest,
    )

    return _commit_flow_fixture(
        _owner, root, contract_a, adapter_a, scene_a, input_test_a, flow_a, flow_b, flow_c,
        full_manifest,
    )
