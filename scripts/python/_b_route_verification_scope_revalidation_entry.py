"""Verification scope revalidation entry."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_verification_scope_revalidation_drift as _revalidation_drift
import _b_route_verification_scope_revalidation_replacement as _revalidation_replacement


def _normalize_conclusions(_owner, root_path: Path, prior: Any) -> list[dict[str, Any]]:
    if prior is None:
        return []
    if type(prior) is str and prior.strip():
        rel = _owner.closure._normalize_rel(prior, allow_logs=True)
        raw = _owner.closure._read_bytes(root_path, rel, allow_logs=True)
        if raw is None:
            raise _owner._err(_owner.codec.ReasonCode.FILE_NOT_FOUND, "existing prior conclusions JSON file", rel, entity=rel,
                       stage=_owner.codec.Stage.PATH)
        prior = _owner.codec.strict_json_loads(raw)
        if type(prior) is dict and set(prior) == {"prior_conclusions"}:
            prior = prior["prior_conclusions"]
    if type(prior) not in (list, tuple):
        raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "prior_conclusions list", type(prior).__name__)
    result = []
    for item in prior:
        if type(item) is not dict or type(item.get("conclusion_id")) is not str or not item["conclusion_id"].strip():
            raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "prior conclusion object with conclusion_id", item)
        result.append(item)
    return result


def revalidate_verification_scope(
    _owner, root: Any, scope_or_path: Any, *, prior_conclusions: Any, report_path: str | None,
    events_log_path: str | None,
) -> dict[str, Any]:
    """Recompute live inputs; same effective inputs keep scope_id, relevant drift invalidates affected conclusions."""
    started = _owner.time.monotonic()
    operation = "revalidate_verification_scope"
    report = events = None
    try:
        root_path = _owner.closure._validate_root(root)
        report, events = _owner.closure._validate_outputs(root_path, report_path, events_log_path)
        old = _owner._check_scope(_owner._load_scope(root_path, scope_or_path))
        conclusions = _owner._normalize_conclusions(root_path, prior_conclusions)
        replacement, replacement_diag = _revalidation_replacement._rebuild_prior_verification_scope(_owner, root_path, old, operation)
        drift = _revalidation_drift._compare_verification_scope_obligations(_owner, old, replacement)
        assessed = _revalidation_drift._assess_prior_scope_conclusions(_owner, old, replacement, conclusions, drift)
        payload = {
            "schema_version": _owner.REVALIDATION_SCHEMA,
            "ok": True,
            "status": "valid" if drift.same else "stale",
            "operation": operation,
            "reason_code": _owner.codec.ReasonCode.OK.value if drift.same else _owner.codec.ReasonCode.INPUT_STALE.value,
            "valid": drift.same,
            "stale": not drift.same,
            "same_scope_id": drift.same,
            "old_scope_id": old["scope_id"],
            "replacement_scope_id": replacement["scope_id"] if replacement is not None else None,
            "invalidated_obligations": [] if drift.same else drift.invalidated,
            "invalidated_flows": [] if drift.same else drift.invalid_flows,
            "new_obligations": [] if drift.same else drift.new_ids,
            "task_input_set_drift": [] if drift.same else drift.task_drift,
            "governed_delta_ref_drift": False if drift.same else drift.delta_ref_drift,
            "unattributed_drift": False if drift.same else drift.unattributed,
            "prior_conclusions": assessed,
            "invalidated_prior_conclusions": [c["conclusion_id"] for c in assessed if c["status"] == "invalidated"],
            "retained_prior_conclusions": [c["conclusion_id"] for c in assessed if c["status"] == "retained"],
            "replacement_scope": replacement,
            "replacement_blocked": replacement_diag,
            "scope_status": replacement["scope_status"] if replacement is not None else None,
            "diagnostics": [replacement_diag] if replacement_diag else [],
            "report_path": None,
            "metrics": {},
            **_owner.INVARIANT_FLAGS,
        }
        return _owner._finish(payload, report, events, started)
    except _owner.codec.CodecError as err:
        payload = _owner._blocked(err.diagnostic.to_dict(), operation, started, _owner.REVALIDATION_SCHEMA)
    except (ValueError, OSError) as exc:
        payload = _owner._blocked(_owner.closure._io_diag(exc), operation, started, _owner.REVALIDATION_SCHEMA)
    return _owner._finish(payload, None, events, started)
