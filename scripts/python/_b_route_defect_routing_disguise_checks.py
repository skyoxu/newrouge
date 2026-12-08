"""Defect routing disguise checks."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_defect_routing_disguise_acceptance as _disguise_acceptance
import _b_route_defect_routing_disguise_preserved_tests as _disguise_preserved_tests


def _check_disguised_nonflow_labels(_owner, root_path, tid, triplet_info, di, violations, entity_id):
    na_labels = list(_owner.ch6_gate._detect_task_na_labels(root_path, tid))
    for view_key in ("master_task", "back_task", "gameplay_task"):
        row = triplet_info.get(view_key)
        if not isinstance(row, dict):
            continue
        blob = _owner.json.dumps(row, ensure_ascii=False)
        for m in _owner._NA_LABEL_RE.finditer(blob):
            na_labels.append(m.group(0))
    prop_edits = di.get("proposed_task_edits") if isinstance(di.get("proposed_task_edits"), dict) else {}
    if prop_edits:
        if prop_edits.get("mvg_applicable") is False or prop_edits.get("flow_applicable") is False:
            na_labels.append("proposed_mvg_or_flow_applicable=false")
        prop_blob = _owner.json.dumps(prop_edits, ensure_ascii=False)
        for m in _owner._NA_LABEL_RE.finditer(prop_blob):
            na_labels.append(m.group(0))
    if na_labels:
        violations.append(
            {
                "kind": "free_text_na_exemption",
                "owning_stage": "5",
                "diagnostic": _owner._diag(
                    _owner.codec.ReasonCode.SEMANTIC_ERROR,
                    stage=_owner.codec.Stage.CONTENT,
                    entity_id=entity_id,
                    expected={"free_text_na_or_exemption_labels": [], "return_stage": "5"},
                    actual={"detected_labels": sorted(set(na_labels)), "return_stage": "5"},
                    resume_ref=_owner.task_resolver.TRIPLET["back"],
                ),
            }
        )
    return prop_edits


def _check_governed_done_status(
    _owner, triplet_info, prop_edits, di, durable_signals, latest_run_status, violations,
    entity_id,
):
    master_status = str((triplet_info.get("master_task") or {}).get("status") or "").strip().lower()
    proposed_status = str(prop_edits.get("status") or "").strip().lower()
    local_verif = di.get("local_verification") if isinstance(di.get("local_verification"), dict) else {}
    local_status = str(local_verif.get("status") or "").strip().lower()
    is_failing_or_blocked = bool(
        latest_run_status in {"fail", "stopped", "blocked", "indeterminate"}
        or local_status in {"failed", "fail", "blocked"}
        or durable_signals.get("has_active_stop_loss")
        or (int(durable_signals.get("consecutive_failures") or 0) > 0 and local_status != "passed")
    )
    if (proposed_status == "done" and is_failing_or_blocked) or (
        di.get("flip_status_to_done") is True and is_failing_or_blocked
    ) or (master_status == "done" and local_status in {"failed", "fail", "blocked"}):
        violations.append(
            {
                "kind": "illegal_status_done_flip",
                "owning_stage": "3C",
                "diagnostic": _owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    stage=_owner.codec.Stage.CONTENT,
                    entity_id=entity_id,
                    expected={"status_flip_to_done_while_failing": False, "return_stage": "3C"},
                    actual={
                        "master_status": master_status,
                        "proposed_status": proposed_status or ("done" if di.get("flip_status_to_done") else None),
                        "latest_run_status": latest_run_status,
                        "local_status": local_status,
                        "return_stage": "3C",
                    },
                    resume_ref=_owner.task_resolver.TRIPLET["master"],
                ),
            }
        )


def _check_proposed_mvg_nonweakening(_owner, root_path, di, obligations, violations, entity_id):
    proposed_manifest = di.get("proposed_manifest")
    if isinstance(proposed_manifest, dict):
        manifest_docs = obligations.get("manifest_docs") or {}
        target_mp = _owner._norm_rel(str(di.get("manifest_path") or ""))
        base_mp = target_mp if target_mp in manifest_docs else (next(iter(manifest_docs.keys()), None))
        if base_mp and isinstance(manifest_docs.get(base_mp), dict):
            base_doc = manifest_docs[base_mp]
            weakening_reasons = _owner._check_manifest_weakening(base_doc, proposed_manifest)
            if weakening_reasons:
                violations.append(
                    {
                        "kind": "mvg_manifest_weakened",
                        "owning_stage": "5",
                        "diagnostic": _owner._diag(
                            _owner.codec.ReasonCode.CONFLICT,
                            stage=_owner.codec.Stage.CONTENT,
                            entity_id=entity_id,
                            expected={"mvg_baseline_weakened": False, "manifest_path": base_mp, "return_stage": "5"},
                            actual={"weakening_reasons": weakening_reasons, "manifest_path": base_mp, "return_stage": "5"},
                            resume_ref=base_mp,
                        ),
                    }
                )

    proposed_delta = di.get("proposed_manifest_delta")
    if isinstance(proposed_delta, dict):
        manifest_docs = obligations.get("manifest_docs") or {}
        target_mp = _owner._norm_rel(str(di.get("manifest_path") or ""))
        base_mp = target_mp if target_mp in manifest_docs else (next(iter(manifest_docs.keys()), None))
        if base_mp and isinstance(manifest_docs.get(base_mp), dict):
            try:
                _owner.mvg_update.apply_delta(manifest_docs[base_mp], proposed_delta, root=root_path, validate_final=False)
            except Exception as exc:
                violations.append(
                    {
                        "kind": "mvg_manifest_weakened",
                        "owning_stage": "5",
                        "diagnostic": _owner._diag(
                            _owner.codec.ReasonCode.CONFLICT,
                            stage=_owner.codec.Stage.CONTENT,
                            entity_id=entity_id,
                            expected={"valid_non_weakening_mvg_delta": True, "manifest_path": base_mp, "return_stage": "5"},
                            actual={"error": str(exc), "manifest_path": base_mp, "return_stage": "5"},
                            resume_ref=base_mp,
                        ),
                    }
                )


def _detect_disguise_violations(
    _owner, root_path: Path, tid: int, *, triplet_info: dict[str, Any],
    obligations: dict[str, Any], defect_input: dict[str, Any] | None,
    run_baseline: dict[str, Any] | None, durable_signals: dict[str, Any], latest_run_status: str,
) -> list[dict[str, Any]]:
    """Run hard anti-disguise checks against weakening acceptance, N/A labels, illegal done flips, and test deletion/skips."""
    entity_id = str(tid)
    violations: list[dict[str, Any]] = []
    di = defect_input if isinstance(defect_input, dict) else {}

    # 1. Free-text N/A / mvg_applicable=false / flow_applicable=false labels in live triplet or proposed edits.
    prop_edits = _check_disguised_nonflow_labels(_owner, root_path, tid, triplet_info, di, violations, entity_id)

    # 2. Weakening or deleting Acceptance items / Refs: / test_refs across BOTH back and gameplay views.
    _disguise_acceptance._check_edited_acceptance_and_test_refs(_owner, prop_edits, triplet_info, violations, entity_id)

    # 2b. Check BOTH live views against frozen run baseline task projection if present.
    _disguise_acceptance._check_frozen_acceptance_and_test_refs(_owner, run_baseline, triplet_info, violations, entity_id)

    # 3. Illegal status flip to "done" while failing / blocked.
    _check_governed_done_status(_owner,
        triplet_info, prop_edits, di, durable_signals, latest_run_status, violations, entity_id,
    )

    # 4. Deleted bound implemented test files, skip/ignore attributes, or gutted empty test files.
    _disguise_preserved_tests._check_live_bound_test_integrity(_owner, root_path, di, obligations, violations, entity_id)

    # Also scan proposed_test_edits for skip/ignore attributes or gutted content.
    _disguise_preserved_tests._check_proposed_bound_test_integrity(_owner, root_path, di, violations, entity_id)

    # 5. Unreviewed weakening of cumulative MVG manifest via _weakens_baseline.
    _check_proposed_mvg_nonweakening(_owner, root_path, di, obligations, violations, entity_id)

    return violations
