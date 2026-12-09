"""Task preview preview binding objects."""

from __future__ import annotations

from typing import Any


def _materialize_declared_preview_objects(_owner, plan, task_mappings, existing_impl_by_id, mapped_existing_tids):
    req_to_existing_tids: dict[str, set[int]] = {}
    req_to_candidate_keys: dict[str, set[str]] = {}
    for m in task_mappings:
        # Skip pure integration_only_owner tasks when attributing runtime commands/states.
        if set(m["roles"]) == {"integration_only_owner"}:
            continue
        for rid in m["requirement_ids"]:
            if m["task_id"] is not None:
                req_to_existing_tids.setdefault(rid, set()).add(m["task_id"])
            else:
                req_to_candidate_keys.setdefault(rid, set()).add(m["candidate_key"])

    impl_objects: list[dict[str, Any]] = []
    seen_impl_ids: set[str] = set()
    for def_kind, plural, obj_kind in (
        ("command", "commands", "command"),
        ("state", "states", "read_only_state"),
    ):
        for item in plan["definitions"].get(plural, []):
            obj_id = f"{def_kind}:{item['id']}"
            seen_impl_ids.add(obj_id)
            resp_tids: set[int] = set()
            resp_ckeys: set[str] = set()
            for rid in item.get("requirement_ids", []):
                resp_tids.update(req_to_existing_tids.get(rid, set()))
                resp_ckeys.update(req_to_candidate_keys.get(rid, set()))
            if obj_id in existing_impl_by_id:
                existing_obj = _owner.copy.deepcopy(existing_impl_by_id[obj_id])
                kept_tids = {
                    tid for tid in existing_obj.get("responsible_task_ids", [])
                    if tid in mapped_existing_tids
                }
                merged_tids = sorted(kept_tids | resp_tids)
                if not merged_tids and not resp_ckeys:
                    continue
                existing_obj["responsible_task_ids"] = merged_tids
                if resp_ckeys:
                    existing_obj["responsible_candidate_keys"] = sorted(resp_ckeys)
                else:
                    existing_obj.pop("responsible_candidate_keys", None)
                impl_objects.append(existing_obj)
                continue
            if not resp_tids and not resp_ckeys:
                # Only integration_only_owner or deferred: do not fabricate runtime API ownership.
                continue
            entry: dict[str, Any] = {
                "id": obj_id,
                "kind": obj_kind,
                "availability": "planned",
                "responsible_task_ids": sorted(resp_tids),
                "expected_type": f"planned:{obj_kind}:{item['id']}",
                "lifecycle": "planned_for_chapter4_refinement",
                "target_ref": None,
                "later_checks": ["type", "compile", "binding"],
            }
            if resp_ckeys:
                entry["responsible_candidate_keys"] = sorted(resp_ckeys)
            impl_objects.append(entry)
    return impl_objects, seen_impl_ids


def _retain_mapped_implementation_objects(_owner, mapped_existing_tids, impl_objects, seen_impl_ids, existing_impl_by_id):
    for obj_id, obj in sorted(existing_impl_by_id.items()):
        if obj_id in seen_impl_ids:
            continue
        kept_tids = sorted(tid for tid in obj.get("responsible_task_ids", []) if tid in mapped_existing_tids)
        if kept_tids:
            retained_obj = _owner.copy.deepcopy(obj)
            retained_obj["responsible_task_ids"] = kept_tids
            impl_objects.append(retained_obj)
