"""Exit io and leases."""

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


def _safe_read_bytes(_owner, root: Path, rel: str, *, optional: bool) -> tuple[bytes | None, dict[str, Any] | None]:
    try:
        path = _owner.journal._operation_path(root, rel)
    except _owner.codec.CodecError as err:
        return None, err.diagnostic.to_dict()
    if optional and not _owner.os.path.lexists(path):
        return None, None
    try:
        raw = _owner.codec.read_reference_bytes(root, rel)
        return raw, None
    except _owner.codec.CodecError as err:
        return None, err.diagnostic.to_dict()
    except OSError as err:
        return None, _owner._diag(
            _owner.codec.ReasonCode.READ_ERROR,
            _owner.codec.Stage.PATH,
            rel,
            "readable repository file",
            str(err)[:200],
            rel,
        )


def _safe_read_json(_owner, root: Path, rel: str, *, optional: bool) -> tuple[bytes | None, Any, dict[str, Any] | None]:
    raw, err = _owner._safe_read_bytes(root, rel, optional=optional)
    if err is not None:
        return None, None, err
    if raw is None:
        return None, None, None
    try:
        doc = _owner.codec.strict_json_loads(raw)
        return raw, doc, None
    except _owner.codec.CodecError as exc:
        d = exc.diagnostic.to_dict()
        if not d.get("resume_ref"):
            d["resume_ref"] = rel
        if not d.get("entity_id"):
            d["entity_id"] = rel
        return raw, None, d


def _normalize_ref_path(_owner, value: str) -> str:
    return value.partition("#")[0]


def _validate_formal_record(_owner, data: bytes | str | dict[str, Any], *, path: str, expected_schema: str | None) -> records.RecordValidation:
    checked = _owner.records.validate_record(data, path=path)
    if not checked.ok:
        raise _owner.codec.CodecError(checked.diagnostic)
    if expected_schema is not None:
        doc = _owner.codec.strict_json_loads(data) if isinstance(data, (bytes, str)) else data
        if not isinstance(doc, dict) or doc.get("schema_version") != expected_schema:
            raise _owner.codec.CodecError(_owner.codec.Diagnostic(
                _owner.codec.ReasonCode.SCHEMA_MISMATCH,
                _owner.codec.Stage.SCHEMA,
                path,
                expected_schema,
                doc.get("schema_version") if isinstance(doc, dict) else type(doc).__name__,
                path,
            ))
    return checked


def _lease_scopes(_owner, root: Path) -> tuple[str, ...]:
    readable_task_ids: set[int] = set()
    head_scopes: set[str] = set()

    _, m_doc, m_err = _owner._safe_read_json(root, _owner.TRIPLET["master"], optional=True)
    if m_err is None and isinstance(m_doc, dict) and isinstance((m_doc.get("master") or {}).get("tasks"), list):
        for row in m_doc["master"]["tasks"]:
            if isinstance(row, dict) and type(row.get("id")) is int and row["id"] >= 1:
                readable_task_ids.add(row["id"])

    _, o_doc, o_err = _owner._safe_read_json(root, _owner.ORIGINS_PATH, optional=True)
    if o_err is None and isinstance(o_doc, dict) and isinstance(o_doc.get("tasks"), list):
        for row in o_doc["tasks"]:
            if isinstance(row, dict) and type(row.get("task_id")) is int and row["task_id"] >= 1:
                readable_task_ids.add(row["task_id"])

    _, c_doc, c_err = _owner._safe_read_json(root, _owner.CATALOG_PATH, optional=True)
    if c_err is None and isinstance(c_doc, dict):
        if isinstance(c_doc.get("task_index"), list):
            for row in c_doc["task_index"]:
                if isinstance(row, dict) and type(row.get("task_id")) is int and row["task_id"] >= 1:
                    readable_task_ids.add(row["task_id"])
        if isinstance(c_doc.get("scope_heads"), list):
            for head in c_doc["scope_heads"]:
                if isinstance(head, dict):
                    sid = head.get("scope_id")
                    if (
                        type(sid) is str
                        and _owner.op_scope._SCOPE.fullmatch(sid) is not None
                        and sid != _owner.op_scope.WRITER_SCOPE
                    ):
                        head_scopes.add(sid)

    resource_scope_ids = _owner.op_scope.resource_scopes(
        target_paths=(_owner.POLICY_PATH, _owner.CATALOG_PATH, _owner.ORIGINS_PATH, *_owner.TRIPLET.values()),
        task_ids=tuple(sorted(readable_task_ids)),
    )
    return tuple(sorted({_owner.POLICY_TARGET_SCOPE, *resource_scope_ids, *head_scopes}))
