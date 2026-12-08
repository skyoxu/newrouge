"""Legacy manifest reuse."""

from __future__ import annotations

def _verify_manifest_reuse_and_no_legacy_bindings(
    _owner, diagnostics, manifests_by_path, b1_doc, b2_doc, active_binding_doc,
):
    mvg_preserved = True
    for mpath in (_owner.MVG_CRITICAL_PATH, _owner.MVG_FULL_PATH, _owner.MVG_PILOT_PATH):
        mdoc = manifests_by_path.get(mpath)
        if not isinstance(mdoc, dict):
            mvg_preserved = False
            continue
        flows = {
            f.get("id"): f
            for f in (mdoc.get("flows") or [])
            if isinstance(f, dict) and type(f.get("id")) is str
        }
        if mpath == _owner.MVG_PILOT_PATH:
            if "reward-claim-and-return" not in flows:
                mvg_preserved = False
                continue
            pilot_tests = set(flows["reward-claim-and-return"].get("test_ids") or [])
            if not {"reward-core", "reward-input", "reward-idempotency"}.issubset(pilot_tests):
                mvg_preserved = False
        else:
            if _owner.EXPECTED_LOGICAL_FLOW_KEY not in flows:
                mvg_preserved = False
                continue
            if mpath == _owner.MVG_FULL_PATH:
                f_tests = set(flows[_owner.EXPECTED_LOGICAL_FLOW_KEY].get("test_ids") or [])
                if not set(_owner.REQUIRED_MVG_TEST_IDS).issubset(f_tests):
                    mvg_preserved = False
    if not mvg_preserved:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.MVG_FULL_PATH,
            {"flow": _owner.EXPECTED_LOGICAL_FLOW_KEY, "required_tests": list(_owner.REQUIRED_MVG_TEST_IDS)},
            {"loaded_manifests": sorted(manifests_by_path)},
            _owner.MVG_FULL_PATH,
        ))

    # Real-gap B-origin tasks mapped to plan_id across 1.json, 2.json, and active Stage-5 binding
    bindings_clean = True
    for b_idx, bdoc in enumerate((b1_doc, b2_doc, active_binding_doc), start=1):
        if type(bdoc) is not dict or type(bdoc.get("task_mappings")) is not list:
            bindings_clean = False
            continue
        tmaps = bdoc["task_mappings"]
        if len(tmaps) == 0 or len(tmaps) == 4:
            bindings_clean = False
        for tm in tmaps:
            if type(tm) is not dict or type(tm.get("task_id")) is not int or tm["task_id"] <= _owner.LEGACY_MASTER_TASK_COUNT:
                bindings_clean = False
    return mvg_preserved, bindings_clean


def _verify_scope_inventory_reference_slice(_owner, diagnostics, root, master_by_id):
    baseline_doc, _, _ = _owner._safe_read_json(root, _owner.REWARD_SCOPE_BASELINE_PATH, diagnostics, allow_logs=False)
    baseline_ref_slice_ok = False
    if type(baseline_doc) is dict:
        ref_block = ((baseline_doc.get("reuse_gap_map") or {}).get("inspection_reference_tasks") or {})
        ref_entries = ref_block.get("entries") if type(ref_block) is dict else None
        if type(ref_entries) is list and len(ref_entries) == len(_owner.LEGACY_REWARD_TASK_IDS):
            expected_pairs = [
                (e.get("task_id"), e.get("master_status"))
                for e in ref_entries
                if type(e) is dict
            ]
            actual_pairs = [
                (rtid, (master_by_id.get(rtid) or {}).get("status"))
                for rtid in _owner.LEGACY_REWARD_TASK_IDS
            ]
            baseline_ref_slice_ok = (
                expected_pairs == actual_pairs
                and [tid for tid, _ in expected_pairs] == list(_owner.LEGACY_REWARD_TASK_IDS)
            )
    if not baseline_ref_slice_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.REWARD_SCOPE_BASELINE_PATH,
            {"reference_tasks": list(_owner.LEGACY_REWARD_TASK_IDS), "matches_committed_baseline": True},
            {"baseline_ref_slice_ok": baseline_ref_slice_ok},
            _owner.REWARD_SCOPE_BASELINE_PATH,
        ))
    return baseline_ref_slice_ok
