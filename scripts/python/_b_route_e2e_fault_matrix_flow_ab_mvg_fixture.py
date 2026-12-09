"""Flow ab mvg fixture."""

from __future__ import annotations

def _build_baseline_manifest_flows(
    _owner, contract_a, contract_c, adapter_a, scene_a, flow_a, flow_c, shared_test_across_ac,
):
    manifest_flows = [
        {
            "id": flow_a,
            "outcome": "Claim reward via engine input",
            "task_ids": [84, 114, 200],
            "requirement_ids": ["FR-1"],
            "source_paths": [contract_a, adapter_a, scene_a],
            "test_ids": ["reward-core", "reward-input"],
            "handoffs": [{
                "producer_task": 84,
                "consumer_task": 114,
                "owner_task": 200,
                "contract_ref": contract_a,
                "behavior": "Reward offer locks and claims via engine input",
                "test_ids": ["reward-core", "reward-input"],
            }],
        },
        {
            "id": flow_c,
            "outcome": "Advance map route",
            "task_ids": [60],
            "requirement_ids": ["FR-60"],
            "source_paths": [contract_c] + ([contract_a] if shared_test_across_ac else []),
            "test_ids": (["reward-core", "map-core"] if shared_test_across_ac else ["map-core"]),
            "handoffs": [{
                "producer_task": 60,
                "consumer_task": 60,
                "owner_task": 60,
                "contract_ref": contract_c,
                "behavior": "Map route advancement",
                "test_ids": (["reward-core", "map-core"] if shared_test_across_ac else ["map-core"]),
            }],
        },
    ]
    return manifest_flows


def _build_baseline_manifest_tests(_owner, input_test_a, core_test_a, core_test_c, flow_a, flow_c):
    manifest_tests = [
        {
            "id": "reward-core",
            "kind": "dotnet",
            "state": "implemented",
            "evidence_level": "domain-integration",
            "path": core_test_a,
            "selector": "RewardTests",
            "min_tests": 1,
        },
        {
            "id": "reward-input",
            "kind": "gdunit",
            "state": "implemented",
            "evidence_level": "engine-input",
            "path": input_test_a,
            "min_tests": 1,
        },
        {
            "id": "map-core",
            "kind": "dotnet",
            "state": "implemented",
            "evidence_level": "domain-integration",
            "path": core_test_c,
            "selector": "MapRouteTests",
            "min_tests": 1,
        },
    ]
    required_flows = [flow_a, flow_c]
    blocking_tasks: list[int] = []
    return manifest_tests, required_flows, blocking_tasks


def _write_flow_fixture_manifest(
    _owner, root, contract_a, contract_c, contract_b, core_test_b, flow_b, full_manifest,
    flow_b_implemented, manifest_flows, manifest_tests, required_flows, blocking_tasks,
    include_flow_b_in_manifest,
):
    if include_flow_b_in_manifest:
        required_flows.append(flow_b)
        if not flow_b_implemented:
            blocking_tasks.append(70)
        manifest_flows.append({
            "id": flow_b,
            "outcome": "Shop purchase completes cleanly",
            "status": "implemented" if flow_b_implemented else "planned",
            "task_ids": [70, 84],
            "requirement_ids": ["FR-70"],
            "source_paths": [contract_b, contract_a],
            "test_ids": ["shop-core"] if flow_b_implemented else [],
            "handoffs": [{
                "producer_task": 70,
                "consumer_task": 84,
                "owner_task": 70,
                "contract_ref": contract_b,
                "behavior": "Shop purchase flow",
                "test_ids": ["shop-core"] if flow_b_implemented else [],
            }],
        })
        if flow_b_implemented:
            manifest_tests.append({
                "id": "shop-core",
                "kind": "dotnet",
                "state": "implemented",
                "evidence_level": "domain-integration",
                "path": core_test_b,
                "selector": "ShopTests",
                "min_tests": 1,
            })
    else:
        # Full mode requires >= 3 implemented flows; include an unrelated 3rd flow while Flow B stays planned out-of-manifest.
        required_flows.append("continue-resume-flow")
        manifest_flows.append({
            "id": "continue-resume-flow",
            "outcome": "Continue resume baseline",
            "task_ids": [60],
            "requirement_ids": ["FR-60"],
            "source_paths": [contract_c],
            "test_ids": ["map-core"],
            "handoffs": [{
                "producer_task": 60,
                "consumer_task": 60,
                "owner_task": 60,
                "contract_ref": contract_c,
                "behavior": "Continue resume baseline",
                "test_ids": ["map-core"],
            }],
        })

    _owner._put_json(root, full_manifest, {
        "schema_version": "newrouge.mvg-integration.v1",
        "mvg_id": "m1-full",
        "coverage": {
            "mode": "full",
            "scope_id": "m1-full",
            "required_flow_ids": required_flows,
            "blocking_task_ids": blocking_tasks,
            "excluded_claims": ["Manual playtest checks require explicit signoff"],
        },
        "flows": manifest_flows,
        "tests": manifest_tests,
    })
