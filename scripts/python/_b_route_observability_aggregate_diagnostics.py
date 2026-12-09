"""Observability aggregate diagnostics."""

from __future__ import annotations


def _aggregate_ingest_payload_diagnostics(_owner, self, payload, rel, sha, entity):
    loc = _owner._locator(rel, sha)
    raw_diags = payload.get("diagnostics")
    represented_codes: set[str] = set()
    if isinstance(raw_diags, list):
        for item in raw_diags:
            norm = _owner.normalize_unified_diagnostic(
                item, default_entity=entity or rel, default_resume_ref=rel, original_locator=loc,
            )
            represented_codes.add(norm["reason_code"])
            self.add_diagnostic(norm)
    elif isinstance(raw_diags, dict):
        for key in ("rerun_guard", "llm_retry_stop_loss", "sc_test_retry_stop_loss", "waste_signals"):
            val = raw_diags.get(key)
            if val:
                self.stop_loss[key].append({
                    "entity_id": str(entity or rel),
                    "locator": rel,
                    "detail": val,
                })

    # Preserve coexisting budget & semantic/execution diagnostics even when diagnostics array is non-empty!
    if (payload.get("budget_exhausted") is True
            or payload.get("request_budget_exhausted") is True
            or payload.get("selection_block_reason") == "run_blocked_budget_exhausted"):
        self.add_diagnostic(_owner._make_diag(
            _owner.codec.ReasonCode.BUDGET_EXHAUSTED, _owner.codec.Stage.TARGET, entity or rel,
            "remaining execution request budget",
            {"budget_exhausted": True, "selection_block_reason": payload.get("selection_block_reason")},
            rel, original_locator=loc, explicit_category="budget",
        ))

    if payload.get("execution_fault") or payload.get("runner_fault"):
        fault = payload.get("execution_fault") or payload.get("runner_fault")
        self.add_diagnostic(_owner._make_diag(
            _owner.codec.ReasonCode.DEPENDENCY_UNAVAILABLE, _owner.codec.Stage.TARGET, entity or rel,
            "successful runner execution", fault, rel,
            original_locator=loc, explicit_category="execution_fault",
        ))

    if payload.get("semantic_error") or payload.get("semantic_findings"):
        sem = payload.get("semantic_error") or payload.get("semantic_findings")
        self.add_diagnostic(_owner._make_diag(
            _owner.codec.ReasonCode.SEMANTIC_ERROR, _owner.codec.Stage.CONTENT, entity or rel,
            "zero semantic errors", sem, rel,
            original_locator=loc, explicit_category="semantic",
        ))

    # Top-level non-ok reason_code when not already represented in diagnostics list.
    top_rc = payload.get("reason_code")
    if isinstance(top_rc, str) and top_rc and top_rc not in ("ok", "none"):
        norm_top = _owner.normalize_unified_diagnostic(
            {
                "reason_code": top_rc,
                "stage": payload.get("stage") if payload.get("stage") in _owner._STAGE_VALUES else _owner.codec.Stage.TARGET.value,
                "entity_id": str(entity or rel),
                "expected": "ok",
                "actual": payload.get("reason") or payload.get("status") or top_rc,
                "resume_ref": payload.get("resume_ref") if isinstance(payload.get("resume_ref"), str) else rel,
                "error_type": payload.get("error_type") or payload.get("fault_type"),
            },
            default_entity=entity or rel, default_resume_ref=rel, original_locator=loc,
        )
        if norm_top["reason_code"] not in represented_codes:
            self.add_diagnostic(norm_top)


def _aggregate_record_regression(_owner, self, kind, entity_id, reason_code, detail, rel, sha):
    if kind not in _owner.QUALITY_FLOOR_KINDS:
        return
    key = _owner.codec.canonical_digest({"kind": kind, "entity_id": str(entity_id or rel), "locator": rel, "detail": detail})
    if key in self._seen_regression_keys:
        return
    self._seen_regression_keys.add(key)
    loc = _owner._locator(rel, sha)
    self.quality_regressions.append({
        "kind": kind,
        "entity_id": None if entity_id is None else str(entity_id),
        "reason_code": reason_code.value,
        "detail": detail,
        "original_locator": loc,
    })
    self.add_diagnostic(_owner._make_diag(
        reason_code, _owner.codec.Stage.CONTENT, entity_id or rel,
        f"quality floor satisfied (no {kind})", detail, rel,
        original_locator=loc,
    ))
