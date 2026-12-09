"""Task preview preview binding mappings."""

from __future__ import annotations

from typing import Any


def _aggregate_preview_task_mappings(_owner, all_deltas):
    existing_map: dict[int, dict[str, Any]] = {}
    candidate_map: dict[str, dict[str, Any]] = {}
    for delta in all_deltas:
        if delta["action"] == "retire":
            continue
        tid = delta["task_id"]
        view = delta["view"]
        bid = delta.get("business_id") or delta.get("proposed_business_id")
        if tid is not None:
            row = existing_map.setdefault(
                tid,
                {
                    "task_id": tid,
                    "view_refs": [],
                    "requirement_ids": set(),
                    "flow_ids": set(),
                    "part_kinds": set(),
                    "roles": set(),
                    "obligation_ids": set(),
                },
            )
        else:
            ckey = delta["candidate_key"]
            row = candidate_map.setdefault(
                ckey,
                {
                    "task_id": None,
                    "candidate_key": ckey,
                    "view_refs": [],
                    "requirement_ids": set(),
                    "flow_ids": set(),
                    "part_kinds": set(),
                    "roles": set(),
                    "obligation_ids": set(),
                },
            )
        vref = {"view": view, "business_id": bid}
        if vref not in row["view_refs"]:
            row["view_refs"].append(vref)
        row["requirement_ids"].update(delta.get("requirement_ids", []))
        row["flow_ids"].update(delta.get("flow_ids", []))
        row["part_kinds"].update(delta.get("part_kinds", []))
        row["roles"].update(delta.get("roles", []))
        row["obligation_ids"].update(delta.get("obligation_ids", []))
    return existing_map, candidate_map


def _order_preview_task_mappings(_owner, parts, existing_map, candidate_map):
    applicable_part_set = {p["kind"] for p in parts if p["applicability"] == "applicable"}
    task_mappings: list[dict[str, Any]] = []
    for tid in sorted(existing_map):
        row = existing_map[tid]
        task_mappings.append(
            {
                "task_id": tid,
                "view_refs": sorted(row["view_refs"], key=lambda x: (x["view"], x["business_id"])),
                "requirement_ids": sorted(row["requirement_ids"]),
                "flow_ids": sorted(row["flow_ids"]),
                "part_kinds": sorted(row["part_kinds"] & applicable_part_set),
                "roles": sorted(row["roles"]),
                "obligation_ids": sorted(row["obligation_ids"]),
            }
        )
    for ckey in sorted(candidate_map):
        row = candidate_map[ckey]
        task_mappings.append(
            {
                "task_id": None,
                "candidate_key": ckey,
                "view_refs": sorted(row["view_refs"], key=lambda x: (x["view"], x["business_id"])),
                "requirement_ids": sorted(row["requirement_ids"]),
                "flow_ids": sorted(row["flow_ids"]),
                "part_kinds": sorted(row["part_kinds"] & applicable_part_set),
                "roles": sorted(row["roles"]),
                "obligation_ids": sorted(row["obligation_ids"]),
            }
        )
    return task_mappings
