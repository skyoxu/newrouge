"""Observability aggregate quality."""

from __future__ import annotations

from typing import Any


def _absorb_quality_denominator(_owner, self, payload):
    if isinstance(payload.get("scope_id"), str) and payload["scope_id"].strip():
        self.observed_scope_ids.add(payload["scope_id"].strip())
    if isinstance(payload.get("flow_id"), str) and payload["flow_id"].strip():
        self.observed_flow_ids.add(payload["flow_id"].strip())
    for list_key in ("obligation_ids", "requested_tests"):
        items = payload.get(list_key)
        if isinstance(items, list):
            for item in items:
                if isinstance(item, str) and item.strip():
                    self.observed_obligation_ids.add(item.strip())
                elif isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"].strip():
                    self.observed_obligation_ids.add(item["id"].strip())


def _nonempty_collection(_owner, val: Any) -> bool:
    if isinstance(val, list):
        return len(val) > 0
    if isinstance(val, dict):
        return any(
            (isinstance(v, list) and len(v) > 0)
            or (isinstance(v, dict) and len(v) > 0)
            or (v is True)
            or (_owner._positive_or_zero_int(v) or 0) > 0
            for v in val.values()
        )
    return (_owner._positive_or_zero_int(val) or 0) > 0


def _collect_quality_violation_kinds(_owner, payload):
    violation_kinds: set[str] = set()
    for vkey in ("violations", "anti_disguise_violations"):
        vlist = payload.get(vkey)
        if isinstance(vlist, list):
            for vitem in vlist:
                if isinstance(vitem, dict) and isinstance(vitem.get("kind"), str):
                    violation_kinds.add(vitem["kind"].strip().lower())
    return violation_kinds


def _observe_source_and_identity_violations(_owner, self, payload, ent, rel, sha, violation_kinds):
    omissions = (
        payload.get("omissions")
        or payload.get("missing_sources")
        or payload.get("dropped_source_blocks")
        or payload.get("unmapped_requirements")
        or payload.get("unaccounted_blocks")
        or payload.get("omitted_requirements")
        or payload.get("semantic_blockers")
    )
    omission_count = _owner._positive_or_zero_int(payload.get("omission_count")) or 0
    if (payload.get("source_omission") is True
            or payload.get("conservation_passed") is False
            or _nonempty_collection(_owner, omissions)
            or _nonempty_collection(_owner, payload.get("semantic_blockers"))
            or _nonempty_collection(_owner, payload.get("unaccounted_blocks"))
            or _nonempty_collection(_owner, payload.get("omitted_requirements"))
            or (payload.get("schema_version") in ("newrouge.b-route-sources-report.v1", "newrouge.b-route-source-audit.v1")
                and payload.get("planning_eligible") is False and omission_count > 0)):
        self.record_regression(
            "source_omission", entity_id=ent, reason_code=_owner.codec.ReasonCode.SEMANTIC_ERROR,
            detail={
                "omissions": omissions,
                "semantic_blockers": payload.get("semantic_blockers"),
                "unaccounted_blocks": payload.get("unaccounted_blocks"),
                "omitted_requirements": payload.get("omitted_requirements"),
                "conservation_passed": payload.get("conservation_passed"),
            },
            rel=rel, sha=sha,
        )

    # 2. mature_identity_drift
    drift_items = (
        payload.get("identity_drift_violations")
        or payload.get("overwritten_task_ids")
        or payload.get("mutated_contract_ids")
        or payload.get("mature_identity_changes")
    )
    if (payload.get("mature_identity_drift") is True
            or payload.get("protected_identity_mutated") is True
            or payload.get("identity_drift") is True
            or _nonempty_collection(_owner, drift_items)):
        self.record_regression(
            "mature_identity_drift", entity_id=ent, reason_code=_owner.codec.ReasonCode.CONFLICT,
            detail={"drift_items": drift_items, "mature_identity_drift": True},
            rel=rel, sha=sha,
        )


def _observe_missing_obligation_violations(_owner, self, payload, ent, rel, sha, violation_kinds):
    cov = payload.get("coverage_summary") if isinstance(payload.get("coverage_summary"), dict) else {}
    unverified_list = payload.get("unverified_obligations") or payload.get("missing_obligations")
    not_run_blocking = _owner._positive_or_zero_int(cov.get("not_run_blocking_count")) or 0
    skipped_count = _owner._positive_or_zero_int(cov.get("skipped_count")) or 0
    has_310_unverified = (
        payload.get("acceptance_weakening") is True
        or _nonempty_collection(_owner, payload.get("acceptance_weakening"))
        or payload.get("test_deletion") is True
        or _nonempty_collection(_owner, payload.get("test_deletion"))
        or bool(violation_kinds & {
            "acceptance_weakened_or_deleted",
            "acceptance_weakened_against_baseline",
            "test_refs_removed",
            "test_deletion",
            "acceptance_weakening",
        })
    )
    has_45_unverified = (
        _nonempty_collection(_owner, payload.get("evidence_tier_violations"))
        or _nonempty_collection(_owner, payload.get("skipped_tests"))
        or _nonempty_collection(_owner, payload.get("missing_flow_obligations"))
        or payload.get("cross_snapshot_splicing_detected") is True
    )
    if (payload.get("unverified_obligation") is True
            or payload.get("empty_report") is True
            or payload.get("evidence_tier_substituted") is True
            or not_run_blocking > 0
            or skipped_count > 0
            or _nonempty_collection(_owner, unverified_list)
            or has_310_unverified
            or has_45_unverified):
        self.record_regression(
            "unverified_obligation", entity_id=ent, reason_code=_owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            detail={
                "not_run_blocking_count": not_run_blocking,
                "skipped_count": skipped_count,
                "empty_report": payload.get("empty_report") is True,
                "evidence_tier_substituted": payload.get("evidence_tier_substituted") is True,
                "unverified_obligations": unverified_list,
                "evidence_tier_violations": payload.get("evidence_tier_violations"),
                "skipped_tests": payload.get("skipped_tests"),
                "missing_flow_obligations": payload.get("missing_flow_obligations"),
                "cross_snapshot_splicing_detected": payload.get("cross_snapshot_splicing_detected") is True,
                "acceptance_weakening": payload.get("acceptance_weakening"),
                "test_deletion": payload.get("test_deletion"),
            },
            rel=rel, sha=sha,
        )


def _observe_reclassified_or_premature_violations(_owner, self, payload, ent, rel, sha, violation_kinds):
    reclass = payload.get("reclassified_failed_flows") or payload.get("weakening_reasons")
    has_310_reclass = (
        payload.get("na_exemption") is True
        or _nonempty_collection(_owner, payload.get("na_exemption"))
        or payload.get("status_tampering") is True
        or _nonempty_collection(_owner, payload.get("status_tampering"))
        or bool(violation_kinds & {
            "free_text_na_exemption",
            "illegal_status_done_flip",
            "na_exemption",
            "status_tampering",
        })
    )
    if (payload.get("failure_reclassification") is True
            or payload.get("failed_flow_reclassified_to_planned") is True
            or payload.get("na_exemption_detected") is True
            or _nonempty_collection(_owner, reclass)
            or has_310_reclass):
        self.record_regression(
            "failure_reclassification", entity_id=ent, reason_code=_owner.codec.ReasonCode.CONFLICT,
            detail={
                "reclassified_failed_flows": reclass,
                "na_exemption_detected": payload.get("na_exemption_detected") is True or payload.get("na_exemption") is True,
                "na_exemption": payload.get("na_exemption"),
                "status_tampering": payload.get("status_tampering"),
            },
            rel=rel, sha=sha,
        )

    # 5. premature_out_of_scope_implementation (including 4.5 forced_premature_future_implementation)
    premature = payload.get("premature_out_of_scope_flows")
    if (payload.get("premature_out_of_scope_implementation") is True
            or payload.get("out_of_scope_future_implemented") is True
            or payload.get("out_of_scope_future_claimed_complete") is True
            or payload.get("forced_premature_future_implementation") is True
            or _nonempty_collection(_owner, payload.get("forced_premature_future_implementation"))
            or _nonempty_collection(_owner, premature)):
        self.record_regression(
            "premature_out_of_scope_implementation", entity_id=ent, reason_code=_owner.codec.ReasonCode.CONFLICT,
            detail={
                "premature_out_of_scope_flows": premature,
                "forced_premature_future_implementation": payload.get("forced_premature_future_implementation"),
                "out_of_scope_future_implemented": True,
            },
            rel=rel, sha=sha,
        )


def _aggregate_inspect_quality_floor(_owner, self, payload, rel, sha, entity):
    """Inspect any governance/scope/receipt/verdict/handoff/event payload for the 5 quality-floor regressions."""
    ent = entity or payload.get("flow_id") or payload.get("scope_id") or payload.get("task_id") or payload.get("run_id") or rel

    _absorb_quality_denominator(_owner, self, payload)
    violation_kinds = _collect_quality_violation_kinds(_owner, payload)
    _observe_source_and_identity_violations(_owner, self, payload, ent, rel, sha, violation_kinds)
    _observe_missing_obligation_violations(_owner, self, payload, ent, rel, sha, violation_kinds)
    _observe_reclassified_or_premature_violations(_owner, self, payload, ent, rel, sha, violation_kinds)
