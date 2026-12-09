"""Verification scope scope file validation."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _load_scope(_owner, root_path: Path, scope_or_path: Any) -> dict[str, Any]:
    if type(scope_or_path) is dict:
        _owner.codec.validate_json_value(scope_or_path)
        return _owner.copy.deepcopy(scope_or_path)
    if type(scope_or_path) is str and scope_or_path.strip():
        rel = _owner.closure._normalize_rel(scope_or_path, allow_logs=True)
        raw = _owner.closure._read_bytes(root_path, rel, allow_logs=True)
        if raw is None:
            raise _owner._err(_owner.codec.ReasonCode.FILE_NOT_FOUND, "existing VerificationScope file", rel, entity=rel,
                       stage=_owner.codec.Stage.PATH)
        return _owner.codec.strict_json_loads(raw)
    raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "VerificationScope object or repository-relative path",
               type(scope_or_path).__name__)


def _check_scope(_owner, scope: Any) -> dict[str, Any]:
    if type(scope) is not dict or "schema_version" not in scope:
        raise _owner._err(_owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED, "VerificationScope object with schema_version",
                   type(scope).__name__, stage=_owner.codec.Stage.SCHEMA)
    if scope.get("schema_version") != _owner.SCHEMA:
        raise _owner._err(_owner.codec.ReasonCode.UNKNOWN_SCHEMA, _owner.SCHEMA, scope.get("schema_version"), stage=_owner.codec.Stage.SCHEMA)
    _owner.schema_resources.validate(scope, _owner.SCHEMA, auxiliary=True)
    try:
        expected = _owner.codec.canonical_digest(_owner._scope_body(scope))
    except (TypeError, ValueError, _owner.codec.CodecError) as exc:
        raise _owner._err(_owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED, "canonicalizable scope body", str(exc),
                   stage=_owner.codec.Stage.SCHEMA) from exc
    if expected != scope["scope_id"]:
        raise _owner._err(_owner.codec.ReasonCode.DIGEST_MISMATCH, "scope_id seals the canonical scope body",
                   {"declared": scope["scope_id"], "recomputed": expected}, stage=_owner.codec.Stage.SCHEMA)
    for obl in scope["obligations"]:
        if obl["claimed_passed"] is not False:
            raise _owner._err(_owner.codec.ReasonCode.SEMANTIC_ERROR, "claimed_passed=false", obl["obligation_id"])
    ready = {o["obligation_id"] for o in scope["obligations"]
             if o["status"] == "ready_to_execute" and o["tier"] in _owner.CURRENT_TIERS}
    for item in scope["execution_plan"]["executable_tests"]:
        if item["obligation_id"] not in ready:
            raise _owner._err(_owner.codec.ReasonCode.SEMANTIC_ERROR, "executable tests only for ready current obligations",
                       item["obligation_id"])
    _owner._check_semantics(scope)
    return scope


def _bucket_mismatch(_owner, expected: Any, actual: Any, bucket: str) -> codec.CodecError:
    return _owner._err(_owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED, f"execution_plan.{bucket} consistent with obligations",
                {"expected": expected, "actual": actual}, stage=_owner.codec.Stage.SCHEMA)


def _check_semantics(_owner, scope: dict[str, Any]) -> None:
    """Reject semantically contradictory scopes even when an attacker recomputes scope_id over them."""
    obligations = {o["obligation_id"]: o for o in scope["obligations"]}
    if len(obligations) != len(scope["obligations"]):
        raise _owner._bucket_mismatch("unique obligation ids", len(scope["obligations"]), "obligations")
    plan = scope["execution_plan"]
    open_current = sorted(oid for oid, o in obligations.items() if o["tier"] in _owner.CURRENT_TIERS
                          and o["status"] in _owner.OPEN_STATUSES)
    blocking_pending = sorted(p["obligation_id"] for p in plan["pending_obligations"] if p["blocking_current_delivery"])
    invalid_inputs = sorted(t["task_id"] for t in scope["task_input_set_digests"] if not t["valid_input_set"])
    expected_closable = not open_current and not scope["blocking_gaps"] and not blocking_pending and not invalid_inputs
    if scope["scope_closable"] != expected_closable or (scope["scope_status"] == "executable_ready") != expected_closable:
        raise _owner._err(_owner.codec.ReasonCode.CONFLICT,
                   "scope_closable/scope_status never claim closure while current obligations are pending/blocked, "
                   "blocking pending work remains or the task InputSet is invalid",
                   {"scope_closable": scope["scope_closable"], "scope_status": scope["scope_status"],
                    "open_current": open_current, "blocking_pending": blocking_pending,
                    "invalid_input_sets": invalid_inputs}, stage=_owner.codec.Stage.SCHEMA)
    expected_pending = sorted(oid for oid, o in obligations.items() if o["status"] in _owner.OPEN_STATUSES
                              or (o["status"] == "tracked_future" and o["evidence_level"] != "manual"))
    actual_pending = sorted(p["obligation_id"] for p in plan["pending_obligations"])
    if expected_pending != actual_pending:
        raise _owner._bucket_mismatch(expected_pending, actual_pending, "pending_obligations")
    for item in plan["pending_obligations"]:
        rec = obligations[item["obligation_id"]]
        if (item["tier"], item["status"], item["blocking_current_delivery"]) != \
                (rec["tier"], rec["status"], rec["blocking_current_delivery"]):
            raise _owner._bucket_mismatch([rec["tier"], rec["status"]], [item["tier"], item["status"]], "pending_obligations")
    expected_exec = sorted(oid for oid, o in obligations.items() if o["tier"] in _owner.CURRENT_TIERS
                           and o["status"] == "ready_to_execute")
    actual_exec = sorted({t["obligation_id"] for t in plan["executable_tests"]})
    if expected_exec != actual_exec or any(t["tier"] != obligations[t["obligation_id"]]["tier"]
                                           for t in plan["executable_tests"]):
        raise _owner._bucket_mismatch(expected_exec, actual_exec, "executable_tests")
    expected_manual = sorted(oid for oid, o in obligations.items() if oid.startswith("manual:")
                             or (oid.startswith("other_verification:") and o["tier"] in _owner.CURRENT_TIERS
                                 and o["status"] == "manual_required"))
    actual_manual = sorted(m["manual_id"] for m in plan["manual_obligations"])
    if expected_manual != actual_manual or any(m["tier"] != obligations[m["manual_id"]]["tier"]
                                               for m in plan["manual_obligations"]):
        raise _owner._bucket_mismatch(expected_manual, actual_manual, "manual_obligations")
    actual_other = sorted(o["obligation_id"] for o in plan["other_verification_obligations"])
    required_other = sorted(oid for oid, o in obligations.items() if oid.startswith("other_verification:")
                            or o["execution_kind"] == "other_verification")
    if not set(required_other) <= set(actual_other) or not set(actual_other) <= set(obligations):
        raise _owner._bucket_mismatch(required_other, actual_other, "other_verification_obligations")
    for item in plan["other_verification_obligations"]:
        rec = obligations[item["obligation_id"]]
        if (item["tier"], item["status"]) != (rec["tier"], rec["status"]):
            raise _owner._bucket_mismatch([rec["tier"], rec["status"]], [item["tier"], item["status"]],
                                   "other_verification_obligations")
    binding = scope["impact_binding"]
    if _owner.codec.canonical_digest({"partition_digests": binding["partition_digests"]}) != binding["impact_input_digest"]:
        raise _owner._err(_owner.codec.ReasonCode.DIGEST_MISMATCH, "impact_input_digest matches partition_digests",
                   binding["impact_input_digest"], stage=_owner.codec.Stage.SCHEMA)


def build_verification_scope(
    _owner, root: Any, *, change_roots: Any, impact_proof: Any, in_scope_task_ids: Any,
    in_scope_plan_ids: Any, in_scope_flow_ids: Any, manifest_paths: Any,
    cumulative_baseline_manifests: Any, scope_delta: Any, operation: str, report_path: str | None,
    events_log_path: str | None,
) -> dict[str, Any]:
    """Build a sealed, schema-valid three-tier VerificationScope without mutating repository state."""
    started = _owner.time.monotonic()
    report = events = None
    try:
        root_path = _owner.closure._validate_root(root)
        operation = _owner.closure._validate_operation(operation)
        report, events = _owner.closure._validate_outputs(root_path, report_path, events_log_path)
        delta_doc, delta_path = _owner._load_delta(root_path, scope_delta)
        result = _owner._build_scope(
            root_path, change_roots=list(change_roots) if type(change_roots) in (list, tuple) else change_roots,
            impact_proof=impact_proof, impact_manifest_paths=None, tasks=_owner._normalize_tasks(in_scope_task_ids),
            plans=_owner._normalize_ids(in_scope_plan_ids, "plan id"), flows=_owner._normalize_ids(in_scope_flow_ids, "flow id"),
            manifests=_owner._normalize_manifests(root_path, manifest_paths, "manifest"),
            cumulative=_owner._normalize_manifests(root_path, cumulative_baseline_manifests, "cumulative manifest"),
            delta=delta_doc, operation=operation, delta_path=delta_path)
        return _owner._finish(result, report, events, started)
    except _owner.codec.CodecError as err:
        payload = _owner._blocked(err.diagnostic.to_dict(), operation, started)
    except (ValueError, OSError) as exc:
        payload = _owner._blocked(_owner.closure._io_diag(exc), operation, started)
    return _owner._finish(payload, None, events, started)


def validate_verification_scope(_owner, root: Any, scope_or_path: Any) -> dict[str, Any]:
    """Validate schema, invariants and the cryptographic scope_id of a generated or loaded scope."""
    started = _owner.time.monotonic()
    try:
        root_path = _owner.closure._validate_root(root)
        scope = _owner._check_scope(_owner._load_scope(root_path, scope_or_path))
    except _owner.codec.CodecError as err:
        return _owner._blocked(err.diagnostic.to_dict(), "validate_verification_scope", started, _owner.VALIDATION_SCHEMA)
    except (ValueError, OSError) as exc:
        return _owner._blocked(_owner.closure._io_diag(exc), "validate_verification_scope", started, _owner.VALIDATION_SCHEMA)
    return {
        "schema_version": _owner.VALIDATION_SCHEMA,
        "ok": True,
        "status": "valid",
        "valid": True,
        "operation": "validate_verification_scope",
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "scope_id": scope["scope_id"],
        "scope_status": scope["scope_status"],
        "scope_closable": scope["scope_closable"],
        "diagnostics": [],
        "report_path": None,
        "metrics": {"active_elapsed_seconds": _owner._elapsed(started)},
        **_owner.INVARIANT_FLAGS,
    }
