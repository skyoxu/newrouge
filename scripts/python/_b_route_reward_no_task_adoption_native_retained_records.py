"""Native retained records."""

from __future__ import annotations

from typing import Any


def _read_native_retained_status(_owner, diagnostics, root):
    handoff_doc, handoff_dg, _ = _owner._safe_read_json(
        root, _owner.RETAINED_3B_HANDOFF, diagnostics, allow_logs=True, optional=True
    )
    admit_doc, admit_dg, _ = _owner._safe_read_json(
        root, _owner.RETAINED_3B_ADMISSION, diagnostics, allow_logs=True, optional=True
    )
    retained_3b_present = handoff_doc is not None or admit_doc is not None
    log_retention_mode = "retained_local_logs" if retained_3b_present else "clean_clone_formal_only"

    retained_3b_summary: dict[str, _owner.Any] = {
        "log_retention_mode": log_retention_mode,
        "handoff_present": handoff_doc is not None,
        "admission_review_present": admit_doc is not None,
    }
    return handoff_dg, admit_dg, retained_3b_present, log_retention_mode, retained_3b_summary


def _verify_native_owner_files(_owner, diagnostics, plan_rel, plan_doc, handoff_dg, admit_dg):
    for ref_obj in plan_doc.get("adoption_proof_refs") or []:
        if not isinstance(ref_obj, dict):
            continue
        for frow in ref_obj.get("files") or []:
            if isinstance(frow, dict) and frow.get("path") == _owner.RETAINED_3B_ADMISSION:
                if admit_dg != frow.get("raw_digest"):
                    diagnostics.append(_owner._diag(
                        _owner.codec.ReasonCode.DIGEST_MISMATCH,
                        _owner.codec.Stage.REFERENCE,
                        _owner.RETAINED_3B_ADMISSION,
                        frow.get("raw_digest"),
                        admit_dg,
                        plan_rel,
                    ))
    native_ref = plan_doc.get("native_candidate_ref") or {}
    for frow in (native_ref.get("files") or []) if isinstance(native_ref, dict) else []:
        if isinstance(frow, dict) and frow.get("path") == _owner.RETAINED_3B_HANDOFF:
            if handoff_dg != frow.get("raw_digest"):
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.DIGEST_MISMATCH,
                    _owner.codec.Stage.REFERENCE,
                    _owner.RETAINED_3B_HANDOFF,
                    frow.get("raw_digest"),
                    handoff_dg,
                    plan_rel,
                ))


def _verify_original_native_workspaces(_owner, diagnostics, root, retained_3b_summary):
    ga_dir = _owner._safe_path(root, _owner.RETAINED_3B_GLOBAL_AUDITS_DIR, allow_logs=True)
    if ga_dir.is_dir():
        ga_files = sorted(p for p in ga_dir.iterdir() if p.is_file() and p.suffix == ".json")
        matched_ga = None
        for gf in ga_files:
            rel_gf = f"{_owner.RETAINED_3B_GLOBAL_AUDITS_DIR}/{gf.name}"
            gdoc, gdg, _ = _owner._safe_read_json(root, rel_gf, diagnostics, allow_logs=True)
            if isinstance(gdoc, dict) and gdoc.get("schema_version") == "newrouge.mvg-global-audit.v1":
                matched_ga = (rel_gf, gdg, gdoc)
                break
        if matched_ga is None:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.FILE_NOT_FOUND,
                _owner.codec.Stage.REFERENCE,
                _owner.RETAINED_3B_GLOBAL_AUDITS_DIR,
                "newrouge.mvg-global-audit.v1 artifact",
                "missing",
                _owner.RETAINED_3B_GLOBAL_AUDITS_DIR,
            ))
        else:
            rel_gf, gdg, gdoc = matched_ga
            budget = (gdoc.get("binding") or {}).get("budget") or {}
            lin = budget.get("lineage_invocations") or {}
            ga_ok = (
                gdoc.get("status") == "passed"
                and gdoc.get("complete_chain") is True
                and gdoc.get("hard_conflicts") == []
                and budget.get("total_invocations") == 61
                and lin == {"candidate-1": 21, "candidate-2": 26, "candidate-3": 11}
            )
            if not ga_ok:
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    _owner.codec.Stage.CONTENT,
                    rel_gf,
                    "passed complete_chain global audit with total_invocations=61 and lineage 21/26/11",
                    {"status": gdoc.get("status"), "complete_chain": gdoc.get("complete_chain"),
                     "total_invocations": budget.get("total_invocations"), "lineage_invocations": lin},
                    rel_gf,
                ))
            planned_objs = (gdoc.get("planned_obligations") or {}).get("implementation_objects") or []
            planned_legal = bool(planned_objs) and all(
                isinstance(o, dict) and o.get("availability") == "planned" and o.get("target_ref") is None
                for o in planned_objs
            )
            if not planned_legal:
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    _owner.codec.Stage.CONTENT,
                    rel_gf,
                    "Stage-3B planned_obligations.implementation_objects with availability='planned' and target_ref=null",
                    len(planned_objs),
                    rel_gf,
                ))
            retained_3b_summary["global_audit"] = {
                "path": rel_gf,
                "raw_digest": gdg,
                "status": gdoc.get("status"),
                "complete_chain": gdoc.get("complete_chain"),
                "total_invocations": budget.get("total_invocations"),
                "lineage_invocations": lin,
                "planned_implementation_object_count": len(planned_objs),
            }
