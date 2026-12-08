"""Validate persisted readiness without changing authoritative data."""

from __future__ import annotations

import _b_route_chapter5_readiness_fresh_evidence as _fresh_evidence

from pathlib import Path
from typing import Any


def _verify_loaded_b_route_artifacts(
    m,
    root_path: Path,
    *,
    task_id: int,
    reconciliation: dict[str, Any],
    readiness: dict[str, Any],
    operation: str | None,
    lock_mode: str,
    _preverified_origin: dict[str, Any] | None,
    _preverified_live_iset: dict[str, Any] | None,
) -> dict[str, Any]:
    """Core B-route readiness & freshness verifier shared by verify CLI, load_task_readiness, and refresh."""
    started = m.time.monotonic()
    entity_id = str(task_id)
    diagnostics: list[dict[str, Any]] = []
    return_stages: list[str] = []
    invalidated_items: list[dict[str, Any]] = []
    fail_verify = _artifact_failure_reporter(m, task_id, operation, started, diagnostics, return_stages, invalidated_items)

    # 1. Reject legacy capability-apply.pending.json immediately.
    if (root_path / m.task_resolver.CAP_PENDING).is_file():
        return fail_verify(
            "capability_apply_pending_recovery",
            code=m.codec.ReasonCode.PENDING,
            rstage="5",
            resume_ref=m.task_resolver.CAP_PENDING,
        )

    # 2. Story 3.3 origin check MUST pass as route="B".
    origin = (
        _preverified_origin
        if _preverified_origin is not None
        else m.task_resolver.resolve_task_origin(root_path, task_id, operation=operation)
    )
    if not origin["ok"] or not origin["stable"] or origin["route"] != "B":
        diags = list(origin.get("diagnostics") or [])
        if diags:
            diagnostics.extend(diags)
            rstage = m._earliest_stage([m._extract_return_stage_from_diag(d) for d in diags]) or "3C"
        else:
            rstage = "3C"
        return fail_verify(
            f"b_route_origin_not_b:{origin.get('route')}",
            code=m.codec.ReasonCode.CONFLICT,
            rstage=rstage,
            resume_ref=m.task_resolver.ORIGINS_PATH,
        )

    expected_rec_sha, verdict, error = _verify_readiness_shape(m, reconciliation, readiness, entity_id, fail_verify)
    if error is not None:
        return error
    error = _verify_readiness_concerns(m, root_path, task_id, readiness, verdict, fail_verify)
    if error is not None:
        return error
    live_iset, error = _verify_frozen_input_set(m,
        root_path, task_id, operation, lock_mode, origin, reconciliation, readiness,
        _preverified_live_iset, fail_verify, diagnostics,
    )
    if error is not None:
        return error
    error = _fresh_evidence._verify_decision_artifact_digests(m, root_path, reconciliation, fail_verify)
    if error is not None:
        return error
    audit_summary, live_reverification, error = _fresh_evidence._verify_live_readiness_evidence(m,
        root_path, task_id, origin, reconciliation, readiness, entity_id, fail_verify, diagnostics,
    )
    if error is not None:
        return error
    return _fresh_evidence._verified_readiness_report(m,
        task_id, operation, started, readiness, verdict, expected_rec_sha, audit_summary, live_reverification,
        live_iset, origin,
    )


def _artifact_failure_reporter(m, task_id, operation, started, diagnostics, return_stages, invalidated_items):
    entity_id = str(task_id)
    def fail_verify(
        reason: str,
        *,
        code: codec.ReasonCode = m.codec.ReasonCode.SEMANTIC_ERROR,
        rstage: str = "5",
        expected: Any = None,
        actual: Any = None,
        resume_ref: str | None = None,
        inv_items: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        diag = m._diag(
            code,
            stage=m.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected=expected if expected is not None else {"reason": reason, "return_stage": rstage},
            actual=actual if actual is not None else {"reason": reason, "return_stage": rstage},
            resume_ref=resume_ref,
        )
        all_diags = [*diagnostics, diag]
        final_stage = m._earliest_stage([*return_stages, rstage]) or rstage
        return m._blocked_response(
            task_id=task_id,
            operation=operation,
            diagnostics=all_diags,
            return_stage=final_stage,
            started=started,
            route="B",
            extra={
                "fresh": False,
                "reason": reason,
                "invalidated_items": list(inv_items or invalidated_items),
            },
        )
    return fail_verify


def _verify_readiness_shape(m, reconciliation, readiness, entity_id, fail_verify):
    if type(readiness) is not dict or readiness.get("schema_version") != m.READINESS_SCHEMA:
        return None, None, fail_verify("chapter5_readiness_schema_invalid", code=m.codec.ReasonCode.SCHEMA_MISMATCH, rstage="5")
    if type(reconciliation) is not dict or reconciliation.get("schema_version") != m.RECONCILIATION_SCHEMA:
        return None, None, fail_verify("chapter5_reconciliation_missing_or_invalid", code=m.codec.ReasonCode.SCHEMA_MISMATCH, rstage="5")
    if not m._artifact_has_b_route_marker(readiness) or not m._artifact_has_b_route_marker(reconciliation):
        return None, None, fail_verify(
            "b_route_readiness_required_no_legacy_fallback",
            code=m.codec.ReasonCode.SCHEMA_MISMATCH,
            rstage="5",
            expected="B-route Chapter 5 readiness bound to InputSet",
            actual="legacy A-only readiness",
        )
    if str(readiness.get("task_id") or "") != entity_id or str(reconciliation.get("task_id") or "") != entity_id:
        return None, None, fail_verify("chapter5_readiness_task_mismatch", code=m.codec.ReasonCode.MAPPING_MISMATCH, rstage="5")

    # Enforce mandatory non-escalation flags (cannot forge runtime_verified or default_b_enabled).
    if readiness.get("runtime_verified") is not False or reconciliation.get("runtime_verified") is not False:
        return None, None, fail_verify("b_route_runtime_verified_must_be_false", code=m.codec.ReasonCode.SEMANTIC_ERROR, rstage="5")
    if readiness.get("default_b_enabled") is not False or reconciliation.get("default_b_enabled") is not False:
        return None, None, fail_verify("b_route_default_b_enabled_must_be_false", code=m.codec.ReasonCode.SEMANTIC_ERROR, rstage="5")

    # 4. Cryptographic reconciliation_sha256 check (defeats timestamp or field spoofing!).
    expected_rec_sha = "sha256:" + m._canonical_sha(reconciliation)
    if str(readiness.get("reconciliation_sha256") or "") != expected_rec_sha:
        return None, None, fail_verify(
            "chapter5_readiness_reconciliation_stale",
            code=m.codec.ReasonCode.DIGEST_MISMATCH,
            rstage="5",
            expected=expected_rec_sha,
            actual=readiness.get("reconciliation_sha256"),
        )
    if readiness.get("extraction_b_snapshot_id") != reconciliation.get("extraction_b_snapshot_id"):
        return None, None, fail_verify("chapter5_readiness_snapshot_mismatch", code=m.codec.ReasonCode.DIGEST_MISMATCH, rstage="5")
    if readiness.get("cache_key") != reconciliation.get("cache_key"):
        return None, None, fail_verify("chapter5_cache_key_mismatch", code=m.codec.ReasonCode.DIGEST_MISMATCH, rstage="5")

    # Check verdict consistency between readiness and reconciliation (catches readiness.json tampering!).
    if readiness.get("readiness") != reconciliation.get("readiness_verdict"):
        return None, None, fail_verify("chapter5_readiness_verdict_tampered", code=m.codec.ReasonCode.DIGEST_MISMATCH, rstage="5")
    if readiness.get("closure_allowed") != reconciliation.get("closure_allowed"):
        return None, None, fail_verify("chapter5_closure_allowed_tampered", code=m.codec.ReasonCode.DIGEST_MISMATCH, rstage="5")
    if reconciliation.get("global_audit_completed") is not True:
        return None, None, fail_verify("chapter5_global_audit_incomplete", code=m.codec.ReasonCode.SEMANTIC_ERROR, rstage="5")

    summary = reconciliation.get("summary") if type(reconciliation.get("summary")) is dict else {}
    if int(summary.get("blocking_count") or 0) != 0 or readiness.get("blocking_findings"):
        return None, None, fail_verify("chapter5_readiness_blocked", code=m.codec.ReasonCode.SEMANTIC_ERROR, rstage=str(readiness.get("return_stage") or "5"))

    verdict = str(readiness.get("readiness") or "")
    if verdict not in {"READY", "CONCERNS"}:
        return None, None, fail_verify("chapter5_readiness_blocked", code=m.codec.ReasonCode.SEMANTIC_ERROR, rstage=str(readiness.get("return_stage") or "5"))
    if readiness.get("closure_allowed") is not True:
        return None, None, fail_verify("chapter5_concerns_not_allowed", code=m.codec.ReasonCode.SEMANTIC_ERROR, rstage="5")
    return expected_rec_sha, verdict, None


def _verify_readiness_concerns(m, root_path, task_id, readiness, verdict, fail_verify):
    if verdict == "CONCERNS":
        if readiness.get("allow_concerns") is not True:
            return fail_verify("chapter5_concerns_not_policy_allowed", code=m.codec.ReasonCode.SEMANTIC_ERROR, rstage="5")
        concerns = list(readiness.get("concerns") or [])
        for c in concerns:
            sev = str(c.get("priority") or c.get("severity") or "").upper()
            cat = str(c.get("category") or c.get("finding_type") or "").lower()
            if sev in m.P0_P1_SEVERITIES or cat in m.P1_FLOOR_CATEGORIES or sev not in m.DEFERRABLE_SEVERITIES:
                return fail_verify("chapter5_p1_floor_violated", code=m.codec.ReasonCode.SEMANTIC_ERROR, rstage="5")
        all_rec, _rec_ids, missing_ids = m.verify_technical_debt_recorded(root_path, task_id, concerns)
        if not all_rec:
            return fail_verify(
                "chapter5_technical_debt_unrecorded",
                code=m.codec.ReasonCode.SEMANTIC_ERROR,
                rstage="5",
                expected="all deferred P2..P4 findings recorded in docs/technical-debt.md",
                actual={"missing_finding_ids": missing_ids},
                resume_ref=m.TECHNICAL_DEBT_PATH,
            )
    return None


def _verify_frozen_input_set(
    m,
    root_path, task_id, operation, lock_mode, origin, reconciliation, readiness,
    _preverified_live_iset, fail_verify, diagnostics,
):
    frozen_digest = readiness.get("input_set_digest")
    frozen_baseline = reconciliation.get("input_set_baseline")
    if (
        type(frozen_digest) is not str
        or m._DIGEST_RE.fullmatch(frozen_digest) is None
        or frozen_digest != reconciliation.get("input_set_digest")
        or type(frozen_baseline) is not dict
    ):
        return None, fail_verify("chapter5_input_set_binding_invalid", code=m.codec.ReasonCode.SCHEMA_VALIDATION_FAILED, rstage="5")

    try:
        if lock_mode == "scope":
            with m.input_set.guarded_input_set(
                root_path, task_id, operation=operation, baseline=frozen_baseline
            ) as handle:
                live_iset = handle.revalidate()
        elif (
            type(_preverified_live_iset) is dict
            and _preverified_live_iset.get("ok") is True
            and _preverified_live_iset.get("task_id") == task_id
        ):
            live_iset = m.input_set._apply_baseline_to_result(
                root_path, task_id, m.deepcopy(_preverified_live_iset), frozen_baseline
            )
        else:
            live_iset = m.input_set.resolve_input_set(
                root_path, task_id, operation=operation, baseline=frozen_baseline
            )
    except m.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        diagnostics.append(d)
        return None, fail_verify(
            "chapter5_input_set_stale",
            code=err.diagnostic.reason_code,
            rstage=m._extract_return_stage_from_diag(d),
            resume_ref=d.get("resume_ref"),
        )

    if not live_iset["ok"] or not live_iset["stable"] or not live_iset["valid_input_set"]:
        freshness = live_iset.get("freshness") or {}
        inv = list(freshness.get("invalidated_items") or [])
        rstage = live_iset.get("return_stage") or freshness.get("return_stage") or "5"
        diagnostics.extend(live_iset.get("diagnostics") or [])
        return None, fail_verify(
            "chapter5_input_set_stale",
            code=m.codec.ReasonCode.INPUT_STALE,
            rstage=rstage,
            expected={"input_set_digest": frozen_digest, "return_stage": rstage},
            actual={"input_set_digest": live_iset.get("input_set_digest"), "return_stage": rstage},
            inv_items=inv,
        )

    if live_iset["input_set_digest"] != frozen_digest:
        return None, fail_verify(
            "chapter5_input_set_digest_mismatch",
            code=m.codec.ReasonCode.INPUT_STALE,
            rstage=live_iset.get("return_stage") or "5",
            expected=frozen_digest,
            actual=live_iset["input_set_digest"],
        )

    # 7. Verify frozen applicable_set_digest, plan_refs, binding_refs, scope_ids match live Story 3.3/3.5.
    error = _verify_frozen_scope_ids(m, origin, readiness, live_iset, fail_verify)
    return (None, error) if error is not None else (live_iset, None)


def _verify_frozen_scope_ids(m, origin, readiness, live_iset, fail_verify):
    if readiness.get("applicable_set_digest") != origin["applicable_set_digest"]:
        return fail_verify(
            "chapter5_applicable_set_digest_stale",
            code=m.codec.ReasonCode.INPUT_STALE,
            rstage="3B",
            expected=readiness.get("applicable_set_digest"),
            actual=origin["applicable_set_digest"],
        )
    if readiness.get("plan_refs") != origin["plan_refs"]:
        return fail_verify("chapter5_plan_refs_stale", code=m.codec.ReasonCode.INPUT_STALE, rstage="3B")
    if readiness.get("binding_refs") != origin["binding_refs"]:
        return fail_verify("chapter5_binding_refs_stale", code=m.codec.ReasonCode.INPUT_STALE, rstage="5")
    if readiness.get("scope_ids") != live_iset["scope_ids"]:
        return fail_verify("chapter5_scope_ids_stale", code=m.codec.ReasonCode.INPUT_STALE, rstage="5")
    return None
