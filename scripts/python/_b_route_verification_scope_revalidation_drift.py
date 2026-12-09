"""Verification scope revalidation drift."""

from __future__ import annotations

from _b_route_verification_scope_drift_state import VerificationScopeDrift
from typing import Any


def _compare_verification_scope_obligations(_owner, old, replacement):
    old_map = {o["obligation_id"]: o for o in old["obligations"]}
    same = replacement is not None and replacement["scope_id"] == old["scope_id"]
    new_map: dict[str, dict[str, Any]] = {}
    task_drift: list[int] = []
    delta_ref_drift = False
    if replacement is None:
        invalidated = sorted(old_map)
        new_ids: list[str] = []
        unattributed = True
    else:
        new_map = {o["obligation_id"]: o for o in replacement["obligations"]}
        invalidated = sorted(oid for oid, obl in old_map.items()
                             if oid not in new_map or new_map[oid]["input_fingerprint"] != obl["input_fingerprint"])
        new_ids = sorted(set(new_map) - set(old_map))
        old_tasks = {t["task_id"]: t for t in old["task_input_set_digests"]}
        new_tasks = {t["task_id"]: t for t in replacement["task_input_set_digests"]}
        task_drift = sorted(t for t in set(old_tasks) | set(new_tasks) if old_tasks.get(t) != new_tasks.get(t))
        delta_ref_drift = old["authority_refs"]["governed_delta_refs"] != \
            replacement["authority_refs"]["governed_delta_refs"]
        if task_drift:
            invalidated = sorted(set(invalidated) | {oid for oid, obl in old_map.items()
                                                     if set(obl["task_ids"]) & set(task_drift)})
        unattributed = not same and not invalidated and not new_ids and not task_drift and not delta_ref_drift
        if unattributed:
            invalidated = sorted(old_map)
    affected = [old_map[oid] for oid in invalidated] + [new_map[oid] for oid in new_ids]
    invalid_flows = sorted({f for obl in affected for f in obl["flow_ids"]})
    invalid_reqs = {r for obl in affected for r in obl["requirement_ids"]}
    invalid_tests = {t for obl in affected for t in obl["test_ids"]}
    if replacement is not None and not same:
        old_flows = {f["flow_id"]: f for f in old["flow_classifications"]}
        new_flows = {f["flow_id"]: f for f in replacement["flow_classifications"]}
        for fid in set(old_flows) | set(new_flows):
            if old_flows.get(fid) != new_flows.get(fid):
                invalid_flows = sorted(set(invalid_flows) | {fid})
    return VerificationScopeDrift(
        same, invalidated, invalid_flows, new_ids, task_drift, delta_ref_drift,
        unattributed, invalid_tests, invalid_reqs,
    )


def _assess_prior_scope_conclusions(_owner, old, replacement, conclusions, drift: VerificationScopeDrift):
    invalid_set, flow_set, drift_tasks = set(drift.invalidated), set(drift.invalid_flows), set(drift.task_drift)
    assessed = []
    for item in conclusions:
        reasons = []
        if item.get("scope_id") is not None and item.get("scope_id") != old["scope_id"]:
            reasons.append("scope_id_mismatch")
        selectors = {key: set(_owner._strings(item.get(key) or [])) for key in
                     ("obligation_ids", "flow_ids", "test_ids", "requirement_ids")}
        tasks = {t for t in item.get("task_ids") or [] if type(t) is int}
        if not drift.same:
            if replacement is None:
                reasons.append("replacement_scope_blocked")
            if invalid_set & selectors["obligation_ids"]:
                reasons.append("obligation_invalidated")
            if flow_set & selectors["flow_ids"]:
                reasons.append("flow_invalidated")
            if drift.invalid_tests & selectors["test_ids"]:
                reasons.append("test_invalidated")
            if drift.invalid_reqs & selectors["requirement_ids"]:
                reasons.append("requirement_invalidated")
            if drift_tasks & tasks:
                reasons.append("task_input_set_drift")
            if not any(selectors.values()) and not tasks:
                reasons.append("selectorless_conclusion_on_drift")
            if drift.delta_ref_drift:
                reasons.append("governed_delta_ref_drift")
            if drift.unattributed:
                reasons.append("unattributed_drift")
        assessed.append({"conclusion_id": item["conclusion_id"],
                         "status": "invalidated" if reasons else "retained", "reasons": sorted(set(reasons))})
    return assessed
