"""Defect routing diagnostics."""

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


def _earliest_stage(_owner, stages: list[str | None], default: str | None) -> str | None:
    valid = [s for s in stages if s in _owner.STAGE_RANK]
    if not valid:
        return default
    return min(valid, key=lambda s: _owner.STAGE_RANK[s])


def _norm_rel(_owner, raw: str) -> str:
    s = str(raw or "").strip().replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    while "//" in s:
        s = s.replace("//", "/")
    return s
