"""Completion verdict nonflow admission."""

from __future__ import annotations

from typing import Any


def _require_adopted_non_flow_obligations(_owner, payload, scope_doc, loaded_receipts):
    payload["verified_scope"] = "non_flow"
    if scope_doc is None:
        raise _owner._err(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.PATH,
            None,
            "sealed VerificationScope (--verification-scope) for level=non_flow",
            None,
            None,
        )
    if not loaded_receipts:
        raise _owner._err(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.PATH,
            payload.get("verification_scope_path"),
            "sealed coverage-receipt.json (--receipt) for level=non_flow",
            [],
            payload.get("verification_scope_path"),
        )

    # Collect legal non-Flow obligations from VerificationScope
    non_flow_obs = [
        o for o in (scope_doc.get("obligations") or [])
        if isinstance(o, dict)
        and o.get("tier") in _owner.vs.CURRENT_TIERS
        and (o.get("evidence_level") == "other-verification" or o.get("execution_kind") == "other_verification")
    ]
    if not non_flow_obs:
        raise _owner._err(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            payload.get("verification_scope_path"),
            "at least one adopted non-Flow other_verification obligation in VerificationScope",
            [],
            payload.get("verification_scope_path"),
        )
    return non_flow_obs


def _verify_non_flow_rationale_and_tests(_owner, plans, non_flow_obs, passed_tests, failed_tests, manifest_tests):
    req_app_map: dict[str, dict[str, Any]] = {}
    req_ver_map: dict[str, dict[str, Any]] = {}
    has_applicability_section = False
    for pinfo in plans.values():
        pdoc = pinfo.get("doc") or {}
        if "applicability" in pdoc:
            has_applicability_section = True
        for app in pdoc.get("applicability") or []:
            if isinstance(app, dict) and isinstance(app.get("requirement_id"), str):
                req_app_map[app["requirement_id"]] = app
        for rv in list(pdoc.get("requirement_verification") or []) + list(pdoc.get("dispositions") or []):
            if isinstance(rv, dict) and isinstance(rv.get("requirement_id"), str):
                req_ver_map[rv["requirement_id"]] = rv

    missing_rationale: list[str] = []
    missing_tests: set[str] = set()
    missing_impls: set[str] = set()
    tier_violations: list[dict[str, Any]] = []

    for obl in non_flow_obs:
        req_ids = [str(r) for r in (obl.get("requirement_ids") or []) if isinstance(r, str) and r.strip()]
        if not req_ids:
            missing_rationale.append(str(obl.get("obligation_id") or "non_flow"))
        for req_id in req_ids:
            app = req_app_map.get(req_id)
            rv = req_ver_map.get(req_id)
            app_ok = (
                app is not None
                and str(app.get("disposition") or "").strip().lower() == "other_verification"
                and _owner._is_substantive_governance_rationale(app.get("rationale"))
            )
            rv_ok = (
                rv is not None
                and str(rv.get("disposition") or "").strip().lower() == "other_verification"
            )
            if has_applicability_section:
                rationale_ok = app_ok and rv_ok
            else:
                rationale_ok = rv_ok and _owner._is_substantive_governance_rationale(rv.get("rationale"))
            if not rationale_ok:
                missing_rationale.append(req_id)
        sat, miss, tv = _owner._evaluate_obligation_satisfaction(obl, passed_tests, failed_tests, manifest_tests)
        if not sat:
            for m in miss:
                if m.get("reason") == "obligation_unimplemented_or_blocked":
                    missing_impls.add(str(obl.get("obligation_id") or ""))
                else:
                    missing_tests.add(str(obl.get("obligation_id") or ""))
        tier_violations.extend(tv)
    return missing_rationale, missing_tests, missing_impls, tier_violations
