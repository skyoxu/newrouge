"""Knowledge projection operation store files."""

from __future__ import annotations


def _inspect_recorded_operation(_owner, ctx, flag, rel, completed_intent, has_commit_intent, dir_has_pending):
    op_raw = ctx.logs.read(rel)
    if op_raw is None:
        return
    op_doc = _owner._strict_parse(ctx, op_raw, rel)
    if op_doc is _owner._CORRUPT or not isinstance(op_doc, dict):
        if op_doc is not _owner._CORRUPT:
            ctx.issue("blocked", _owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.DECODE, rel,
                      "pending journal JSON object", type(op_doc).__name__, rel)
        flag(rel, "damaged", damaged=ctx.issues[-1])
        return
    if completed_intent is not None:
        c_op_id, c_digest, c_intent_dg = completed_intent
        op_schema = op_doc.get("schema_version")
        op_id_val = _owner._id(op_doc.get("operation_id"))
        op_frozen = op_doc.get("frozen_digest")
        op_op_dg = op_doc.get("operation_digest")
        op_intent_dg = op_doc.get("intent_digest")
        frozen_ok = op_frozen is None or _owner._id(op_frozen) == c_digest
        op_dg_ok = op_op_dg is None or _owner._id(op_op_dg) == c_digest
        intent_dg_ok = op_intent_dg is None or (
            (c_intent_dg is not None and _owner._id(op_intent_dg) == c_intent_dg)
            or _owner._id(op_intent_dg) == c_digest
        )
        if (type(op_schema) is str
                and bool(op_schema.strip())
                and op_id_val == c_op_id
                and (op_frozen is not None or op_op_dg is not None)
                and frozen_ok
                and op_dg_ok
                and intent_dg_ok):
            return
    op_state = op_doc.get("status", op_doc.get("state", op_doc.get("phase")))
    if op_state is None:
        flag(rel, "status_missing", doc=op_doc)
    else:
        norm_state = str(op_state).strip().lower()
        if norm_state not in _owner.TERMINAL_JOURNAL_STATES:
            flag(rel, norm_state or "pending", doc=op_doc)
        elif has_commit_intent or dir_has_pending:
            flag(rel, "pending_verification_failed", doc=op_doc)


def _scan_checked_operation_directory(_owner, ctx, directory, check_pending_marker, check, flag, pending_op_ids, committed_ops):
    files, _sub = ctx.logs.children(f"{_owner.OPERATIONS_STORE}/operations/{directory}")
    dir_has_pending = False
    for name in files:
        if name.endswith(".pending.json"):
            dir_has_pending = True
            check_pending_marker(f"{_owner.OPERATIONS_STORE}/operations/{directory}/{name}")
    completed_intent: tuple[str, str, str | None] | None = None
    has_commit_intent = False
    if "commit.json" in files:
        commit_rel = f"{_owner.OPERATIONS_STORE}/operations/{directory}/commit.json"
        commit_doc = check(commit_rel, require_status=True)
        if isinstance(commit_doc, dict) and commit_doc.get("schema_version") == "newrouge.b-route-commit-intent.v1":
            has_commit_intent = True
            c_phase = str(commit_doc.get("phase", "")).strip().lower()
            c_op_id = _owner._id(commit_doc.get("operation_id"))
            c_digest = _owner._id(commit_doc.get("frozen_digest"))
            c_intent_dg = _owner._id(commit_doc.get("intent_digest"))
            if (not dir_has_pending
                    and c_phase == "complete"
                    and c_op_id
                    and c_digest
                    and c_op_id not in pending_op_ids
                    and (c_op_id, c_digest) in committed_ops):
                completed_intent = (c_op_id, c_digest, c_intent_dg)
    for name in files:
        if not name.endswith(".json") or name == "commit.json" or name.endswith(".pending.json"):
            continue
        rel = f"{_owner.OPERATIONS_STORE}/operations/{directory}/{name}"
        if name == "operation.json":
            _inspect_recorded_operation(_owner,
                ctx, flag, rel, completed_intent, has_commit_intent, dir_has_pending,
            )
            continue
        check(rel, require_status=True)
