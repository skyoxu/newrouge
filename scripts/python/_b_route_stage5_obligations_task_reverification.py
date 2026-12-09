"""Stage5 obligations task reverification."""

from __future__ import annotations


def _derive_task_reverification(
    _owner, _has_retirement, conserved_task_ids, obls_by_tid, plan_verif_by_req, prior_binding,
    prior_obls_by_id,
):
    prior_tests_by_tid: dict[int, set[str]] = {tid: set() for tid in conserved_task_ids}
    prior_obls_by_tid: dict[int, set[str]] = {tid: set() for tid in conserved_task_ids}
    for m in prior_binding["task_mappings"]:
        tid = m["task_id"]
        prior_obls_by_tid[tid] = set(m["obligation_ids"])
        for oid in m["obligation_ids"]:
            if oid in prior_obls_by_id:
                prior_tests_by_tid[tid].update(prior_obls_by_id[oid].get("test_ids", []))

    for prior_m in sorted(prior_binding["task_mappings"], key=lambda r: r["task_id"]):
        tid = prior_m["task_id"]
        new_oids_set = {o["id"] for o in obls_by_tid[tid]}
        mapped_t_reqs = list(prior_m.get("requirement_ids", []))
        all_deferred = bool(mapped_t_reqs) and all(
            plan_verif_by_req.get(r, {}).get("disposition") == "deferred" for r in mapped_t_reqs
        )
        _owner._require(
            bool(new_oids_set) or all_deferred,
            f"nonempty Stage-5 obligation_ids for conserved Task {tid} unless all mapped requirements are deferred",
            {"task_id": tid, "obligation_ids": sorted(new_oids_set)},
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=str(tid),
            return_stage="5",
        )
        for old_oid in sorted(prior_obls_by_tid[tid]):
            if old_oid not in new_oids_set:
                _owner._require(
                    _has_retirement("retire_obligation", old_oid)
                    or _has_retirement("remove_task_obligation", f"{tid}:{old_oid}", obligation_id=old_oid),
                    f"reviewed specification authority_ref to remove obligation {old_oid} from Task {tid}",
                    {"task_id": tid, "removed_obligation_id": old_oid},
                    _owner.codec.ReasonCode.SEMANTIC_ERROR,
                    entity_id=str(tid),
                    return_stage="5",
                )
    return prior_obls_by_tid


def _derive_obligation_reverification(
    _owner, _effective_obl_flows, bound_manifest_tests, prior_obls_by_id, prior_obls_by_tid,
    req_obligations, triplet,
):
    obl_reverify_info: dict[str, tuple[bool, list[int], list[str]]] = {}
    for ospec in req_obligations:
        oid = ospec["id"]
        cat = ospec["category"]
        prior_o = prior_obls_by_id.get(oid)
        prior_eff_flows = _effective_obl_flows(prior_o)
        prior_vref_keys = {v["ref"] for v in prior_o.get("verification_refs", [])} if prior_o is not None else set()
        new_vref_keys = {v["ref"] for v in ospec["verification_refs"]}
        is_new_obl = (
            prior_o is None
            or cat == "current_new"
            or bool(set(ospec["flow_ids"]) - prior_eff_flows)
            or bool(set(ospec["test_ids"]) - set(prior_o.get("test_ids", [])))
            or bool(set(ospec["requirement_ids"]) - set(prior_o.get("requirement_ids", [])))
            or bool(new_vref_keys - prior_vref_keys)
        )
        newly_assigned_tids = sorted(
            set(ospec["task_ids"]) - {t for t, oset in prior_obls_by_tid.items() if oid in oset}
        )
        planned_in_obl = sorted(
            t for t in set(ospec["test_ids"]) if bound_manifest_tests.get(t, {}).get("state") == "planned"
        )
        obl_reverify_info[oid] = (is_new_obl, newly_assigned_tids, planned_in_obl)
        if ospec.get("skip_reverification", False):
            for tid in ospec["task_ids"]:
                is_done = str(triplet["master"][tid].get("status", "")).lower() == "done"
                if is_done and (is_new_obl or (tid in newly_assigned_tids) or planned_in_obl):
                    _owner._fail(
                        _owner.codec.ReasonCode.SEMANTIC_ERROR,
                        "old done Task cannot skip reverification for new/modified/reassigned obligation or planned test",
                        {
                            "task_id": tid,
                            "obligation_id": oid,
                            "is_new_obligation": is_new_obl,
                            "newly_assigned": tid in newly_assigned_tids,
                            "planned_tests": planned_in_obl,
                        },
                        entity_id=str(tid),
                        return_stage="5",
                    )
    return obl_reverify_info
