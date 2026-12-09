"""Input set diagnostics."""

from __future__ import annotations

from typing import Any


def _diag(
    _owner,
    code: codec.ReasonCode,
    *,
    stage: codec.Stage,
    entity_id: str | None,
    expected: Any,
    actual: Any,
    resume_ref: str | None,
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
    _owner,
    code: codec.ReasonCode,
    *,
    stage: codec.Stage,
    entity_id: str | None,
    expected: Any,
    actual: Any,
    resume_ref: str | None,
) -> None:
    raise _owner.codec.CodecError(
        _owner.codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref)
    )


def _earliest_stage(_owner, stages: list[str | None]) -> str | None:
    valid = [s for s in stages if s in _owner.STAGE_RANK]
    if not valid:
        return None
    return min(valid, key=lambda s: _owner.STAGE_RANK[s])


def _stage_for_path(_owner, path_value: str | None) -> str | None:
    if type(path_value) is not str or not path_value:
        return None
    norm = path_value.replace("\\", "/").rstrip("/").casefold()
    if (
        norm == "docs/gdd"
        or norm.startswith("docs/gdd/")
        or norm == "docs/prd"
        or norm.startswith("docs/prd/")
        or norm == "docs/workflows/chapter3-source-set.json"
        or "source-manifest" in norm
        or "source-blocks" in norm
    ):
        return "3A"
    if norm == "docs/planning/b-route/plans" or norm.startswith("docs/planning/b-route/plans/"):
        return "3B"
    if (
        norm == ".taskmaster/tasks"
        or norm.startswith(".taskmaster/tasks/")
        or norm == "docs/planning/b-route/task-origins.v1.json"
    ):
        return "3C"
    if (
        norm == "game.core/contracts"
        or norm.startswith("game.core/contracts/")
        or norm == "docs/adr"
        or norm.startswith("docs/adr/")
        or norm == "docs/architecture/overlays"
        or norm.startswith("docs/architecture/overlays/")
        or norm == "docs/planning/b-route/bindings"
        or norm.startswith("docs/planning/b-route/bindings/")
    ):
        return "4"
    if (
        norm == "docs/testing/mvg"
        or norm.startswith("docs/testing/mvg/")
        or norm == "docs/planning/b-route/policy.v1.json"
        or norm == "docs/testing"
        or norm.startswith("docs/testing/")
    ):
        return "5"
    return None


def _stage_for_diag(_owner, diag: dict[str, Any] | None) -> str | None:
    if type(diag) is not dict:
        return None
    direct = _owner._stage_for_path(diag.get("resume_ref"))
    if direct is not None:
        return direct
    for field in ("expected", "actual"):
        val = diag.get(field)
        if type(val) is str:
            st = _owner._stage_for_path(val)
            if st is not None:
                return st
        elif type(val) is dict:
            for key in ("path", "ref"):
                st = _owner._stage_for_path(val.get(key))
                if st is not None:
                    return st
            nested = val.get("value")
            if type(nested) is dict:
                for key in ("path", "ref"):
                    st = _owner._stage_for_path(nested.get(key))
                    if st is not None:
                        return st
    return None
