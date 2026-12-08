"""Read and compare persisted Chapter 5 artifacts."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def verify_b_route_chapter5_readiness(
    m,
    root: Path | str,
    *,
    task_id: Any,
    readiness_path: Path | str | None,
    reconciliation_path: Path | str | None,
    operation: str | None,
    lock_mode: str,
    _preverified_origin: dict[str, Any] | None,
    _preverified_live_iset: dict[str, Any] | None,
) -> dict[str, Any]:
    """Read-only verify persisted B-route Chapter 5 readiness & InputSet freshness."""
    started = m.time.monotonic()
    validated_tid: int | None = None
    validated_op: str | None = None
    try:
        root_path = m.task_resolver._validate_root(Path(root))
        validated_tid = m.codec.validate_task_id(task_id)
        validated_op = m.task_resolver._validate_operation(operation)
        validated_lock = m.input_set._validate_lock_mode(lock_mode)
        if readiness_path is not None:
            rdy_file, rdy_rel = m._validate_log_path(root_path, readiness_path, require_logs=False)
        else:
            rdy_file, rdy_rel = m._validate_log_path(
                root_path, (m.DEFAULT_READINESS_DIR / f"task-{validated_tid}.json").as_posix(), require_logs=False
            )
    except m.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        if d.get("entity_id") is None and validated_tid is not None:
            d["entity_id"] = str(validated_tid)
        return m._blocked_response(
            task_id=validated_tid,
            operation=validated_op,
            diagnostics=[d],
            return_stage=m._extract_return_stage_from_diag(d),
            started=started,
            extra={"fresh": False, "reason": "invalid_arguments", "invalidated_items": []},
        )

    return _verify_readiness_from_paths(m,
        root_path, validated_tid, validated_op, validated_lock, rdy_file, rdy_rel, reconciliation_path, started,
        _preverified_origin, _preverified_live_iset,
    )


def validate_b_route_readiness_freshness(m, root: Path, *, task_id: str, reconciliation: dict[str, Any], readiness: dict[str, Any]) -> tuple[bool, str]:
    """Bridge for chapter5_semantic_reconciliation.validate_chapter5_evidence_freshness."""
    root_path = Path(root).resolve()
    tid_str = m._canonical_task_id_str(task_id)
    if m._POS_INT_RE.fullmatch(tid_str) is None:
        return False, "b_route_task_id_invalid:return_stage=5"
    rec_doc = reconciliation
    if (
        (not rec_doc or type(rec_doc) is not dict)
        and type(readiness) is dict
        and type(readiness.get("reconciliation_path")) is str
        and readiness["reconciliation_path"].strip()
    ):
        try:
            rec_file, _rec_rel = m._validate_log_path(root_path, readiness["reconciliation_path"], require_logs=True)
            if rec_file.is_file():
                loaded = m.codec.strict_json_loads(rec_file.read_bytes())
                if type(loaded) is dict:
                    rec_doc = loaded
        except (m.codec.CodecError, OSError):
            return False, "b_route_reconciliation_path_invalid:return_stage=5"
    verified = m._verify_loaded_b_route_artifacts(
        root_path,
        task_id=int(tid_str),
        reconciliation=rec_doc,
        readiness=readiness,
        lock_mode="none",
    )
    if verified["ok"]:
        return True, "ready"
    rstage = verified.get("return_stage") or "5"
    reason = str(verified.get("reason") or "b_route_chapter5_readiness_blocked")
    return False, f"{reason}:return_stage={rstage}"


def _verify_readiness_from_paths(
    m,
    root_path: Path, validated_tid: int, validated_op: str | None, validated_lock: str,
    rdy_file: Path, rdy_rel: str, reconciliation_path: str | Path | None, started: float,
    _preverified_origin: dict[str, Any] | None, _preverified_live_iset: dict[str, Any] | None,
) -> dict[str, Any]:
    entity_id = str(validated_tid)

    def blocked(diagnostic, reason, *, stage="5", rec_rel=None):
        return m._blocked_response(
            task_id=validated_tid,
            operation=validated_op,
            diagnostics=[diagnostic],
            return_stage=stage,
            started=started,
            route="B",
            reconciliation_path=rec_rel,
            readiness_path=rdy_rel,
            extra={"fresh": False, "reason": reason, "invalidated_items": []},
        )

    readiness_doc, diagnostic, reason = _read_readiness_artifact(m, rdy_file, rdy_rel, entity_id, "readiness")
    if diagnostic is not None:
        return blocked(diagnostic, reason)
    try:
        rec_file, rec_rel = _resolve_reconciliation_path(m, root_path, validated_tid, reconciliation_path, readiness_doc)
    except m.codec.CodecError as err:
        diagnostic = err.diagnostic.to_dict()
        if diagnostic.get("entity_id") is None:
            diagnostic["entity_id"] = entity_id
        return blocked(diagnostic, "invalid_reconciliation_path", stage=m._extract_return_stage_from_diag(diagnostic))

    reconciliation_doc, diagnostic, reason = _read_readiness_artifact(m, rec_file, rec_rel, entity_id, "reconciliation")
    if diagnostic is not None:
        return blocked(diagnostic, reason, rec_rel=rec_rel)

    with m.commit.pass_cache_scope():
        result = m._verify_loaded_b_route_artifacts(
            root_path,
            task_id=validated_tid,
            reconciliation=reconciliation_doc,
            readiness=readiness_doc,
            operation=validated_op,
            lock_mode=validated_lock,
            _preverified_origin=_preverified_origin,
            _preverified_live_iset=_preverified_live_iset,
        )
    result["reconciliation_path"] = rec_rel
    result["readiness_path"] = rdy_rel
    if type(result.get("readiness_doc")) is dict:
        result["readiness_doc"].setdefault("reconciliation_path", rec_rel)
        result["readiness_doc"]["readiness_path"] = rdy_rel
    return result



def _resolve_reconciliation_path(
    m,
    root_path: Path, validated_tid: int, reconciliation_path: str | Path | None, readiness_doc: Any,
) -> tuple[Path, str]:
    if reconciliation_path is not None:
        return m._validate_log_path(root_path, reconciliation_path, require_logs=False)
    elif (
        type(readiness_doc) is dict
        and type(readiness_doc.get("reconciliation_path")) is str
        and readiness_doc["reconciliation_path"].strip()
    ):
        return m._validate_log_path(
            root_path, readiness_doc["reconciliation_path"], require_logs=True
        )
    else:
        return m._validate_log_path(
            root_path, (m.DEFAULT_RECONCILIATION_DIR / f"task-{validated_tid}.json").as_posix(), require_logs=False
        )



def _read_readiness_artifact(
    m,
    file: Path, rel: str, entity_id: str, kind: str,
) -> tuple[Any, dict[str, Any] | None, str | None]:
    if not file.is_file():
        diagnostic = m._diag(
            m.codec.ReasonCode.FILE_NOT_FOUND,
            stage=m.codec.Stage.PATH,
            entity_id=entity_id,
            expected={f"{kind}_path": rel, "return_stage": "5"},
            actual={"exists": False, "return_stage": "5"},
            resume_ref=rel,
        )
        return None, diagnostic, f"b_route_chapter5_{kind}_missing"
    try:
        return m.codec.strict_json_loads(file.read_bytes()), None, None
    except (m.codec.CodecError, OSError) as err:
        diagnostic = (
            err.diagnostic.to_dict()
            if isinstance(err, m.codec.CodecError)
            else m._diag(m.codec.ReasonCode.READ_ERROR, stage=m.codec.Stage.DECODE, entity_id=entity_id, actual=str(err))
        )
        return None, diagnostic, "chapter5_readiness_json_invalid"
