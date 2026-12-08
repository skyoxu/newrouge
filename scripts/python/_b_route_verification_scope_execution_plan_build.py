"""Verification scope execution plan build."""

from __future__ import annotations

from typing import Any


def _finalize_obligation(_owner, rec: dict[str, Any]) -> dict[str, Any]:
    public = {k: v for k, v in rec.items() if not k.startswith("_")}
    body = {k: v for k, v in public.items() if k != "input_fingerprint"}
    public["input_fingerprint"] = _owner.codec.canonical_digest({"record": body, "evidence": rec["_evidence_digest"]})
    return public


def _pending_reason(_owner, rec: dict[str, Any]) -> str:
    if rec["tier"] == "out_of_scope_future":
        return "future_followup_outside_current_delivery"
    if rec["_evidence"] == "broken":
        return "broken_or_missing_verification_reference"
    return "unimplemented_or_incomplete_obligation"


def _execution_plan(_owner, records: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    executable, pending, manual, other = [], [], [], []
    for rec in records:
        extra = rec["_extra"]
        current = rec["tier"] in _owner.CURRENT_TIERS
        if rec["_base_kind"] == "manual_check":
            manual.append({"manual_id": rec["obligation_id"], "tier": rec["tier"], "source": extra["source"],
                           "flow_ids": rec["flow_ids"], "requirement_ids": rec["requirement_ids"],
                           "owner_plan_id": rec["semantic_owner"]["owner_plan_id"],
                           "responsibilities": list(extra["responsibilities"]),
                           "blocking_current_delivery": rec["blocking_current_delivery"]})
        if rec["_base_kind"] == "other_verification":
            other.append({"obligation_id": rec["obligation_id"], "tier": rec["tier"],
                          "requirement_ids": rec["requirement_ids"], "rationale": extra.get("rationale"),
                          "verification_paths": _owner._strings(extra.get("paths") or rec["other_verification_refs"]),
                          "status": rec["status"], "blocking_current_delivery": rec["blocking_current_delivery"],
                          "links_mvg_flow_ids": _owner._strings(extra.get("links") or [])})
            if current and rec["status"] == "manual_required" and rec["obligation_id"].startswith("other_verification:"):
                manual.append({"manual_id": rec["obligation_id"], "tier": rec["tier"],
                               "source": "other_verification_document", "flow_ids": rec["flow_ids"],
                               "requirement_ids": rec["requirement_ids"],
                               "owner_plan_id": rec["semantic_owner"]["owner_plan_id"],
                               "responsibilities": [f"review_other_verification:{p}"
                                                    for p in _owner._strings(extra.get("paths") or [])] or
                                                   [f"review_other_verification:{rec['obligation_id']}"],
                               "blocking_current_delivery": True})
        if current and rec["status"] == "ready_to_execute":
            descriptor = extra.get("descriptor")
            if rec["_base_kind"] == "executable_test" and descriptor:
                executable.append({"test_id": rec["test_ids"][0], "obligation_id": rec["obligation_id"],
                                   "kind": descriptor["kind"], "evidence_level": descriptor["evidence_level"],
                                   "path": descriptor["path"], "selector": descriptor["selector"],
                                   "min_tests": descriptor["min_tests"], "tier": rec["tier"],
                                   "flow_ids": rec["flow_ids"], "requirement_ids": rec["requirement_ids"],
                                   "challenge": descriptor["challenge"]})
            elif rec["_base_kind"] == "other_verification" and extra.get("scripts"):
                scripts = list(extra["scripts"])
                for script in scripts:
                    executable.append({"test_id": rec["obligation_id"] if len(scripts) == 1
                                       else f"{rec['obligation_id']}@{script}",
                                       "obligation_id": rec["obligation_id"],
                                       "kind": "other_verification", "evidence_level": "other-verification",
                                       "path": script, "selector": None, "min_tests": None, "tier": rec["tier"],
                                       "flow_ids": rec["flow_ids"], "requirement_ids": rec["requirement_ids"],
                                       "challenge": None})
        if rec["status"] in _owner.OPEN_STATUSES or (rec["status"] == "tracked_future" and rec["_evidence"] != "manual"):
            pending.append({"obligation_id": rec["obligation_id"], "tier": rec["tier"], "status": rec["status"],
                            "reason": _owner._pending_reason(rec), "blocking_current_delivery": rec["blocking_current_delivery"],
                            "missing_targets": rec["missing_targets"], "responsible_task_ids": rec["task_ids"],
                            "flow_ids": rec["flow_ids"], "requirement_ids": rec["requirement_ids"]})
    key = lambda item: (item.get("test_id") or item.get("obligation_id") or item.get("manual_id"),
                        item.get("obligation_id") or "")
    return {"executable_tests": sorted(executable, key=key), "pending_obligations": sorted(pending, key=key),
            "manual_obligations": sorted(manual, key=key), "other_verification_obligations": sorted(other, key=key)}


def _flow_classifications(_owner, records: list[dict[str, Any]], scope_flows: set[str]) -> list[dict[str, Any]]:
    flows: dict[str, list[dict[str, Any]]] = {}
    for rec in records:
        for fid in rec["flow_ids"]:
            flows.setdefault(fid, []).append(rec)
    result = []
    for fid in sorted(flows):
        recs = flows[fid]
        tiers = {r["tier"] for r in recs if r["_base_kind"] != "manual_check"} or {r["tier"] for r in recs}
        result.append({
            "flow_id": fid,
            "in_current_delivery_scope": fid in scope_flows,
            "has_existing_required": "existing_required" in tiers,
            "has_current_new": "current_new" in tiers,
            "has_out_of_scope_future": "out_of_scope_future" in tiers,
            "mixed_tiers": len(tiers) > 1,
            "blocking_current_delivery": any(r["blocking_current_delivery"] and r["status"] in _owner.OPEN_STATUSES
                                             for r in recs),
            "obligation_ids": sorted(r["obligation_id"] for r in recs),
        })
    return result


def _task_input_sets(_owner, ctx: _Ctx, tasks: list[int]) -> list[dict[str, Any]]:
    result = []
    for tid in tasks:
        try:
            res = _owner.input_set.resolve_input_set(ctx.root, tid)
        except Exception as exc:  # noqa: BLE001 - any resolver failure leaves the task input unverified
            res = {"valid_input_set": False, "route": "blocked", "input_set_digest": None,
                   "diagnostics": [{"reason_code": f"input_set_error:{type(exc).__name__}"}]}
        digest = res.get("input_set_digest")
        valid = res.get("valid_input_set") is True and type(digest) is str and bool(_owner.closure.DIGEST_RE.fullmatch(digest))
        route = res.get("route") if type(res.get("route")) is str and res.get("route") else "blocked"
        diags = res.get("diagnostics") or []
        reason = "ok" if valid else str((diags[0] or {}).get("reason_code") if diags and type(diags[0]) is dict
                                        else "input_set_unverified")
        if not valid:
            digest = _owner.codec.canonical_digest({"task_id": tid, "route": route, "reason_code": reason,
                                             "unverified_input_set": True})
            ctx.gap(f"task:{tid}", f"task_input_set_unverified:{reason}")
        result.append({"task_id": tid, "input_set_digest": digest, "route": route, "valid_input_set": valid,
                       "reason_code": reason})
    return result


def _scope_body(_owner, scope: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in scope.items() if k not in _owner.VOLATILE_FIELDS}
