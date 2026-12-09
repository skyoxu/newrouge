"""Verification scope delta governance."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _record_weakening_authority(_owner, ctx, change, value, action, delta_path, refs):
    source = _owner._grounded_ref(ctx, change.get("source_authority_ref"), "authority", allow_logs=False)
    review = _owner._grounded_ref(ctx, change.get("anti_weakening_review_ref"), "verification_record",
                           allow_logs=True)
    if source is None or review is None:
        raise _owner._err(_owner.codec.ReasonCode.CONFLICT,
                   "weakening scope delta requires a grounded non-log source_authority_ref and a reviewed "
                   "anti_weakening_review_ref", {"target": value, "action": action})
    if source["ref"] == review["ref"] or (delta_path is not None and delta_path in (source["ref"],
                                                                                      review["ref"])):
        raise _owner._err(_owner.codec.ReasonCode.CONFLICT,
                   "source_authority_ref, anti_weakening_review_ref and the scope delta file are distinct",
                   {"target": value, "source": source["ref"], "review": review["ref"],
                    "delta_path": delta_path})
    for ref in (source, review):
        if ref not in refs:
            refs.append(ref)


def _amend_governed_scope_obligations(_owner, builder, matched, change, action, effective, reason, weakening, applied):
    for obl in sorted(matched, key=lambda o: o["obligation_id"]):
        applied.append({"obligation_id": obl["obligation_id"], "tier": obl["tier"], "action": action,
                        "reason": reason, "target_tier": effective,
                        "source_authority_ref": change.get("source_authority_ref") if weakening else None,
                        "anti_weakening_review_ref": change.get("anti_weakening_review_ref") if weakening else None})
        if action == "reclassify":
            obl["tier"] = effective
            obl["status"] = _owner._status_for(effective, obl["_evidence"])
            obl["blocking_current_delivery"] = effective in _owner.CURRENT_TIERS
            obl["immediate_execution_required"] = effective in _owner.CURRENT_TIERS
            obl["execution_kind"] = obl["_base_kind"] if effective in _owner.CURRENT_TIERS else "future_followup"
            obl["follow_up_responsibilities"] = list(_owner.FUTURE_FOLLOW_UP) if effective == "out_of_scope_future" else []
            obl["classification_reasons"] = _owner._strings(obl["classification_reasons"] + ["governed_scope_delta"])
        else:
            builder.obligations.pop(obl["obligation_id"], None)


def _load_delta(_owner, root: Path, delta: Any) -> tuple[dict[str, Any] | None, str | None]:
    if delta is None:
        return None, None
    rel = None
    if type(delta) is str and delta.strip():
        rel = _owner.closure._normalize_rel(delta, allow_logs=True)
        raw = _owner.closure._read_bytes(root, rel, allow_logs=True)
        if raw is None:
            raise _owner._err(_owner.codec.ReasonCode.FILE_NOT_FOUND, "existing scope delta file", rel, entity=rel,
                       stage=_owner.codec.Stage.PATH)
        delta = _owner.codec.strict_json_loads(raw)
    if type(delta) is not dict:
        raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "scope delta object or repository-relative path",
                   type(delta).__name__)
    _owner.codec.validate_json_value(delta)
    if delta.get("schema_version") != _owner.DELTA_SCHEMA:
        raise _owner._err(_owner.codec.ReasonCode.UNKNOWN_SCHEMA, _owner.DELTA_SCHEMA, delta.get("schema_version"), stage=_owner.codec.Stage.SCHEMA)
    changes = delta.get("changes")
    if type(changes) is not list or not changes or set(delta) - {"schema_version", "changes"}:
        raise _owner._err(_owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED, "scope delta with exactly schema_version and nonempty changes",
                   sorted(delta), stage=_owner.codec.Stage.SCHEMA)
    return _owner.copy.deepcopy(delta), rel


def _grounded_ref(_owner, ctx: _Ctx, value: Any, owner: str, *, allow_logs: bool) -> dict[str, Any] | None:
    if type(value) is not str or not value.strip():
        return None
    try:
        rel = _owner.closure._normalize_rel(value, allow_logs=allow_logs)
        raw = _owner.closure._read_bytes(ctx.root, rel, allow_logs=allow_logs)
    except _owner.codec.CodecError:
        return None
    if raw is None or not raw.strip():
        return None
    return {"owner": owner, "ref": rel, "files": [{"path": rel, "raw_digest": _owner.codec.raw_digest(raw)}]}


def _apply_delta(
    _owner, ctx: _Ctx, index: _Index, builder: _Builder, delta: dict[str, Any] | None,
    delta_path: str | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    applied: list[dict[str, Any]] = []
    refs: list[dict[str, Any]] = []
    if delta is None:
        return applied, refs
    allowed = {"action", "obligation_id", "flow_id", "test_id", "target_tier", "reason", "source_authority_ref",
               "anti_weakening_review_ref"}
    for change in delta["changes"]:
        if type(change) is not dict or set(change) - allowed:
            raise _owner._err(_owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED, sorted(allowed),
                       sorted(change) if type(change) is dict else type(change).__name__, stage=_owner.codec.Stage.SCHEMA)
        action = change.get("action")
        if action not in _owner.DELTA_ACTIONS:
            raise _owner._err(_owner.codec.ReasonCode.INVALID_ENUM, sorted(_owner.DELTA_ACTIONS), action)
        selectors = [k for k in ("obligation_id", "flow_id", "test_id") if change.get(k) is not None]
        if len(selectors) != 1 or type(change[selectors[0]]) is not str:
            raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "exactly one of obligation_id/flow_id/test_id", change)
        reason = change.get("reason")
        if type(reason) is not str or not reason.strip():
            raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "nonempty delta reason", reason)
        selector, value = selectors[0], change[selectors[0]]
        matched = [o for o in builder.obligations.values()
                   if (selector == "obligation_id" and o["obligation_id"] == value)
                   or (selector == "flow_id" and value in o["flow_ids"])
                   or (selector == "test_id" and value in o["test_ids"])]
        if not matched:
            raise _owner._err(_owner.codec.ReasonCode.UNRESOLVED_REFERENCE, "delta target present in the computed scope", value)
        if _owner._disguised_reason(reason):
            raise _owner._err(_owner.codec.ReasonCode.CONFLICT,
                       "obligations are never removed or downgraded because a test failed, cannot launch, is missing "
                       "or is flaky; a delta reason must be a substantive specification rationale",
                       {"target": value, "reason": reason})
        protected_existing = [o["obligation_id"] for o in matched if o["tier"] == "existing_required"]
        baseline_flow = selector == "flow_id" and value in index.baseline_active_flows
        if action in ("remove", "shrink") and (protected_existing or baseline_flow):
            raise _owner._err(_owner.codec.ReasonCode.CONFLICT,
                       "existing_required obligations and active baseline Flows are never removed or shrunk; only a "
                       "governed spec-grounded retire is allowed", {"target": value, "action": action,
                                                                    "obligations": protected_existing})
        target = change.get("target_tier")
        if action == "reclassify":
            if target not in _owner.DELTA_TARGET_TIERS:
                raise _owner._err(_owner.codec.ReasonCode.INVALID_ENUM, sorted(_owner.DELTA_TARGET_TIERS), target)
            effective = "out_of_scope_future" if target == "planned" else target
            weakening = any(_owner.TIER_RANK[effective] > _owner.TIER_RANK[o["tier"]] for o in matched)
            protected = [o["obligation_id"] for o in matched if o["tier"] == "existing_required"
                         and effective != "existing_required"]
            protected_flow = selector == "flow_id" and value in index.baseline_active_flows and \
                effective != "existing_required"
            if protected or protected_flow:
                raise _owner._err(_owner.codec.ReasonCode.CONFLICT,
                           "existing_required obligations and active baseline Flows are never reclassified as planned "
                           "or out_of_scope_future", {"target": value, "obligations": protected})
        else:
            effective = None
            weakening = True
        if weakening:
            _record_weakening_authority(_owner, ctx, change, value, action, delta_path, refs)
        _amend_governed_scope_obligations(_owner,
            builder, matched, change, action, effective, reason, weakening, applied,
        )
    refs.sort(key=lambda r: (r["owner"], r["ref"]))
    return applied, refs
