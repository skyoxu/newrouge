"""Stage5 obligations diagnostics."""

from __future__ import annotations

from typing import Any


def _checkpoint(_owner, name: str) -> None:
    """Fault-test seam only; no environment switch or production skip path."""


def _fail(
    _owner, code: codec.ReasonCode, expected: Any, actual: Any, *, entity_id: str | None,
    resume_ref: str | None, stage: codec.Stage, return_stage: str | None,
) -> None:
    actual_payload = actual
    if return_stage is not None:
        if type(actual) is dict:
            actual_payload = {**actual, "return_stage": return_stage}
        else:
            actual_payload = {
                "return_stage": return_stage,
                "entity_id": entity_id,
                "detail": actual,
            }
    raise _owner.codec.CodecError(
        _owner.codec.Diagnostic(code, stage, entity_id, expected, actual_payload, resume_ref)
    )


def _require(
    _owner, condition: Any, expected: Any, actual: Any, code: codec.ReasonCode, *,
    entity_id: str | None, resume_ref: str | None, stage: codec.Stage, return_stage: str | None,
) -> None:
    if not condition:
        _owner._fail(
            code,
            expected,
            actual,
            entity_id=entity_id,
            resume_ref=resume_ref,
            stage=stage,
            return_stage=return_stage,
        )


def extract_mismatch_attribution(_owner, diagnostic: dict[str, Any]) -> dict[str, Any] | None:
    """Extract return_stage (3A|3B|3C|4|5) and offending entity from a 6-field Diagnostic dict."""
    actual = diagnostic.get("actual")
    if type(actual) is dict and actual.get("return_stage") in ("3A", "3B", "3C", "4", "5"):
        return {
            "return_stage": actual["return_stage"],
            "entity_id": diagnostic.get("entity_id") or actual.get("entity_id"),
            "reason_code": diagnostic.get("reason_code"),
            "resume_ref": diagnostic.get("resume_ref"),
        }
    return None


def _validate_file_id(_owner, value: Any, label: str) -> str:
    _owner._require(
        type(value) is str
        and _owner._FILE_ID_RE.fullmatch(value) is not None
        and value.split(".", 1)[0].upper() not in _owner._WIN_RESERVED,
        f"portable FileId for {label}",
        value,
        _owner.codec.ReasonCode.INVALID_ARGUMENT,
        stage=_owner.codec.Stage.PATH,
    )
    _owner.codec.validate_business_id(value)
    return value
