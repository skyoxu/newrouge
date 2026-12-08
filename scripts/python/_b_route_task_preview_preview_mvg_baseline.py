"""Task preview preview mvg baseline."""

from __future__ import annotations

from typing import Any


def _validate_updated_flow_baseline_coverage(
    _owner, flow_tids, updated_ops_by_tid, bfid, required_plan_reqs, expected_obl,
    replacement_intact, manifest_info,
):
    for utid in sorted(flow_tids & set(updated_ops_by_tid)):
        uop = updated_ops_by_tid[utid]
        dropped_flow = "flow_ids" in uop and bfid not in uop["flow_ids"]
        dropped_reqs = "requirement_ids" in uop and bool(required_plan_reqs - set(uop["requirement_ids"]))
        dropped_obl = (
            "obligation_ids" in uop
            and expected_obl is not None
            and expected_obl not in uop["obligation_ids"]
        )
        if (dropped_flow or dropped_reqs or dropped_obl) and not replacement_intact:
            _owner._fail(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                owning_stage="3C",
                entity_id=bfid,
                expected="update must not drop cumulative MVG baseline flow_ids/obligations without replacement",
                actual={
                    "flow_id": bfid,
                    "updated_task_id": utid,
                    "dropped_flow": dropped_flow,
                    "dropped_reqs": dropped_reqs,
                    "dropped_obl": dropped_obl,
                },
                resume_ref=manifest_info["path"],
                path=manifest_info["path"],
            )


def _check_single_mvg_flow_non_weakening(
    _owner, flow, plan_req_ids, active_deltas, flow_obligation_id, retired_tids,
    split_source_tids, absorbed_merge_source_tids, updated_ops_by_tid, manifest_info,
):
    if not isinstance(flow, dict):
        return
    bfid = flow.get("id")
    if not isinstance(bfid, str) or not bfid:
        return
    flow_tids = {
        int(t)
        for t in flow.get("task_ids", [])
        if isinstance(t, int) or (isinstance(t, str) and t.isdigit())
    }
    bflow_reqs = {r for r in flow.get("requirement_ids", []) if isinstance(r, str)}
    required_plan_reqs = bflow_reqs & plan_req_ids

    covering_deltas = [d for d in active_deltas if bfid in d.get("flow_ids", [])]
    covered_bfid_reqs: set[str] = set()
    covered_bfid_obls: set[str] = set()
    for d in covering_deltas:
        covered_bfid_reqs.update(d.get("requirement_ids", []))
        covered_bfid_obls.update(d.get("obligation_ids", []))
    expected_obl = flow_obligation_id.get(bfid)
    replacement_intact = (
        bool(covering_deltas)
        and (expected_obl is None or expected_obl in covered_bfid_obls)
        and (required_plan_reqs <= covered_bfid_reqs)
    )

    dropped_retired = sorted(flow_tids & retired_tids)
    if dropped_retired and not replacement_intact:
        _owner._fail(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            owning_stage="3C",
            entity_id=bfid,
            expected="retire must not weaken or orphan cumulative MVG baseline flow task_ids without replacement",
            actual={"flow_id": bfid, "retired_task_ids": dropped_retired},
            resume_ref=manifest_info["path"],
            path=manifest_info["path"],
        )

    dropped_split = sorted(flow_tids & split_source_tids)
    if dropped_split and not replacement_intact:
        _owner._fail(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            owning_stage="3C",
            entity_id=bfid,
            expected="split must preserve cumulative MVG baseline flow/obligations across resulting active mappings",
            actual={"flow_id": bfid, "split_source_task_ids": dropped_split},
            resume_ref=manifest_info["path"],
            path=manifest_info["path"],
        )

    dropped_merged = sorted(flow_tids & absorbed_merge_source_tids)
    if dropped_merged and not replacement_intact:
        _owner._fail(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            owning_stage="3C",
            entity_id=bfid,
            expected="merge absorbing baseline task_ids must preserve cumulative MVG baseline flow/obligations",
            actual={"flow_id": bfid, "absorbed_merge_source_task_ids": dropped_merged},
            resume_ref=manifest_info["path"],
            path=manifest_info["path"],
        )
    _validate_updated_flow_baseline_coverage(_owner,
        flow_tids, updated_ops_by_tid, bfid, required_plan_reqs, expected_obl, replacement_intact, manifest_info,
    )


def _check_mvg_baseline_non_weakening(
    _owner, *, manifest_info: dict[str, Any] | None, change_intents: dict[str, Any] | None,
    plan_req_ids: set[str], flow_obligation_id: dict[str, str],
    explicit_and_reused_deltas: list[dict[str, Any]], retired_tids: set[int],
    split_source_tids: set[int], absorbed_merge_source_tids: set[int],
    updated_ops_by_tid: dict[int, dict[str, Any]],
) -> None:
    if manifest_info is None or change_intents is None:
        return
    baseline_doc = manifest_info["document"]
    active_deltas = [d for d in explicit_and_reused_deltas if d["action"] != "retire"]

    for flow in baseline_doc.get("flows", []):
        _check_single_mvg_flow_non_weakening(_owner,
            flow, plan_req_ids, active_deltas, flow_obligation_id, retired_tids, split_source_tids,
            absorbed_merge_source_tids, updated_ops_by_tid, manifest_info,
        )
