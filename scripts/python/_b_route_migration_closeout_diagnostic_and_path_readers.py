"""Diagnostic and path readers."""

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


def _read_bytes(_owner, root: Path, relative: str, *, optional: bool) -> bytes | None:
    path = _owner.journal._operation_path(root, relative)
    if optional and not _owner.os.path.lexists(path):
        return None
    return _owner.codec.read_reference_bytes(root, relative)


def _read_json(_owner, root: Path, relative: str, *, optional: bool) -> tuple[bytes | None, Any]:
    raw = _owner._read_bytes(root, relative, optional=optional)
    if raw is None:
        return None, None
    return raw, _owner.codec.strict_json_loads(raw)


def _protected_live_snapshot(_owner, root: Path) -> dict[str, str | None]:
    snap: dict[str, str | None] = {}
    for rel in (
        _owner.POLICY_PATH,
        _owner.ORIGINS_PATH,
        _owner.CATALOG_PATH,
        _owner.SWITCH_RECORD_PATH,
        _owner.REWARD_EVIDENCE_PATH,
        _owner.CLOSEOUT_SUMMARY_PATH,
        _owner.SPRINT_STATUS_PATH,
        "workflow.md",
        *_owner.a_exit_gate.TRIPLET.values(),
        *_owner.PROTECTED_KNOWLEDGE_POINTERS,
    ):
        raw = _owner._read_bytes(root, rel, optional=True)
        snap[rel] = _owner.codec.raw_digest(raw) if raw is not None else None
    return snap


def _is_closeout_reserved_report_path(_owner, cleaned: str) -> bool:
    folded = cleaned.replace("\\", "/").casefold()
    if _owner.a_exit_gate._is_gate_reserved_report_path(cleaned):
        return True
    for pref in _owner.CLOSEOUT_RESERVED_PREFIXES:
        p = pref.rstrip("/").casefold()
        if folded == p or folded.startswith(p + "/"):
            return True
    if folded.startswith("logs/ci/b-route-source") or "/b-route-source" in folded:
        return True
    parts = folded.split("/")
    if len(parts) >= 4 and parts[0] == "logs" and parts[1] == "ci":
        sub = parts[3]
        if sub == "b-route-protection" or sub.startswith("b-route-source"):
            return True
    return False
