"""Scope runner scheduled scope deduplication."""

from __future__ import annotations

from typing import Any


def _merge_runtime_test_identities(_owner, state):
    manifest_flows_by_test: dict[str, set[str]] = {}
    for mf in state.manifest_doc.get("flows") or []:
        fid = mf.get("id")
        if not isinstance(fid, str):
            continue
        for tid in mf.get("test_ids") or []:
            manifest_flows_by_test.setdefault(tid, set()).add(fid)

    dedup_map: dict[tuple[Any, ...], dict[str, Any]] = {}
    state.run_test_specs: list[dict[str, Any]] = []
    for spec in state.raw_test_specs:
        t = spec["test"]
        norm_lvl = _owner.normalize_evidence_tier(t["kind"], t.get("evidence_level"))
        dedup_key = (
            t["id"],
            t["kind"],
            t["path"],
            str(t.get("selector") or ""),
            int(t.get("min_tests") or 1),
            norm_lvl,
            str(t.get("challenge") or ""),
        )
        extra_flows = set(spec.get("flow_ids") or []) | (manifest_flows_by_test.get(t["id"], set()) & state.selected_flows)
        if dedup_key in dedup_map:
            existing = dedup_map[dedup_key]
            existing["flow_ids"] = sorted(set(existing["flow_ids"]) | extra_flows)
            existing["requirement_ids"] = sorted(set(existing["requirement_ids"]) | set(spec.get("requirement_ids") or []))
            if spec.get("obligation_id") and spec["obligation_id"] not in existing["obligation_ids"]:
                existing["obligation_ids"].append(spec["obligation_id"])
            if spec.get("tier") == "existing_required":
                existing["tier"] = "existing_required"
            existing["is_superset_extra"] = existing["is_superset_extra"] and bool(spec.get("is_superset_extra"))
        else:
            merged_flows = sorted(extra_flows)
            merged_spec = {
                "test": t,
                "obligation_id": spec.get("obligation_id"),
                "obligation_ids": [spec["obligation_id"]] if spec.get("obligation_id") else [],
                "tier": spec.get("tier", "existing_required"),
                "flow_ids": merged_flows,
                "requirement_ids": sorted(set(spec.get("requirement_ids") or [])),
                "is_superset_extra": bool(spec.get("is_superset_extra")),
            }
            dedup_map[dedup_key] = merged_spec
            state.run_test_specs.append(merged_spec)

    for spec in state.run_test_specs:
        spec["requirement_coverage"] = _owner.evidence_reuse.collect_requirement_route_coverage(
            state.execution_root,
            state.scope_doc,
            spec["flow_ids"],
            fallback_requirement_ids=spec["requirement_ids"],
        )
