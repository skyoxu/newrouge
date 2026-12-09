"""Task preview preview outputs."""

from __future__ import annotations


def _assemble_task_change_preview(
    _owner, result, plan, plan_ref, flows_by_id, dispositions, triplet, existing_binding,
    manifest_info, change_intents, ledger_blocks, origins,
):
    inventory_result = _owner._inventory_and_plan_deltas(
        plan=plan,
        plan_ref=plan_ref,
        flows_by_id=flows_by_id,
        dispositions=dispositions,
        triplet=triplet,
        existing_binding=existing_binding,
        manifest_info=manifest_info,
        change_intents=change_intents,
        ledger_blocks=ledger_blocks,
    )
    parts = _owner._aggregate_parts(plan, flows_by_id)
    binding_preview, origins_preview, schema_compat = _owner._build_binding_and_origins_preview(
        plan=plan,
        plan_ref=plan_ref,
        origins=origins,
        existing_binding=existing_binding,
        manifest_info=manifest_info,
        all_deltas=inventory_result["all_deltas"],
        removed_existing_tids=inventory_result["removed_existing_tids"],
        obligations=inventory_result["obligations"],
        other_verification_refs=inventory_result["other_verification_refs"],
        parts=parts,
    )

    result["view_deltas"] = inventory_result["view_deltas"]
    result["binding_preview"] = binding_preview
    result["origins_preview"] = origins_preview
    result["schema_compatibility"] = schema_compat
    return inventory_result


def _describe_task_preview_reuse(_owner, result, flows_by_id, dispositions, inventory_result):
    result["reuse_inventory"] = {
        "flow_count": len(flows_by_id),
        "flows": [
            {
                "id": f["id"],
                "requirement_ids": sorted(set(f["requirement_ids"]) & set(dispositions["requirements"])),
                "applicable_part_kinds": sorted(p["kind"] for p in f["parts"] if p["applicability"] == "applicable"),
                "handoff_count": len(f.get("handoffs", [])),
                "state_owner_count": len(f.get("state_owners", [])),
                "verification_targets": sorted(set(f.get("verification_targets", []))),
            }
            for _fid, f in sorted(flows_by_id.items())
        ],
        "other_verification_items": inventory_result["other_verification_items"],
        "deferred_items": inventory_result["deferred_items"],
        "non_task_sinks": inventory_result["non_task_sinks_inventory"],
        "real_gaps": inventory_result["real_gaps"],
        "gap_count": len(inventory_result["real_gaps"]),
        "action_counts": inventory_result["action_counts"],
        "all_reused": (
            len(inventory_result["real_gaps"]) == 0
            and inventory_result["action_counts"]["create"] == 0
            and inventory_result["action_counts"]["split"] == 0
            and inventory_result["action_counts"]["update"] == 0
            and inventory_result["action_counts"]["merge"] == 0
            and inventory_result["action_counts"]["retire"] == 0
        ),
        "fabricated_runtime_apis": False,
    }
