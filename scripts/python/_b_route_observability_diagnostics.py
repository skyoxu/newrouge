"""Observability diagnostics."""

from __future__ import annotations

from typing import Any


def _map_nonstandard_reason_code(_owner, raw_code, err_hint):
    if raw_code in _owner._REASON_VALUES:
        mapped_code = raw_code
    elif "budget" in raw_code or "budget_exhausted" in err_hint:
        mapped_code = _owner.codec.ReasonCode.BUDGET_EXHAUSTED.value
    elif any(k in raw_code or k in err_hint for k in _owner._EXECUTION_FAULT_KEYWORDS):
        mapped_code = _owner.codec.ReasonCode.DEPENDENCY_UNAVAILABLE.value
    elif "unknown_schema" in raw_code or "schema_version" in raw_code:
        mapped_code = _owner.codec.ReasonCode.UNKNOWN_SCHEMA.value
    elif "missing_proof" in raw_code or "unprovable" in raw_code:
        mapped_code = _owner.codec.ReasonCode.IDENTITY_UNPROVABLE.value
    elif "corrupt" in raw_code or "invalid_json" in raw_code:
        mapped_code = _owner.codec.ReasonCode.INVALID_JSON.value
    elif "digest" in raw_code:
        mapped_code = _owner.codec.ReasonCode.DIGEST_MISMATCH.value
    elif "stale" in raw_code or "drift" in raw_code or "epoch" in raw_code or "revoked" in raw_code:
        mapped_code = _owner.codec.ReasonCode.INPUT_STALE.value
    elif "pending" in raw_code:
        mapped_code = _owner.codec.ReasonCode.PENDING.value
    elif "missing" in raw_code or "not_found" in raw_code or "governance" in raw_code:
        mapped_code = _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING.value
    elif "semantic" in raw_code or "semantic" in err_hint:
        mapped_code = _owner.codec.ReasonCode.SEMANTIC_ERROR.value
    else:
        mapped_code = _owner.codec.ReasonCode.CONFLICT.value
    return mapped_code


def classify_diagnostic_category(
    _owner,
    reason_code: str,
    *,
    explicit_category: str | None,
    expected: Any,
    actual: Any,
    producer_error_type: str | None,
) -> str:
    """Derive deterministic diagnostic_category strictly from authoritative ReasonCode/error origin."""
    if explicit_category in _owner.DIAGNOSTIC_CATEGORIES:
        if reason_code == _owner.codec.ReasonCode.DEPENDENCY_UNAVAILABLE.value and explicit_category == "semantic":
            return "execution_fault"
        return explicit_category
    if reason_code == _owner.codec.ReasonCode.BUDGET_EXHAUSTED.value:
        return "budget"
    if reason_code == _owner.codec.ReasonCode.DEPENDENCY_UNAVAILABLE.value:
        return "execution_fault"
    if producer_error_type:
        low = str(producer_error_type).lower()
        if any(k in low for k in _owner._EXECUTION_FAULT_KEYWORDS):
            return "execution_fault"
        if "budget" in low:
            return "budget"
    blob = f"{expected!r} {actual!r}".lower()
    if reason_code != _owner.codec.ReasonCode.SEMANTIC_ERROR.value and any(k in blob for k in _owner._EXECUTION_FAULT_KEYWORDS):
        return "execution_fault"
    return _owner._REASON_TO_CATEGORY.get(reason_code, "conflict")


def normalize_unified_diagnostic(
    _owner,
    value: Any,
    *,
    default_entity: Any,
    default_resume_ref: str | None,
    original_locator: dict[str, Any] | None,
    explicit_category: str | None,
    producer_error_type: str | None,
) -> dict[str, Any]:
    """Preserve a valid six-field Diagnostic verbatim and derive diagnostic_category strictly from ReasonCode/origin."""
    if (isinstance(value, dict)
            and all(key in value for key in _owner._DIAG_SIX_KEYS)
            and value.get("reason_code") in _owner._REASON_VALUES
            and (value.get("stage") is None or value.get("stage") in _owner._STAGE_VALUES)
            and (value.get("entity_id") is None or type(value.get("entity_id")) is str)
            and (value.get("resume_ref") is None or type(value.get("resume_ref")) is str)):
        rc = value["reason_code"]
        # NEVER trust raw diagnostic_category strings from untrusted disk artifacts!
        cat = _owner.classify_diagnostic_category(
            rc,
            explicit_category=explicit_category,
            expected=value.get("expected"),
            actual=value.get("actual"),
            producer_error_type=producer_error_type,
        )
        return {
            "reason_code": rc,
            "stage": value["stage"],
            "entity_id": value["entity_id"],
            "expected": value["expected"],
            "actual": value["actual"],
            "resume_ref": value["resume_ref"],
            "diagnostic_category": cat,
            "original_locator": original_locator,
        }
    # Map non-standard producer error strings/dicts without rewriting execution faults as semantic.
    raw_code = ""
    raw_actual: Any = value
    raw_expected: Any = "valid B-route governance/execution artifact"
    raw_entity = None if default_entity is None else str(default_entity)
    raw_resume = default_resume_ref
    raw_stage: str | None = _owner.codec.Stage.TARGET.value
    err_hint = producer_error_type or ""
    if isinstance(value, dict):
        raw_code = str(value.get("reason_code") or value.get("error_code") or value.get("code") or "").strip().lower()
        err_hint = str(value.get("error_type") or value.get("fault_type") or err_hint).strip().lower()
        if value.get("stage") in _owner._STAGE_VALUES:
            raw_stage = value["stage"]
        elif value.get("stage") is None and "stage" in value:
            raw_stage = None
        if isinstance(value.get("entity_id"), str):
            raw_entity = value["entity_id"]
        if isinstance(value.get("resume_ref"), str):
            raw_resume = value["resume_ref"]
        if "expected" in value:
            raw_expected = value["expected"]
        if "actual" in value:
            raw_actual = value["actual"]
    elif isinstance(value, str):
        raw_code = value.strip().lower()
    mapped_code = _map_nonstandard_reason_code(_owner, raw_code, err_hint)
    cat = _owner.classify_diagnostic_category(
        mapped_code,
        explicit_category=explicit_category,
        expected=raw_expected,
        actual=raw_actual,
        producer_error_type=err_hint or raw_code,
    )
    return {
        "reason_code": mapped_code,
        "stage": raw_stage,
        "entity_id": raw_entity,
        "expected": raw_expected,
        "actual": raw_actual,
        "resume_ref": raw_resume,
        "diagnostic_category": cat,
        "original_locator": original_locator,
    }


def _make_diag(
    _owner,
    code: codec.ReasonCode,
    stage: codec.Stage | None,
    entity_id: Any,
    expected: Any,
    actual: Any,
    resume_ref: str | None,
    *,
    original_locator: dict[str, Any] | None,
    explicit_category: str | None,
) -> dict[str, Any]:
    rc = code.value
    return {
        "reason_code": rc,
        "stage": stage.value if stage is not None else None,
        "entity_id": None if entity_id is None else str(entity_id),
        "expected": expected,
        "actual": actual,
        "resume_ref": resume_ref,
        "diagnostic_category": _owner.classify_diagnostic_category(
            rc, explicit_category=explicit_category, expected=expected, actual=actual,
        ),
        "original_locator": original_locator,
    }
