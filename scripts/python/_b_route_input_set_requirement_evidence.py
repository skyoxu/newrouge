"""Input set requirement evidence."""

from __future__ import annotations


def _collect_disposition_evidence_refs(
    _owner,
    effective_dispositions,
    loaded_plans,
    other_verif_refs_collected,
    observations,
    sealed_digests,
    items,
    sealed_log_paths,
    entity_id,
):
    plan_disp_ev_ids: dict[str, set[str]] = {}
    for disp in effective_dispositions:
        dpid = disp["plan_id"]
        plan_disp_ev_ids.setdefault(dpid, set()).update(disp.get("evidence_ids", []))
        if dpid not in loaded_plans:
            continue
        _pref, _praw, pdoc = loaded_plans[dpid]
        ev_map = {(r["owner"], r["ref"]): r for r in pdoc["evidence_source_refs"]}
        if disp["disposition"] == "other_verification" and disp["verification_ref"]:
            eref = ev_map.get(("other_verification", disp["verification_ref"]))
            if eref is not None:
                other_verif_refs_collected.append((eref, True))
        elif disp["disposition"] == "deferred" and disp["authority_ref"]:
            aref = ev_map.get(("authority", disp["authority_ref"]))
            if aref is not None:
                _owner._observe_owned_ref_items(
                    aref,
                    observations=observations,
                    sealed_digests=sealed_digests,
                    allow_sealed_logs=True,
                    category="deferred_authority",
                    return_stage="5",
                    committed=True,
                    items=items,
                    sealed_log_paths=sealed_log_paths,
                    entity_id=entity_id,
                )
    return plan_disp_ev_ids


def _observe_requirement_evidence_items(
    _owner,
    loaded_plans,
    applicable_reqs_by_plan,
    other_verif_refs_collected,
    plan_disp_ev_ids,
    entity_id,
    applicable_flows_from_bindings,
    observations,
    sealed_digests,
    items,
    sealed_log_paths,
):
    for pid in sorted(loaded_plans):
        _pref, _praw, pdoc = loaded_plans[pid]
        ev_map = {(r["owner"], r["ref"]): r for r in pdoc["evidence_source_refs"]}
        plan_reqs = applicable_reqs_by_plan.get(pid, set())
        for app_row in pdoc.get("applicability", []):
            if app_row["requirement_id"] in plan_reqs:
                for oref in app_row.get("other_verification_refs", []):
                    other_verif_refs_collected.append((oref, True))
        req_ev_by_id = {r["evidence_id"]: r for r in pdoc.get("requirement_evidence", [])}
        app_ev_ids = plan_disp_ev_ids.get(pid, set())
        for ev_id in sorted(app_ev_ids):
            if ev_id not in req_ev_by_id:
                _owner._fail(
                    _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=entity_id,
                    expected="declared requirement_evidence entry matching evidence_id",
                    actual={"plan_id": pid, "evidence_id": ev_id},
                    resume_ref=_pref["path"],
                )
        for ev_row in pdoc.get("requirement_evidence", []):
            ev_applicable = (
                ev_row["evidence_id"] in app_ev_ids
                or ev_row["requirement_id"] in plan_reqs
                or bool(set(ev_row.get("flow_ids", [])) & applicable_flows_from_bindings)
            )
            if not ev_applicable:
                continue
            ev_owned = ev_map.get((ev_row["kind"], ev_row["source_ref"]))
            if ev_owned is not None:
                _owner._observe_owned_ref_items(
                    ev_owned,
                    observations=observations,
                    sealed_digests=sealed_digests,
                    allow_sealed_logs=True,
                    category="requirement_evidence",
                    return_stage="5",
                    committed=True,
                    items=items,
                    sealed_log_paths=sealed_log_paths,
                    entity_id=entity_id,
                )
