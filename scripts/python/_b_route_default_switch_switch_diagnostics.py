"""Switch diagnostics."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _diag(_owner, code: codec.ReasonCode, stage: codec.Stage, entity_id: str | None, expected: Any, actual: Any, resume_ref: str | None) -> dict[str, Any]:
    return _owner.codec.Diagnostic(
        code,
        stage,
        entity_id,
        expected,
        actual,
        resume_ref,
    ).to_dict()


def _fail(_owner, code: codec.ReasonCode, expected: Any, actual: Any, *, entity_id: str | None, resume_ref: str | None, stage: codec.Stage) -> None:
    raise _owner.codec.CodecError(_owner.codec.Diagnostic(
        code,
        stage,
        entity_id,
        expected,
        actual,
        resume_ref,
    ))


def _require(_owner, condition: bool, expected: Any, actual: Any, code: codec.ReasonCode, *, entity_id: str | None, resume_ref: str | None, stage: codec.Stage) -> None:
    if not condition:
        _owner._fail(code, expected, actual, entity_id=entity_id, resume_ref=resume_ref, stage=stage)


def _read_bytes(_owner, root: Path, relative: str, *, optional: bool) -> bytes | None:
    path = _owner.journal._operation_path(root, relative)
    if optional and not path.exists():
        return None
    return _owner.codec.read_reference_bytes(root, relative)


def _read_json(_owner, root: Path, relative: str, *, optional: bool) -> tuple[bytes | None, Any]:
    raw = _owner._read_bytes(root, relative, optional=optional)
    if raw is None:
        return None, None
    return raw, _owner.codec.strict_json_loads(raw)


def _pointer_snapshot(_owner, root: Path) -> dict[str, str | None]:
    snap: dict[str, str | None] = {}
    for rel in _owner.PROTECTED_KNOWLEDGE_POINTERS:
        raw = _owner._read_bytes(root, rel, optional=True)
        snap[rel] = _owner.codec.raw_digest(raw) if raw is not None else None
    return snap


def _governance_snapshot(_owner, root: Path) -> dict[str, str | None]:
    snap: dict[str, str | None] = {}
    for rel in (_owner.POLICY_PATH, _owner.ORIGINS_PATH, _owner.CATALOG_PATH, _owner.SWITCH_COMMIT_PATH, _owner.SWITCH_RECORD_PATH):
        raw = _owner._read_bytes(root, rel, optional=True)
        snap[rel] = _owner.codec.raw_digest(raw) if raw is not None else None
    snap.update(_owner._pointer_snapshot(root))
    return snap
