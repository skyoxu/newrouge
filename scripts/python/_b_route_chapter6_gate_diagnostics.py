"""Chapter6 gate diagnostics."""

from __future__ import annotations

from typing import Any


def _diag(
    _owner, code: codec.ReasonCode, *, stage: codec.Stage, entity_id: str | None, expected: Any,
    actual: Any, resume_ref: str | None,
) -> dict[str, Any]:
    return _owner.codec.Diagnostic(
        code,
        stage,
        entity_id,
        expected,
        actual,
        resume_ref,
    ).to_dict()


def _fail(
    _owner, code: codec.ReasonCode, *, stage: codec.Stage, entity_id: str | None, expected: Any,
    actual: Any, resume_ref: str | None,
) -> None:
    raise _owner.codec.CodecError(
        _owner.codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref)
    )


def _earliest_stage(_owner, stages: list[str | None]) -> str | None:
    valid = [s for s in stages if s in _owner.STAGE_RANK]
    if not valid:
        return None
    return min(valid, key=lambda s: _owner.STAGE_RANK[s])


def _extract_return_stage_from_diag(_owner, diag: dict[str, Any], default: str) -> str:
    extracted = _owner.ch5_b._extract_return_stage_from_diag(diag)
    if extracted in _owner.STAGE_RANK:
        return extracted
    resume = str(diag.get("resume_ref") or "").replace("\\", "/").casefold()
    if "source" in resume or "ledger" in resume or "b-route-source-audit" in resume:
        return "3A"
    if "docs/planning/b-route/plans/" in resume:
        return "3B"
    if ".taskmaster/tasks/" in resume or "task-origins.v1.json" in resume:
        return "3C"
    if "game.core/contracts/" in resume or "docs/adr/" in resume or "docs/architecture/overlays/" in resume:
        return "4"
    if "docs/testing/mvg/" in resume or "docs/planning/b-route/bindings/" in resume or "chapter5/" in resume:
        return "5"
    code = str(diag.get("reason_code") or "")
    if code in (_owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING.value, _owner.codec.ReasonCode.PENDING.value):
        return "3C"
    return default
