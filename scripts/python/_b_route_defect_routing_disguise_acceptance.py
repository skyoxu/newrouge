"""Defect routing disguise acceptance."""

from __future__ import annotations


def _check_edited_acceptance_and_test_refs(_owner, prop_edits, triplet_info, violations, entity_id):
    if prop_edits:
        target_view = str(prop_edits.get("view") or "").strip().lower()
        checked_views = (target_view,) if target_view in {"back", "gameplay"} else ("back", "gameplay")
        for vname in checked_views:
            live_row = triplet_info.get(f"{vname}_task")
            if not isinstance(live_row, dict):
                continue
            view_edit = prop_edits.get(vname) if isinstance(prop_edits.get(vname), dict) else prop_edits
            live_acc = [str(x).strip() for x in (live_row.get("acceptance") or []) if str(x).strip()]
            live_refs = set(_owner._extract_refs_from_acceptance(live_acc))
            live_trefs = {_owner._norm_rel(str(x)) for x in (live_row.get("test_refs") or []) if str(x).strip()}
            if "acceptance" in view_edit and isinstance(view_edit["acceptance"], list):
                prop_acc = [str(x).strip() for x in view_edit["acceptance"] if str(x).strip()]
                prop_refs = set(_owner._extract_refs_from_acceptance(prop_acc))
                missing_acc = [item for item in live_acc if item not in prop_acc]
                missing_refs = sorted(live_refs - prop_refs)
                if len(prop_acc) < len(live_acc) or missing_acc or missing_refs:
                    violations.append(
                        {
                            "kind": "acceptance_weakened_or_deleted",
                            "owning_stage": "5",
                            "diagnostic": _owner._diag(
                                _owner.codec.ReasonCode.CONFLICT,
                                stage=_owner.codec.Stage.CONTENT,
                                entity_id=entity_id,
                                expected={"view": vname, "preserved_acceptance_count": len(live_acc), "preserved_refs": sorted(live_refs), "return_stage": "5"},
                                actual={"view": vname, "proposed_acceptance_count": len(prop_acc), "missing_acceptance": missing_acc, "missing_refs": missing_refs, "return_stage": "5"},
                                resume_ref=_owner.task_resolver.TRIPLET[vname],
                            ),
                        }
                    )
            if "test_refs" in view_edit and isinstance(view_edit["test_refs"], list):
                prop_trefs = {_owner._norm_rel(str(x)) for x in view_edit["test_refs"] if str(x).strip()}
                removed_trefs = sorted(live_trefs - prop_trefs)
                if removed_trefs:
                    violations.append(
                        {
                            "kind": "test_refs_removed",
                            "owning_stage": "5",
                            "diagnostic": _owner._diag(
                                _owner.codec.ReasonCode.CONFLICT,
                                stage=_owner.codec.Stage.CONTENT,
                                entity_id=entity_id,
                                expected={"view": vname, "preserved_test_refs": sorted(live_trefs), "return_stage": "5"},
                                actual={"view": vname, "removed_test_refs": removed_trefs, "return_stage": "5"},
                                resume_ref=_owner.task_resolver.TRIPLET[vname],
                            ),
                        }
                    )


def _check_frozen_acceptance_and_test_refs(_owner, run_baseline, triplet_info, violations, entity_id):
    if isinstance(run_baseline, dict) and isinstance(run_baseline.get("input_set_snapshot"), dict):
        snap = run_baseline["input_set_snapshot"]
        snap_views = (snap.get("task_projection") or {}).get("views") if isinstance(snap.get("task_projection"), dict) else None
        if isinstance(snap_views, dict):
            for vname in ("back", "gameplay"):
                base_row = snap_views.get(vname)
                live_row = triplet_info.get(f"{vname}_task")
                if isinstance(base_row, dict) and isinstance(live_row, dict):
                    base_acc = [str(x).strip() for x in (base_row.get("acceptance") or []) if str(x).strip()]
                    curr_acc = [str(x).strip() for x in (live_row.get("acceptance") or []) if str(x).strip()]
                    base_refs = set(_owner._extract_refs_from_acceptance(base_acc))
                    curr_refs = set(_owner._extract_refs_from_acceptance(curr_acc))
                    base_trefs = {_owner._norm_rel(str(x)) for x in (base_row.get("test_refs") or []) if str(x).strip()}
                    curr_trefs = {_owner._norm_rel(str(x)) for x in (live_row.get("test_refs") or []) if str(x).strip()}
                    missing_acc = [item for item in base_acc if item not in curr_acc]
                    missing_refs = sorted(base_refs - curr_refs)
                    removed_trefs = sorted(base_trefs - curr_trefs)
                    if len(curr_acc) < len(base_acc) or missing_acc or missing_refs or removed_trefs:
                        violations.append(
                            {
                                "kind": "acceptance_weakened_against_baseline",
                                "owning_stage": "5",
                                "diagnostic": _owner._diag(
                                    _owner.codec.ReasonCode.CONFLICT,
                                    stage=_owner.codec.Stage.BUNDLE,
                                    entity_id=entity_id,
                                    expected={
                                        "view": vname,
                                        "baseline_acceptance_count": len(base_acc),
                                        "baseline_refs": sorted(base_refs),
                                        "baseline_test_refs": sorted(base_trefs),
                                        "return_stage": "5",
                                    },
                                    actual={
                                        "view": vname,
                                        "live_acceptance_count": len(curr_acc),
                                        "missing_acceptance": missing_acc,
                                        "missing_refs": missing_refs,
                                        "removed_test_refs": removed_trefs,
                                        "return_stage": "5",
                                    },
                                    resume_ref=_owner.task_resolver.TRIPLET[vname],
                                ),
                            }
                        )
