"""Normalize slice diagnostics and identifiers."""

from __future__ import annotations

from typing import Any


def _norm_rel(m, raw: str) -> str:
    """Normalize repository-relative POSIX path without stripping leading dots like .taskmaster."""
    s = str(raw or "").strip().replace("\\", "/")
    while s.startswith("./"):
        s = s.removeprefix("./")
    while "//" in s:
        s = s.replace("//", "/")
    return s


def _diag(
    m,
    code: codec.ReasonCode,
    *,
    stage: codec.Stage,
    entity_id: str | None,
    expected: Any,
    actual: Any,
    resume_ref: str | None,
) -> dict[str, Any]:
    return m.codec.Diagnostic(
        code,
        stage,
        entity_id,
        expected,
        actual,
        resume_ref,
    ).to_dict()


def _earliest_stage(m, stages: list[str | None], default: str | None) -> str | None:
    valid = [s for s in stages if s in m.STAGE_RANK]
    if not valid:
        return default
    return min(valid, key=lambda s: m.STAGE_RANK[s])


def _tokens(m, text: str) -> set[str]:
    words = m.re.findall(r"[A-Za-z0-9]+", str(text or "").lower())
    return {w for w in words if len(w) > 2 and w not in m._STOPWORDS}


def _strict_nonneg_int(m, val: Any, *, default: int | None) -> int | None:
    if val is None:
        return default
    if type(val) is not int or val < 0:
        return None
    return val
