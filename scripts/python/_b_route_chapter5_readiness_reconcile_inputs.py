"""Resolve reconciliation inputs and hold the verified Stage 5 scope for evaluation."""

from __future__ import annotations

from typing import Any
from pathlib import Path
from types import SimpleNamespace
import _b_route_chapter5_readiness_reconcile_acceptance as _reconcile_acceptance
import _b_route_chapter5_readiness_reconcile_artifacts as _reconcile_artifacts
import _b_route_chapter5_readiness_reconcile_authority as _reconcile_authority
import _b_route_chapter5_readiness_reconcile_dependencies as _reconcile_dependencies
import _b_route_chapter5_readiness_reconcile_findings as _reconcile_findings
import _b_route_chapter5_readiness_reconcile_manifests as _reconcile_manifests
import _b_route_chapter5_readiness_reconcile_plans as _reconcile_plans


def _prepare_reconciliation_files(
    m,
    root_path: Path, validated_tid: int, entity_id: str, decisions: dict[str, Any] | str | Path,
    out_path: Path | str | None, readiness_path: Path | str | None,
) -> tuple[dict[str, Any], Path, str, Path, str]:
    if type(decisions) is dict:
        decisions_doc = m.deepcopy(decisions)
    else:
        d_rel = m.preflight.path(str(decisions).replace("\\", "/"))
        d_file = root_path / d_rel
        if not d_file.is_file():
            m._fail(
                m.codec.ReasonCode.FILE_NOT_FOUND,
                stage=m.codec.Stage.PATH,
                entity_id=entity_id,
                expected={"decisions_file": d_rel, "return_stage": "5"},
                actual={"exists": False, "return_stage": "5"},
                resume_ref=d_rel,
            )
        decisions_doc = m.codec.strict_json_loads(d_file.read_bytes())
    if type(decisions_doc) is not dict:
        m._fail(
            m.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            stage=m.codec.Stage.SCHEMA,
            entity_id=entity_id,
            expected={"decisions": "JSON object", "return_stage": "5"},
            actual={"type": type(decisions_doc).__name__, "return_stage": "5"},
        )

    if out_path is not None:
        out_file, out_rel = m._validate_log_path(root_path, out_path, require_logs=True)
    else:
        out_file, out_rel = m._validate_log_path(
            root_path, (m.DEFAULT_RECONCILIATION_DIR / f"task-{validated_tid}.json").as_posix(), require_logs=True
        )
    if readiness_path is not None:
        readiness_file, rdy_rel = m._validate_log_path(root_path, readiness_path, require_logs=True)
    else:
        readiness_file, rdy_rel = m._validate_log_path(
            root_path, (m.DEFAULT_READINESS_DIR / f"task-{validated_tid}.json").as_posix(), require_logs=True
        )
    return decisions_doc, out_file, out_rel, readiness_file, rdy_rel


def _initial_reconciliation_origin(
    m,
    origin: dict[str, Any], validated_tid: int, validated_op: str | None, entity_id: str, started: float,
) -> dict[str, Any] | None:
    if not origin["ok"] or not origin["stable"] or origin["route"] != "B":
        diags = list(origin.get("diagnostics") or [])
        if not diags:
            diags.append(
                m._diag(
                    m.codec.ReasonCode.CONFLICT,
                    stage=m.codec.Stage.BUNDLE,
                    entity_id=entity_id,
                    expected={"route": "B", "return_stage": "3C"},
                    actual={"route": origin.get("route"), "return_stage": "3C"},
                    resume_ref=m.task_resolver.ORIGINS_PATH,
                )
            )
        rstage = m._earliest_stage([m._extract_return_stage_from_diag(d) for d in diags]) or "3C"
        return m._blocked_response(
            task_id=validated_tid,
            operation=validated_op,
            diagnostics=diags,
            return_stage=rstage,
            started=started,
            route=str(origin.get("route") or "blocked"),
        )
    return None


def _verified_reconciliation_origin(m, handle, root_path, validated_tid, validated_op, entity_id):
    if handle.uses_global_writer_lock:
        m._fail(
            m.codec.ReasonCode.CONFLICT,
            stage=m.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected={"uses_global_writer_lock": False, "return_stage": "5"},
            actual={"uses_global_writer_lock": True, "return_stage": "5"},
        )
    snap = handle.snapshot
    if snap.get("uses_candidate_binding") is True:
        m._fail(
            m.codec.ReasonCode.UNPUBLISHED,
            stage=m.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected={"committed_bindings_only": True, "return_stage": "5"},
            actual={"uses_candidate_binding": True, "return_stage": "5"},
        )

    # Re-verify Task origin INSIDE the guarded_input_set lease to eliminate TOCTOU drift.
    origin = m.task_resolver.resolve_task_origin(root_path, validated_tid, operation=validated_op)
    if (
        not origin["ok"]
        or not origin["stable"]
        or origin["route"] != "B"
        or origin.get("applicable_set_digest") != snap.get("applicable_set_digest")
    ):
        m._fail(
            m.codec.ReasonCode.INPUT_STALE,
            stage=m.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected={
                "route": "B",
                "applicable_set_digest": snap.get("applicable_set_digest"),
                "return_stage": "3C",
            },
            actual={
                "route": origin.get("route"),
                "applicable_set_digest": origin.get("applicable_set_digest"),
                "return_stage": "3C",
            },
            resume_ref=m.task_resolver.ORIGINS_PATH,
        )
    return origin


def _stage5_binding_block(
    m,
    loaded_bindings: dict[str, Any], validated_tid: int, validated_op: str | None,
    entity_id: str, started: float,
) -> dict[str, Any] | None:
    # 3. Every applicable binding MUST be committed stage="5"; otherwise block with return_stage 4 or 5.
    stage_diags: list[dict[str, Any]] = []
    stage_returns: list[str] = []
    for pid in sorted(loaded_bindings):
        bref, _braw, bdoc, _mapping = loaded_bindings[pid]
        bstage = str(bdoc.get("stage") or "")
        if bstage != "5":
            rstage = "4" if bstage == "3C" else "5"
            stage_returns.append(rstage)
            stage_diags.append(
                m._diag(
                    m.codec.ReasonCode.SEMANTIC_ERROR,
                    stage=m.codec.Stage.BUNDLE,
                    entity_id=entity_id,
                    expected={"binding_stage": "5", "plan_id": pid, "return_stage": rstage},
                    actual={"binding_stage": bstage, "plan_id": pid, "return_stage": rstage},
                    resume_ref=bref["path"],
                )
            )
    if stage_diags:
        return m._blocked_response(
            task_id=validated_tid,
            operation=validated_op,
            diagnostics=stage_diags,
            return_stage=m._earliest_stage(stage_returns) or "5",
            started=started,
            route="B",
        )
    return None


def _reconcile_leased_for_task(
    m,
    handle, root_path, validated_tid, validated_op, entity_id, started, decisions_doc,
    audit_refs, require_full_audit_proof, record_technical_debt, paths,
):
    origin = _verified_reconciliation_origin(m, handle, root_path, validated_tid, validated_op, entity_id)
    (
        loaded_plans, loaded_bindings, sealed_digests, views, master_tasks, back_by_tid, gameplay_by_tid,
    ) = m._load_plan_and_binding_bundle(root_path, origin)
    stage_block = _stage5_binding_block(m, loaded_bindings, validated_tid, validated_op, entity_id, started)
    if stage_block is not None:
        return stage_block
    audit_summary = m.verify_3a_source_proofs(
        root_path, loaded_plans=loaded_plans, sealed_digests=sealed_digests, explicit_audit_refs=audit_refs,
        require_full_audit_proof=require_full_audit_proof, entity_id=entity_id,
    )
    bound_manifests = m._load_bound_manifests(root_path, loaded_bindings, entity_id=entity_id)
    master_row = master_tasks[validated_tid]
    view_rows = [*back_by_tid.get(validated_tid, []), *gameplay_by_tid.get(validated_tid, [])]
    findings = _reconcile_findings._reconciliation_findings(m, entity_id)
    add_blocking = findings.add_blocking
    add_concern = findings.add_concern
    _reconcile_findings._check_reconciliation_quality_floor(m, decisions_doc, add_blocking)
    state, contract_sources = _reconcile_plans._analyze_plan_scope(m,
        root_path, validated_tid, loaded_plans, loaded_bindings, master_tasks, bound_manifests, add_blocking,
    )
    _reconcile_manifests._check_task_requirement_scope(m, state, origin, validated_tid, add_blocking)
    _reconcile_manifests._inspect_bound_manifests(m,
        state, root_path, loaded_bindings, bound_manifests, validated_tid, master_tasks, contract_sources, add_blocking,
    )
    authority_scope, authority_errors, authority_review = _reconcile_authority._reconcile_authority_decisions(m,
        root_path, validated_tid, master_row, view_rows, loaded_bindings, decisions_doc, state, add_blocking,
    )
    coverage, edges, overlap_candidates, file_digests = _reconcile_acceptance._reconcile_acceptance(m,
        root_path, view_rows, loaded_plans, validated_tid, entity_id, decisions_doc, authority_scope, state, add_blocking,
    )
    direct_deps, corrections = _reconcile_dependencies._reconcile_dependencies(m,
        validated_tid, master_tasks, back_by_tid, gameplay_by_tid, views, state, decisions_doc, add_blocking,
    )
    overlap = _reconcile_dependencies._reconcile_overlap(m, decisions_doc, overlap_candidates, add_blocking, add_concern)
    _reconcile_findings._apply_explicit_review_findings(m, decisions_doc, entity_id, add_blocking, add_concern)
    analysis = SimpleNamespace(
        authority_scope=authority_scope, authority_scope_errors=authority_errors, authority_reconciliation=authority_review,
        decision_referenced_file_digests=file_digests, dependency_corrections=corrections, direct_deps=direct_deps,
        overlap_reviews=overlap, acceptance_coverage=coverage, topology_edges=edges,
        planned_objects=state.planned_objects, planned_tests=state.planned_tests, task_roles=state.task_roles,
        handoff_count=state.handoff_count, self_lock_detected=state.self_lock_detected, unowned_handoffs=state.unowned_handoffs,
    )
    reverification = m._compute_live_reverification(
        validated_tid, master_tasks=master_tasks, loaded_plans=loaded_plans, loaded_bindings=loaded_bindings,
        manifests=bound_manifests,
    )
    revalidated = handle.revalidate()
    allow_concerns, recorded_debt_ids = _reconcile_findings._record_reconciliation_concerns(m,
        root_path, validated_tid, entity_id, decisions_doc, findings, paths.write_artifacts, record_technical_debt,
    )
    frozen = _reconcile_artifacts._freeze_reconciliation(m, origin, revalidated, findings, audit_summary, entity_id, started, allow_concerns)
    reconciliation_doc = _reconcile_artifacts._reconciliation_document(m,
        frozen, revalidated, findings, analysis, audit_summary, entity_id, reverification, recorded_debt_ids,
    )
    reconciliation_sha = "sha256:" + m._canonical_sha(reconciliation_doc)
    readiness_doc = _reconcile_artifacts._readiness_document(m,
        frozen, findings, audit_summary, entity_id, reverification, reconciliation_doc, reconciliation_sha, paths,
    )
    written_rec_rel, written_rdy_rel = _reconcile_artifacts._write_reconciliation_artifacts(m, root_path, paths, reconciliation_doc, readiness_doc)
    return _reconcile_artifacts._reconciliation_result(m,
        frozen, findings, audit_summary, validated_tid, validated_op, reverification, reconciliation_doc,
        readiness_doc, reconciliation_sha, written_rec_rel, written_rdy_rel,
    )
