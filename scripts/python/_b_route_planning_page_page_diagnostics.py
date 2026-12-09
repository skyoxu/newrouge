"""Planning page page diagnostics."""

from __future__ import annotations

from typing import Any


def _diag(
    _owner, code: codec.ReasonCode, stage: codec.Stage | None, entity: Any, expected: Any,
    actual: Any, resume_ref: str | None,
) -> dict[str, Any]:
    return _owner.codec.Diagnostic(code, stage, None if entity is None else str(entity), expected, actual,
                            resume_ref).to_dict()


def _error(
    _owner, code: codec.ReasonCode, stage: codec.Stage, entity: Any, expected: Any, actual: Any,
    resume_ref: str | None,
) -> codec.CodecError:
    return _owner.codec.CodecError(_owner.codec.Diagnostic(code, stage, None if entity is None else str(entity),
                                             expected, actual, resume_ref))


def normalize_diagnostic(_owner, value: Any, *, entity: Any, resume_ref: str | None) -> dict[str, Any]:
    """Keep a valid six-field Diagnostic verbatim; wrap anything else without reinterpreting it."""
    if (isinstance(value, dict) and all(key in value for key in _owner._DIAG_KEYS)
            and value.get("reason_code") in _owner._REASON_VALUES
            and (value.get("stage") is None or value.get("stage") in _owner._STAGE_VALUES)
            and (value.get("entity_id") is None or type(value.get("entity_id")) is str)
            and (value.get("resume_ref") is None or type(value.get("resume_ref")) is str)):
        return {key: value[key] for key in _owner._DIAG_KEYS}
    actual = value if isinstance(value, (str, int, float, bool)) or value is None else _owner.json.dumps(
        value, ensure_ascii=True, default=str)[:2000]
    return _owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.TARGET, entity,
                 "six-field codec Diagnostic from the owning service", actual, resume_ref)


def _normalize_all(_owner, values: Any, *, entity: Any, resume_ref: str | None) -> list[dict[str, Any]]:
    if not isinstance(values, list):
        return []
    return [_owner.normalize_diagnostic(item, entity=entity, resume_ref=resume_ref) for item in values]
