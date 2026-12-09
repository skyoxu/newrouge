"""Scope runner scheduled scope tests."""

from __future__ import annotations

from typing import Any


def _collect_scope_executable_tests(_owner, state):
    state.manifest_tests_by_id = {t["id"]: t for t in state.manifest_doc["tests"]}
    state.obligations_by_id = {o["obligation_id"]: o for o in state.scope_doc.get("obligations") or []}
    state.obligation_tier_by_test: dict[str, str] = {}
    for o in state.scope_doc.get("obligations") or []:
        for tid in o.get("test_ids") or []:
            if tid not in state.obligation_tier_by_test or o["tier"] == "existing_required":
                state.obligation_tier_by_test[tid] = o["tier"]

    scope_exec_items = list((state.scope_doc.get("execution_plan") or {}).get("executable_tests") or [])
    manifest_flow_ids = {f["id"] for f in state.manifest_doc["flows"]}
    single_manifest = len(state.allowed_manifests) <= 1

    state.scoped_dotnet_gdunit: list[dict[str, Any]] = []
    state.scoped_other_scripts: list[dict[str, Any]] = []
    state.scoped_test_ids: set[str] = set()
    state.selected_flows: set[str] = set()
    for item in scope_exec_items:
        if item.get("kind") == "other_verification":
            state.scoped_other_scripts.append(item)
            continue
        if item.get("kind") in {"dotnet", "gdunit"}:
            item_flows = set(item.get("flow_ids") or [])
            if single_manifest or bool(item_flows & manifest_flow_ids) or item.get("test_id") in state.manifest_tests_by_id:
                state.scoped_dotnet_gdunit.append(item)
                state.scoped_test_ids.add(item["test_id"])
                state.selected_flows.update(item_flows & manifest_flow_ids)


def _select_requested_runtime_specs(_owner, state):
    state.raw_test_specs: list[dict[str, Any]] = []
    superset_extra_ids: list[str] = []
    if state.strategy_used == "conservative_superset":
        state.receipt["superset_executed"] = True
        state.receipt["selective_execution_claimed"] = False
        for item in state.scoped_dotnet_gdunit:
            mrow = state.manifest_tests_by_id[item["test_id"]]
            state.raw_test_specs.append({
                "test": mrow,
                "obligation_id": item.get("obligation_id"),
                "tier": item.get("tier", "existing_required"),
                "flow_ids": list(item.get("flow_ids") or []),
                "requirement_ids": list(item.get("requirement_ids") or []),
                "is_superset_extra": False,
            })
        for mrow in state.manifest_doc["tests"]:
            tid = mrow["id"]
            if mrow.get("state") == "implemented" and tid not in state.scoped_test_ids:
                superset_extra_ids.append(tid)
                tier = state.obligation_tier_by_test.get(tid, "existing_required")
                if tier == "out_of_scope_future":
                    tier = "existing_required"
                state.raw_test_specs.append({
                    "test": mrow,
                    "obligation_id": f"superset:{tid}",
                    "tier": tier,
                    "flow_ids": [f["id"] for f in state.manifest_doc["flows"] if tid in f.get("test_ids", [])],
                    "requirement_ids": [],
                    "is_superset_extra": True,
                })
                state.selected_flows.update(f["id"] for f in state.manifest_doc["flows"] if tid in f.get("test_ids", []))
        state.receipt["superset_extra_tests"] = sorted(superset_extra_ids)
    else:
        state.receipt["superset_executed"] = False
        state.receipt["selective_execution_claimed"] = True
        state.receipt["superset_extra_tests"] = []
        for item in state.scoped_dotnet_gdunit:
            mrow = state.manifest_tests_by_id[item["test_id"]]
            state.raw_test_specs.append({
                "test": mrow,
                "obligation_id": item.get("obligation_id"),
                "tier": item.get("tier", "existing_required"),
                "flow_ids": list(item.get("flow_ids") or []),
                "requirement_ids": list(item.get("requirement_ids") or []),
                "is_superset_extra": False,
            })
