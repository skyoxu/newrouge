"""Task preview diagnostic tags."""

from __future__ import annotations

from typing import Any


def _tag_diagnostic(
    _owner, diagnostic: codec.Diagnostic | dict[str, Any], *, owning_stage: str,
    entity_id: str | None, resume_ref: str | None, path: str | None,
) -> dict[str, Any]:
    raw = diagnostic.to_dict() if isinstance(diagnostic, _owner.codec.Diagnostic) else dict(diagnostic)
    expected = raw.get("expected")
    actual = raw.get("actual")
    if isinstance(expected, dict):
        expected = {**expected, "owning_stage": expected.get("owning_stage", owning_stage)}
        if path and "path" not in expected:
            expected["path"] = path
    else:
        expected = {"owning_stage": owning_stage, "path": path, "value": expected}
    if isinstance(actual, dict):
        actual = {**actual, "owning_stage": actual.get("owning_stage", owning_stage)}
        if path and "path" not in actual:
            actual["path"] = path
    else:
        actual = {"owning_stage": owning_stage, "path": path, "value": actual}
    return {
        "reason_code": raw.get("reason_code", _owner.codec.ReasonCode.IDENTITY_UNPROVABLE.value),
        "stage": raw.get("stage", _owner.codec.Stage.BUNDLE.value),
        "entity_id": raw.get("entity_id") or (str(entity_id) if entity_id is not None else None),
        "expected": expected,
        "actual": actual,
        "resume_ref": raw.get("resume_ref") or resume_ref or path,
    }
