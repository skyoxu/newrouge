"""Task compilation allocation entry."""

from __future__ import annotations

from typing import Any


def _occupied_task_ids(_owner, triplet, inventory_ops, operation_id):
    used_tids: set[int] = set()
    for tag_obj in triplet["docs"]["master"].values():
        if isinstance(tag_obj, dict) and isinstance(tag_obj.get("tasks"), list):
            for task in tag_obj["tasks"]:
                if isinstance(task, dict) and type(task.get("id")) is int:
                    used_tids.add(task["id"])
    used_bids: set[str] = set()
    max_ng = 0
    max_gm = 0
    for view_name in ("back", "gameplay"):
        for row in triplet["docs"][view_name]:
            bid = row["id"]
            used_bids.add(bid)
            used_tids.add(row["taskmaster_id"])
            m_ng = _owner._NG_RE.match(bid)
            if m_ng:
                max_ng = max(max_ng, int(m_ng.group(1)))
            m_gm = _owner._GM_RE.match(bid)
            if m_gm:
                max_gm = max(max_gm, int(m_gm.group(1)))

    # Reserve IDs claimed by any OTHER task_compilation operations in inventory.
    for op in inventory_ops:
        if op["operation_id"] == operation_id:
            continue
        if op["schema_version"] != _owner.OPERATION_SCHEMA:
            continue
        for claim in op["frozen"]["allocations"].get("task_ids", {}).values():
            used_tids.add(claim["taskmaster_id"])
            bid = claim["business_id"]
            used_bids.add(bid)
            m_ng = _owner._NG_RE.match(bid)
            if m_ng:
                max_ng = max(max_ng, int(m_ng.group(1)))
            m_gm = _owner._GM_RE.match(bid)
            if m_gm:
                max_gm = max(max_gm, int(m_gm.group(1)))
    return used_tids, used_bids, max_ng, max_gm


def _collect_task_allocation_candidates(_owner, view_deltas):
    candidates: dict[str, dict[str, Any]] = {}
    for view_name in ("back", "gameplay"):
        for delta in view_deltas.get(view_name, []):
            if delta["action"] == "retire" or delta.get("task_id") is not None:
                continue
            ckey = delta["candidate_key"]
            _owner._require(
                type(ckey) is str and bool(ckey),
                "nonempty candidate_key for unallocated delta",
                ckey,
                _owner.codec.ReasonCode.INVALID_TYPE,
            )
            if ckey in candidates:
                _owner._require(
                    candidates[ckey]["view"] == view_name,
                    "one view per candidate_key",
                    ckey,
                )
            else:
                candidates[ckey] = {
                    "view": view_name,
                    "proposed_business_id": delta.get("proposed_business_id") or "",
                }
    return candidates


def _assign_task_allocation_candidates(_owner, candidates, used_tids, used_bids, existing_allocations, next_tid, next_ng, next_gm):
    allocated: dict[str, dict[str, Any]] = {}
    for ckey in sorted(candidates):
        info = candidates[ckey]
        view_name = info["view"]
        proposed_bid = info["proposed_business_id"]
        if existing_allocations is not None:
            _owner._require(
                ckey in existing_allocations.get("task_ids", {}),
                "exact frozen allocation for candidate_key",
                ckey,
                _owner.codec.ReasonCode.INPUT_STALE,
            )
            frozen_item = _owner.deepcopy(existing_allocations["task_ids"][ckey])
            _owner._require(
                frozen_item["view"] == view_name
                and frozen_item["taskmaster_id"] not in used_tids
                and frozen_item["business_id"] not in used_bids,
                "collision-free frozen Task ID allocation",
                frozen_item,
                _owner.codec.ReasonCode.CONFLICT,
            )
            used_tids.add(frozen_item["taskmaster_id"])
            used_bids.add(frozen_item["business_id"])
            allocated[ckey] = frozen_item
            continue

        while next_tid in used_tids:
            next_tid += 1
        tid = next_tid
        used_tids.add(tid)
        next_tid += 1

        is_placeholder = proposed_bid.startswith(("NG-CAND-", "GM-CAND-")) or not proposed_bid
        if not is_placeholder:
            pattern = _owner._GM_RE if view_name == "gameplay" else _owner._NG_RE
            _owner._require(
                pattern.match(proposed_bid) is not None,
                f"permanent {'GM' if view_name == 'gameplay' else 'NG'} business ID",
                proposed_bid,
                _owner.codec.ReasonCode.CONFLICT,
            )
            _owner._require(
                proposed_bid not in used_bids,
                "unique permanent business ID (no collision)",
                proposed_bid,
                _owner.codec.ReasonCode.CONFLICT,
            )
            bid = proposed_bid
            used_bids.add(bid)
        else:
            if view_name == "gameplay":
                while f"GM-{next_gm:04d}" in used_bids:
                    next_gm += 1
                bid = f"GM-{next_gm:04d}"
                next_gm += 1
            else:
                while f"NG-{next_ng:04d}" in used_bids:
                    next_ng += 1
                bid = f"NG-{next_ng:04d}"
                next_ng += 1
            used_bids.add(bid)

        allocated[ckey] = {
            "taskmaster_id": tid,
            "business_id": bid,
            "view": view_name,
            "proposed_business_id": proposed_bid,
        }
    return allocated


def _allocate_permanent_ids(
    _owner, *, triplet: dict[str, Any], view_deltas: dict[str, list[dict[str, Any]]],
    inventory_ops: list[dict[str, Any]], operation_id: str,
    existing_allocations: dict[str, Any] | None,
) -> tuple[dict[str, dict[str, Any]], int]:
    """Allocate permanent taskmaster_id (max+1) and NG/GM business IDs only in prepare."""
    used_tids, used_bids, max_ng, max_gm = _occupied_task_ids(_owner, triplet, inventory_ops, operation_id)

    next_tid_base = (max(used_tids) if used_tids else 0) + 1
    next_tid = next_tid_base
    next_ng = max_ng + 1
    next_gm = max_gm + 1

    # Collect unique candidate_keys deterministically.
    candidates = _collect_task_allocation_candidates(_owner, view_deltas)
    allocated = _assign_task_allocation_candidates(_owner,
        candidates, used_tids, used_bids, existing_allocations, next_tid, next_ng, next_gm,
    )

    return allocated, (existing_allocations["next_taskmaster_id_base"] if existing_allocations is not None else next_tid_base)
