"""Chapter6 gate stage5 binding basis."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_chapter6_gate_stage5_nonflow_evidence as _stage5_nonflow_evidence


def _require_committed_stage5_bindings(_owner, loaded_bindings, entity_id):
    if not loaded_bindings:
        _owner._fail(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected={"committed_stage5_bindings": "nonempty", "return_stage": "5"},
            actual={"binding_count": 0, "return_stage": "5"},
            resume_ref=_owner.task_resolver.ORIGINS_PATH,
        )

    for pid, (bref, _braw, bdoc, _mapping) in sorted(loaded_bindings.items()):
        bstage = str(bdoc.get("stage") or "")
        if bstage != "5":
            rstage = "4" if bstage == "3C" else "5"
            _owner._fail(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected={"plan_id": pid, "binding_stage": "5", "return_stage": rstage},
                actual={"plan_id": pid, "binding_stage": bstage, "return_stage": rstage},
                resume_ref=bref["path"],
            )


def _collect_gate_plan_dispositions(_owner, pdoc, pid, entity_id, _pref):
    disps = {
        row["requirement_id"]: row
        for row in (pdoc.get("requirement_verification") or [])
        if type(row) is dict and row.get("requirement_id")
    }
    app_by_req = {
        row["requirement_id"]: row
        for row in (pdoc.get("applicability") or [])
        if type(row) is dict and row.get("requirement_id")
    }
    has_flow_disp = any(row.get("disposition") == "flow" for row in disps.values())
    has_source_gap = any(row.get("disposition") == "source_gap" for row in disps.values())
    if has_source_gap:
        _owner._fail(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            stage=_owner.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"source_gap": False, "return_stage": "3B"},
            actual={"plan_id": pid, "has_source_gap": True, "return_stage": "3B"},
            resume_ref=_pref["path"],
        )
    return disps, app_by_req, has_flow_disp


def _verify_gate_manifest_binding(_owner, manifest_refs_for_plan, pid, entity_id, bref, bound_manifests):
    if not manifest_refs_for_plan:
        _owner._fail(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected={"bound_mvg_manifests": "nonempty", "return_stage": "5"},
            actual={"plan_id": pid, "manifest_refs": 0, "return_stage": "5"},
            resume_ref=bref["path"],
        )
    for mref in manifest_refs_for_plan:
        mpath = _owner.preflight.path(mref["ref"])
        if mpath not in bound_manifests:
            _owner._fail(
                _owner.codec.ReasonCode.FILE_NOT_FOUND,
                stage=_owner.codec.Stage.PATH,
                entity_id=entity_id,
                expected={"manifest_path": mpath, "return_stage": "5"},
                actual={"exists": False, "return_stage": "5"},
                resume_ref=mpath,
            )


def _verify_gate_single_stage5_plan(
    _owner, root_path, pid, bref, bdoc, pdoc, _pref, master_tasks, bound_manifests, entity_id,
    sealed_digests,
):
    sem = _owner.stage5_obls.extract_stage5_semantics(
        pdoc,
        bdoc,
        master_tasks=master_tasks,
        manifests=bound_manifests,
    )
    disps, app_by_req, has_flow_disp = _collect_gate_plan_dispositions(_owner, pdoc, pid, entity_id, _pref)

    manifest_refs_for_plan = list(sem.get("manifest_refs") or [])
    other_verif_refs_for_plan = list(sem.get("other_verification_refs") or [])

    is_flow_plan = bool(has_flow_disp or manifest_refs_for_plan)
    if is_flow_plan:
        _verify_gate_manifest_binding(_owner, manifest_refs_for_plan, pid, entity_id, bref, bound_manifests)

    other_rows = [
        (rid, vrow)
        for rid, vrow in sorted(disps.items())
        if vrow.get("disposition") == "other_verification"
    ]
    deferred_rows = [
        (rid, vrow)
        for rid, vrow in sorted(disps.items())
        if vrow.get("disposition") == "deferred"
    ]
    if other_rows:
        _stage5_nonflow_evidence._verify_gate_other_verification(_owner,
            root_path, other_rows, app_by_req, entity_id, _pref, bref, other_verif_refs_for_plan, sealed_digests,
        )
    if not is_flow_plan:
        _stage5_nonflow_evidence._verify_gate_legal_nonflow_plan(_owner,
            root_path, pdoc, pid, _pref, entity_id, sealed_digests, disps, other_rows, deferred_rows, bref, app_by_req,
        )
    result = {
        "plan_id": pid,
        "binding_revision": bdoc.get("binding_revision"),
        "stage": bdoc.get("stage"),
        "is_flow": is_flow_plan,
        "manifest_paths": sorted(_owner.preflight.path(m["ref"]) for m in manifest_refs_for_plan),
        "other_verification_paths": sorted(
            _owner.preflight.path(f["path"])
            for oref in other_verif_refs_for_plan
            for f in (oref.get("files") or [])
        ),
        "obligations_by_category": _owner.deepcopy(sem.get("obligations_by_category") or {}),
        "deduplication": _owner.deepcopy(sem.get("deduplication") or {}),
    }
    return result, is_flow_plan, bool(other_rows) or not is_flow_plan


def _validate_stage5_bindings_for_gate(
    _owner, root_path: Path, tid: int, origin: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Verify all committed Stage-5 bindings, manifests or legal non-Flow other_verification_refs."""
    entity_id = str(tid)
    # Reject freeform N/A labels unconditionally.
    detected_na = list((origin.get("non_flow_summary") or {}).get("detected_non_authoritative_labels") or [])
    if detected_na:
        _owner._fail(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            stage=_owner.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"non_authoritative_labels": [], "return_stage": "5"},
            actual={"detected_non_authoritative_labels": detected_na, "return_stage": "5"},
            resume_ref=_owner.task_resolver.TRIPLET["back"],
        )

    (
        loaded_plans,
        loaded_bindings,
        sealed_digests,
        _views,
        master_tasks,
        _back_by_tid,
        _gameplay_by_tid,
    ) = _owner.ch5_b._load_plan_and_binding_bundle(root_path, origin)

    _require_committed_stage5_bindings(_owner, loaded_bindings, entity_id)

    bound_manifests = _owner.ch5_b._load_bound_manifests(root_path, loaded_bindings, entity_id=entity_id)

    per_plan: list[dict[str, Any]] = []
    any_flow = False
    any_non_flow = False
    for pid, (bref, _braw, bdoc, _mapping) in sorted(loaded_bindings.items()):
        _pref, _praw, pdoc = loaded_plans[pid]
        result, flow_plan, non_flow_plan = _verify_gate_single_stage5_plan(_owner,
            root_path, pid, bref, bdoc, pdoc, _pref, master_tasks, bound_manifests, entity_id, sealed_digests,
        )
        per_plan.append(result)
        any_flow = any_flow or flow_plan
        any_non_flow = any_non_flow or non_flow_plan

    live_reverification = _owner.ch5_b._compute_live_reverification(
        tid,
        master_tasks=master_tasks,
        loaded_plans=loaded_plans,
        loaded_bindings=loaded_bindings,
        manifests=bound_manifests,
    )
    stage5_summary = {
        "mode": "mixed" if (any_flow and any_non_flow) else ("flow" if any_flow else ("non_flow" if any_non_flow else "unknown")),
        "has_flow_obligations": any_flow,
        "has_non_flow_obligations": any_non_flow,
        "plans": per_plan,
        "reverification": live_reverification,
    }
    return stage5_summary, live_reverification
