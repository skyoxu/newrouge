"""Knowledge projection pending journal scan."""

from __future__ import annotations

from typing import Any
import _b_route_knowledge_projection_operation_store_files as _operation_store_files


def _record_pending_operation_observation(_owner, ctx, seen, result, rel, reason, *, doc=None, damaged=None):
    if rel in seen:
        return
    seen.add(rel)
    if damaged is not None:
        result.append({"path": rel, "status": "blocked", "pending_status": "damaged",
                       "resume_ref": rel, "diagnostic": damaged["diagnostic"]})
        return
    doc = doc if isinstance(doc, dict) else {}
    operation = _owner._id(doc.get("operation_id")) or _owner._id(doc.get("run_id"))
    resume_ref = _owner._id(doc.get("resume_ref")) or _owner._id(doc.get("journal_path")) or rel
    entry = ctx.issue("blocked", _owner.codec.ReasonCode.PENDING, _owner.codec.Stage.TARGET, operation or rel,
                      "resolved pending operation or journal", reason, rel, resume_ref=resume_ref)
    result.append({"path": rel, "status": "blocked", "operation_id": operation, "pending_status": reason,
                   "resume_ref": resume_ref, "diagnostic": entry["diagnostic"]})


def _check_pending_operation_marker(_owner, ctx, pending_op_ids, flag, rel):
    raw_p = ctx.logs.read(rel)
    if raw_p is None:
        return None
    p_doc = _owner._strict_parse(ctx, raw_p, rel)
    if p_doc is _owner._CORRUPT or not isinstance(p_doc, dict):
        if p_doc is not _owner._CORRUPT:
            ctx.issue("blocked", _owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.DECODE, rel,
                      "pending journal JSON object", type(p_doc).__name__, rel)
        flag(rel, "damaged", damaged=ctx.issues[-1])
        return None
    p_op_id = _owner._id(p_doc.get("operation_id"))
    if p_op_id:
        pending_op_ids.add(p_op_id)
    p_state = p_doc.get("status", p_doc.get("state", p_doc.get("phase")))
    reason = str(p_state).strip().lower() if p_state is not None and str(p_state).strip() else "pending_cleanup"
    flag(rel, reason, doc=p_doc)
    return p_op_id


def _check_pending_journal_document(_owner, ctx, flag, rel, *, require_status, local=False):
    reader = ctx.local if local else ctx.logs
    raw = reader.read(rel)
    if raw is None:
        return None
    doc = _owner._strict_parse(ctx, raw, rel)
    if doc is _owner._CORRUPT or not isinstance(doc, dict):
        if doc is not _owner._CORRUPT:
            ctx.issue("blocked", _owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.DECODE, rel,
                      "pending journal JSON object", type(doc).__name__, rel)
        flag(rel, "damaged", damaged=ctx.issues[-1])
        return None
    state = doc.get("status", doc.get("state", doc.get("phase")))
    if state is None:
        if require_status:
            flag(rel, "status_missing", doc=doc)
        return doc
    normalized = str(state).strip().lower()
    if normalized not in _owner.TERMINAL_JOURNAL_STATES:
        flag(rel, normalized or "pending", doc=doc)
    return doc


def _scan_operation_store_root(_owner, ctx, check_pending_marker, check):
    files, _dirs = ctx.logs.children(_owner.OPERATIONS_STORE)
    for name in files:
        if not name.endswith(".json"):
            continue
        rel = f"{_owner.OPERATIONS_STORE}/{name}"
        if name.endswith(".pending.json"):
            check_pending_marker(rel)
        else:
            check(rel, require_status=False)


def _scan_bounded_legacy_journals(_owner, ctx, flag, check):
    for marker in _owner.PENDING_MARKERS:
        if ctx.local.exists(marker):
            raw = ctx.local.read(marker)
            doc = _owner._strict_parse(ctx, raw, marker)
            if doc is _owner._CORRUPT or not isinstance(doc, dict):
                if doc is not _owner._CORRUPT:
                    ctx.issue("blocked", _owner.codec.ReasonCode.IDENTITY_UNPROVABLE, _owner.codec.Stage.DECODE, marker,
                              "original Capability pending marker object", type(doc).__name__, marker)
                flag(marker, "damaged", damaged=ctx.issues[-1])
            else:
                flag(marker, "capability_apply_pending", doc=doc)
        elif _owner.os.path.lexists(ctx.root.joinpath(*marker.split("/"))):
            ctx.issue("blocked", _owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, marker,
                      "regular pending marker file", "non-regular or unsafe marker", marker)
            flag(marker, "damaged", damaged=ctx.issues[-1])
    for base in _owner.LEGACY_PLANNING_DIRS:
        _files, dirs = ctx.logs.children(base)
        for directory in dirs:
            check(f"{base}/{directory}/apply-journal.json", require_status=True)
    for base in _owner.BOUNDED_JOURNAL_DIRS:
        level1, dirs = ctx.logs.children(base)
        candidates = [f"{base}/{name}" for name in level1]
        for directory in dirs:
            names, _sub = ctx.logs.children(f"{base}/{directory}")
            candidates.extend(f"{base}/{directory}/{name}" for name in names)
        for rel in candidates:
            name = rel.rsplit("/", 1)[-1]
            if not name.endswith(".json"):
                continue
            if name.endswith(".pending.json"):
                doc = _owner._strict_parse(ctx, ctx.logs.read(rel), rel)
                if doc is _owner._CORRUPT:
                    flag(rel, "damaged", damaged=ctx.issues[-1])
                else:
                    flag(rel, "public_sync_pending", doc=doc)
            elif "journal" in name:
                check(rel, require_status=False)


def _pending_operations(_owner, ctx: _Context, committed_ops: frozenset[tuple[str, str]]) -> list[dict[str, Any]]:
    """Scan the real pending locations (bounded, never a recursive rglob)."""
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    pending_op_ids: set[str] = set()

    def flag(rel: str, reason: str, *, doc: Any = None, damaged: dict[str, Any] | None = None) -> None:
        _record_pending_operation_observation(_owner, ctx, seen, result, rel, reason, doc=doc, damaged=damaged)

    def check_pending_marker(rel: str) -> str | None:
        return _check_pending_operation_marker(_owner, ctx, pending_op_ids, flag, rel)

    def check(rel: str, *, require_status: bool, local: bool = False) -> dict[str, Any] | None:
        return _check_pending_journal_document(_owner, ctx, flag, rel, require_status=require_status, local=local)
    _scan_operation_store_root(_owner, ctx, check_pending_marker, check)
    _files, op_dirs = ctx.logs.children(f"{_owner.OPERATIONS_STORE}/operations")
    for directory in op_dirs:
        _operation_store_files._scan_checked_operation_directory(_owner,
            ctx, directory, check_pending_marker, check, flag, pending_op_ids, committed_ops,
        )
    _scan_bounded_legacy_journals(_owner, ctx, flag, check)
    return result
