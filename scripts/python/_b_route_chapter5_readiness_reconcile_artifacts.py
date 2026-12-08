"""Freeze Chapter 5 evidence and render or publish the paired documents."""

from __future__ import annotations

from types import SimpleNamespace


def _freeze_reconciliation(m, origin, revalidated, findings, audit_summary, entity_id, started, allow_concerns):
    readiness_verdict = (
        "BLOCKED"
        if findings.blocking_findings
        else ("CONCERNS" if findings.concern_findings else "READY")
    )
    closure_allowed = readiness_verdict == "READY" or (
        readiness_verdict == "CONCERNS" and allow_concerns
    )
    final_return_stage = None if closure_allowed else (m._earliest_stage(findings.return_stages) or "5")

    plan_refs = m.deepcopy(origin["plan_refs"])
    binding_refs = m.deepcopy(origin["binding_refs"])
    scope_ids = list(revalidated["scope_ids"])
    input_set_digest = revalidated["input_set_digest"]
    applicable_set_digest = origin["applicable_set_digest"]
    baseline_doc = m._build_minimal_input_set_baseline(revalidated)
    primary_source_revision = (
        audit_summary["source_revisions"][0]
        if audit_summary["source_revisions"]
        else "b-route-source-revision"
    )
    cache_key = {
        "route": "B",
        "task_id": entity_id,
        "input_set_digest": input_set_digest,
        "applicable_set_digest": applicable_set_digest,
        "source_revisions": audit_summary["source_revisions"],
    }
    snapshot_id = "B3A-" + m._canonical_sha(cache_key)[:20].upper()
    elapsed = round(max(0.0, m.time.monotonic() - started), 6)
    metrics = {
        "active_elapsed_seconds": elapsed,
        "model_invocation_count": 0,
        "source_audit_reused": bool(audit_summary["reused"]),
        "reused_3a_proof_count": int(audit_summary["reused_3a_proof_count"]),
        "return_stage": final_return_stage,
    }
    now_utc = m.dt.datetime.now(m.dt.timezone.utc).isoformat()
    return SimpleNamespace(
        readiness_verdict=readiness_verdict, closure_allowed=closure_allowed, final_return_stage=final_return_stage,
        allow_concerns=allow_concerns, plan_refs=plan_refs, binding_refs=binding_refs, scope_ids=scope_ids,
        input_set_digest=input_set_digest, applicable_set_digest=applicable_set_digest, baseline_doc=baseline_doc,
        primary_source_revision=primary_source_revision, cache_key=cache_key, snapshot_id=snapshot_id,
        metrics=metrics, now_utc=now_utc,
    )


def _reconciliation_document(m, frozen, revalidated, findings, analysis, audit_summary, entity_id, reverification, recorded_debt_ids):
    return {
        "schema_version": m.RECONCILIATION_SCHEMA,
        "b_route_schema_version": m.B_ROUTE_SCHEMA,
        "route": "B",
        "generated_at_utc": frozen.now_utc,
        "task_id": entity_id,
        "source_revision": frozen.primary_source_revision,
        "extraction_b_snapshot_id": frozen.snapshot_id,
        "cache_key": frozen.cache_key,
        "global_audit_completed": True,
        "input_set_digest": frozen.input_set_digest,
        "applicable_set_digest": frozen.applicable_set_digest,
        "scope_ids": frozen.scope_ids,
        "plan_refs": frozen.plan_refs,
        "binding_refs": frozen.binding_refs,
        "input_set_baseline": frozen.baseline_doc,
        "input_fingerprint": frozen.input_set_digest,
        "source_audit_reuse": audit_summary,
        "authority_scope": analysis.authority_scope,
        "authority_scope_errors": analysis.authority_scope_errors,
        "authority_reconciliation": analysis.authority_reconciliation,
        "decision_referenced_file_digests": {
            k: analysis.decision_referenced_file_digests[k]
            for k in sorted(analysis.decision_referenced_file_digests)
        },
        "findings": findings.all_findings,
        "dependency_corrections": analysis.dependency_corrections,
        "final_dependencies": [str(d) for d in analysis.direct_deps],
        "dependency_eligibility": m.deepcopy(revalidated["dependency_eligibility"]),
        "overlap_reviews": analysis.overlap_reviews,
        "acceptance_coverage": analysis.acceptance_coverage,
        "planned_summary": {
            "planned_objects": analysis.planned_objects,
            "planned_tests": analysis.planned_tests,
            "implementation_verified": False,
            "runtime_verified": False,
        },
        "role_handoff_summary": {
            "roles": sorted(analysis.task_roles),
            "handoff_count": analysis.handoff_count,
            "self_lock_detected": analysis.self_lock_detected,
            "unowned_handoffs": analysis.unowned_handoffs,
        },
        "reverification": reverification,
        "requires_chapter6_reverification": bool(reverification["requires_chapter6_reverification"]),
        "old_done_covers_new_obligations": False,
        "technical_debt": {
            "register_path": m.TECHNICAL_DEBT_PATH,
            "recorded_finding_ids": recorded_debt_ids,
            "deferred_severities": sorted({str(c.get("priority", "P2")) for c in findings.concern_findings}),
        },
        "readiness_verdict": frozen.readiness_verdict,
        "closure_allowed": frozen.closure_allowed,
        "allow_concerns": frozen.allow_concerns,
        "return_stage": frozen.final_return_stage,
        "metrics": frozen.metrics,
        "diagnostics": findings.diagnostics,
        "topology_edges": analysis.topology_edges,
        "summary": {
            "missing": sum(1 for r in findings.all_findings if r.get("status") in {"missing_in_ch3", "missing_acceptance"}),
            "partial": sum(1 for r in findings.all_findings if r.get("status") in {"partial", "partial_acceptance"}),
            "invented": sum(1 for r in findings.all_findings if r.get("status") in {"invented_in_ch3", "unsupported_task_claim"}),
            "conflicts": sum(1 for r in findings.all_findings if r.get("status") == "conflict_with_adr"),
            "orphan_delivery_semantic": sum(1 for r in findings.all_findings if r.get("status") == "orphan_delivery_semantic"),
            "orphan_acceptance": sum(1 for r in findings.all_findings if r.get("status") == "orphan_acceptance"),
            "blocking_count": len(findings.blocking_findings),
            "concern_count": len(findings.concern_findings),
        },
        **m.INVARIANT_FLAGS,
    }


def _readiness_document(m, frozen, findings, audit_summary, entity_id, reverification, reconciliation_doc, reconciliation_sha, paths):
    return {
        "schema_version": m.READINESS_SCHEMA,
        "b_route_schema_version": m.B_ROUTE_SCHEMA,
        "route": "B",
        "generated_at_utc": frozen.now_utc,
        "task_id": entity_id,
        "source_revision": frozen.primary_source_revision,
        "extraction_b_snapshot_id": frozen.snapshot_id,
        "cache_key": frozen.cache_key,
        "reconciliation_sha256": reconciliation_sha,
        "reconciliation_path": paths.out_rel,
        "input_fingerprint": frozen.input_set_digest,
        "input_set_digest": frozen.input_set_digest,
        "applicable_set_digest": frozen.applicable_set_digest,
        "scope_ids": frozen.scope_ids,
        "plan_refs": frozen.plan_refs,
        "binding_refs": frozen.binding_refs,
        "readiness": frozen.readiness_verdict,
        "closure_allowed": frozen.closure_allowed,
        "allow_concerns": frozen.allow_concerns,
        "requires_chapter6_reverification": bool(reverification["requires_chapter6_reverification"]),
        "old_done_covers_new_obligations": False,
        "source_audit_reuse": audit_summary,
        "planned_summary": m.deepcopy(reconciliation_doc["planned_summary"]),
        "role_handoff_summary": m.deepcopy(reconciliation_doc["role_handoff_summary"]),
        "technical_debt": m.deepcopy(reconciliation_doc["technical_debt"]),
        "blocking_findings": findings.blocking_findings,
        "concerns": findings.concern_findings,
        "return_stage": frozen.final_return_stage,
        "metrics": frozen.metrics,
        "diagnostics": findings.diagnostics,
        **m.INVARIANT_FLAGS,
    }


def _write_reconciliation_artifacts(m, root_path, paths, reconciliation_doc, readiness_doc):
    written_rec_rel: str | None = None
    written_rdy_rel: str | None = None
    if paths.write_artifacts:
        m._write_json_atomic(paths.out_file, reconciliation_doc)
        m._write_json_atomic(paths.readiness_file, readiness_doc)
        written_rec_rel = paths.out_rel
        written_rdy_rel = paths.rdy_rel
        if paths.write_latest and paths.out_path is None and paths.readiness_path is None:
            m._write_json_atomic(root_path / m.DEFAULT_RECONCILIATION_DIR / "latest.json", reconciliation_doc)
            m._write_json_atomic(root_path / m.DEFAULT_READINESS_DIR / "latest.json", readiness_doc)
    return written_rec_rel, written_rdy_rel


def _reconciliation_result(
    m,
    frozen, findings, audit_summary, validated_tid, validated_op, reverification, reconciliation_doc,
    readiness_doc, reconciliation_sha, written_rec_rel, written_rdy_rel,
):
    return {
        "schema_version": m.B_ROUTE_SCHEMA,
        "ok": frozen.closure_allowed,
        "status": "ok" if frozen.closure_allowed else "blocked",
        "route": "B",
        "task_id": validated_tid,
        "operation": validated_op,
        "readiness": frozen.readiness_verdict,
        "closure_allowed": frozen.closure_allowed,
        "allow_concerns": frozen.allow_concerns,
        "requires_chapter6_reverification": bool(reverification["requires_chapter6_reverification"]),
        "old_done_covers_new_obligations": False,
        "input_set_digest": frozen.input_set_digest,
        "applicable_set_digest": frozen.applicable_set_digest,
        "scope_ids": frozen.scope_ids,
        "plan_refs": frozen.plan_refs,
        "binding_refs": frozen.binding_refs,
        "reconciliation_sha256": reconciliation_sha,
        "source_audit_reuse": audit_summary,
        "planned_summary": reconciliation_doc["planned_summary"],
        "role_handoff_summary": reconciliation_doc["role_handoff_summary"],
        "technical_debt": reconciliation_doc["technical_debt"],
        "blocking_count": len(findings.blocking_findings),
        "concern_count": len(findings.concern_findings),
        "return_stage": frozen.final_return_stage,
        "metrics": frozen.metrics,
        "reconciliation_path": written_rec_rel,
        "readiness_path": written_rdy_rel,
        "diagnostics": findings.diagnostics,
        "reconciliation_doc": reconciliation_doc,
        "readiness_doc": readiness_doc,
        **m.INVARIANT_FLAGS,
    }
