"""Check continued evidence identities and report current readiness."""

from __future__ import annotations


def _verify_decision_artifact_digests(m, root_path, reconciliation, fail_verify):
    dec_digests = reconciliation.get("decision_referenced_file_digests")
    if dec_digests is not None:
        if type(dec_digests) is not dict:
            return fail_verify(
                "chapter5_decision_referenced_digests_invalid",
                code=m.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                rstage="5",
            )
        for rel_path_raw, meta in sorted(dec_digests.items()):
            if type(rel_path_raw) is not str or type(meta) is not dict or type(meta.get("raw_digest")) is not str:
                return fail_verify(
                    "chapter5_decision_referenced_digests_invalid",
                    code=m.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                    rstage="5",
                )
            rstage_meta = str(meta.get("return_stage") or "")
            low_p = rel_path_raw.replace("\\", "/").casefold()
            if low_p.startswith(("game.core/contracts/", "docs/adr/", "docs/architecture/overlays/")):
                file_rstage = "4"
            elif rstage_meta in m.STAGE_RANK:
                file_rstage = rstage_meta
            else:
                file_rstage = "5"
            try:
                norm_p = m.preflight.path(rel_path_raw.replace("\\", "/"))
                target_f = m.inventory.safe_input(root_path, norm_p, allow_logs=norm_p.startswith("logs/"))
            except (m.codec.CodecError, ValueError, OSError):
                return fail_verify(
                    "chapter5_decision_referenced_file_unsafe",
                    code=m.codec.ReasonCode.UNSAFE_PATH,
                    rstage=file_rstage,
                    resume_ref=rel_path_raw,
                )
            if not target_f.is_file():
                return fail_verify(
                    "chapter5_decision_referenced_file_missing",
                    code=m.codec.ReasonCode.INPUT_STALE,
                    rstage=file_rstage,
                    expected={"path": norm_p, "raw_digest": meta["raw_digest"], "return_stage": file_rstage},
                    actual={"path": norm_p, "exists": False, "return_stage": file_rstage},
                    resume_ref=norm_p,
                )
            live_dg = m.codec.raw_digest(target_f.read_bytes())
            if live_dg != meta["raw_digest"]:
                return fail_verify(
                    "chapter5_decision_referenced_file_stale",
                    code=m.codec.ReasonCode.INPUT_STALE,
                    rstage=file_rstage,
                    expected={"path": norm_p, "raw_digest": meta["raw_digest"], "return_stage": file_rstage},
                    actual={"path": norm_p, "raw_digest": live_dg, "return_stage": file_rstage},
                    resume_ref=norm_p,
                )
    return None


def _verify_live_readiness_evidence(
    m,
    root_path, task_id, origin, reconciliation, readiness, entity_id, fail_verify, diagnostics,
):
    try:
        (
            loaded_plans,
            loaded_bindings,
            sealed_digests,
            _views,
            master_tasks,
            _back_by_tid,
            _gameplay_by_tid,
        ) = m._load_plan_and_binding_bundle(root_path, origin)
        for pid, (bref, _braw, bdoc, _mapping) in sorted(loaded_bindings.items()):
            bstage = str(bdoc.get("stage") or "")
            if bstage != "5":
                rstage = "4" if bstage == "3C" else "5"
                return None, None, fail_verify(
                    f"chapter5_binding_not_stage5:{pid}:{bstage}",
                    code=m.codec.ReasonCode.SEMANTIC_ERROR,
                    rstage=rstage,
                    resume_ref=bref["path"],
                )
        prior_audit_refs = list((reconciliation.get("source_audit_reuse") or {}).get("verified_full_audit_refs") or [])
        audit_summary = m.verify_3a_source_proofs(
            root_path,
            loaded_plans=loaded_plans,
            sealed_digests=sealed_digests,
            explicit_audit_refs=prior_audit_refs,
            require_full_audit_proof=bool(prior_audit_refs),
            entity_id=entity_id,
        )
        bound_manifests = m._load_bound_manifests(root_path, loaded_bindings, entity_id=entity_id)
        live_reverification = m._compute_live_reverification(
            task_id,
            master_tasks=master_tasks,
            loaded_plans=loaded_plans,
            loaded_bindings=loaded_bindings,
            manifests=bound_manifests,
        )
    except m.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        diagnostics.append(d)
        return None, None, fail_verify(
            f"chapter5_live_verification_failed:{err.diagnostic.reason_code.value}",
            code=err.diagnostic.reason_code,
            rstage=m._extract_return_stage_from_diag(d),
            resume_ref=d.get("resume_ref"),
        )

    if live_reverification["requires_chapter6_reverification"] and readiness.get("old_done_covers_new_obligations") is True:
        return None, None, fail_verify(
            "chapter5_old_done_cannot_cover_new_obligations",
            code=m.codec.ReasonCode.SEMANTIC_ERROR,
            rstage="5",
        )
    return audit_summary, live_reverification, None


def _verified_readiness_report(
    m,
    task_id, operation, started, readiness, verdict, expected_rec_sha, audit_summary, live_reverification,
    live_iset, origin,
):
    frozen_digest = live_iset["input_set_digest"]
    elapsed = round(max(0.0, m.time.monotonic() - started), 6)
    enriched_readiness = m.deepcopy(readiness)
    enriched_readiness["requires_chapter6_reverification"] = bool(
        live_reverification["requires_chapter6_reverification"]
    )
    enriched_readiness["old_done_covers_new_obligations"] = False
    enriched_readiness["runtime_verified"] = False
    enriched_readiness["default_b_enabled"] = False

    return {
        "schema_version": m.B_ROUTE_SCHEMA,
        "ok": True,
        "status": "ok",
        "fresh": True,
        "reason": "ready",
        "route": "B",
        "task_id": task_id,
        "operation": operation,
        "readiness": verdict,
        "closure_allowed": True,
        "allow_concerns": bool(readiness.get("allow_concerns")),
        "requires_chapter6_reverification": bool(live_reverification["requires_chapter6_reverification"]),
        "old_done_covers_new_obligations": False,
        "reverification": live_reverification,
        "input_set_digest": frozen_digest,
        "applicable_set_digest": origin["applicable_set_digest"],
        "scope_ids": list(live_iset["scope_ids"]),
        "plan_refs": m.deepcopy(origin["plan_refs"]),
        "binding_refs": m.deepcopy(origin["binding_refs"]),
        "reconciliation_sha256": expected_rec_sha,
        "source_audit_reuse": audit_summary,
        "invalidated_items": [],
        "return_stage": None,
        "metrics": {
            "active_elapsed_seconds": elapsed,
            "model_invocation_count": 0,
            "source_audit_reused": bool(audit_summary["reused"]),
            "reused_3a_proof_count": int(audit_summary["reused_3a_proof_count"]),
            "return_stage": None,
        },
        "diagnostics": [],
        "readiness_doc": enriched_readiness,
        **m.INVARIANT_FLAGS,
    }
