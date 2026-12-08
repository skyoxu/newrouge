"""Chapter6 recovery operation journal inventory."""

from __future__ import annotations

from typing import Any


def _load_recovery_operation_graph(_owner, root_path, entity_id):
    try:
        graph = _owner.journal.operation_state_graph(root_path)
    except _owner.codec.CodecError as err:
        diag = err.diagnostic.to_dict()
        if diag.get("entity_id") is None:
            diag["entity_id"] = entity_id
        rref = diag.get("resume_ref") or _owner.op_scope.STORE
        raw_rc = str(diag.get("reason_code") or _owner.codec.ReasonCode.CONFLICT.value)
        mapped_rc = (
            raw_rc
            if raw_rc == _owner.codec.ReasonCode.UNSAFE_PATH.value
            else _owner.codec.ReasonCode.CONFLICT.value
        )
        diag["reason_code"] = mapped_rc
        return None, {
            "ok": False,
            "blocked": True,
            "reason_code": mapped_rc,
            "reason": f"damaged_b_route_operation_store:{mapped_rc}",
            "return_stage": "3C",
            "resume_ref": rref,
            "post_edit_preserved": True,
            "legacy_routes": [],
            "pending_operations": [],
            "diagnostics": [diag],
        }
    return graph, None


def _inspect_published_pending_operations(_owner, root_path, tid, scope_set, entity_id, pending_ops):
    ops_dir = root_path / _owner.op_scope.STORE / "operations"
    if not ops_dir.is_dir():
        return None
    graph, blocked = _load_recovery_operation_graph(_owner, root_path, entity_id)
    if blocked is not None:
        return blocked
    terminals = graph.get("terminals") or {}
    resolved_by = graph.get("resolved_by") or {}
    intents = graph.get("intents") or {}
    local_bytes = graph.get("local_bytes") or {}
    for op in graph.get("operations") or []:
        op_id = op.get("operation_id")
        if op_id in terminals or op_id in resolved_by:
            continue
        blocked = _inspect_pending_operation_targets(_owner,
            root_path, tid, scope_set, entity_id, op_id, op, local_bytes, intents, pending_ops,
        )
        if blocked is not None:
            return blocked
    if pending_ops:
        first_op = pending_ops[0]
        op_schema = str(first_op.get("schema_version") or "")
        rstage = "5" if "stage5" in op_schema else ("4" if "chapter4" in op_schema else "3C")
        diag = _owner._diag(
            _owner.codec.ReasonCode.PENDING,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected="resolved pending B-route operation journal",
            actual={
                "operation_id": first_op["operation_id"],
                "scope_ids": first_op["scope_ids"] or ["unknown"],
                "return_stage": rstage,
            },
            resume_ref=first_op["resume_ref"],
        )
        return {
            "ok": False,
            "blocked": True,
            "reason_code": _owner.codec.ReasonCode.PENDING.value,
            "reason": f"b_route_pending_operation:{first_op['operation_id']}",
            "return_stage": rstage,
            "resume_ref": first_op["resume_ref"],
            "post_edit_preserved": True,
            "legacy_routes": [],
            "pending_operations": pending_ops,
            "diagnostics": [diag],
        }


def _inspect_pending_operation_targets(_owner, root_path, tid, scope_set, entity_id, op_id, op, local_bytes, intents, pending_ops):
    op_ref = _owner.journal._operation_ref(op_id)
    op_dir = op_ref.rsplit("/", 1)[0]
    pub_sync_rel = op_dir + "/public-sync-journal.json"
    pub_sync_raw = local_bytes.get(pub_sync_rel)
    targets_to_check: list[dict[str, Any]] = []
    frozen_doc = op.get("frozen") if isinstance(op.get("frozen"), dict) else {}
    if isinstance(frozen_doc.get("targets"), list):
        targets_to_check.extend(r for r in frozen_doc["targets"] if isinstance(r, dict))
    if pub_sync_raw is not None:
        try:
            pub_doc = _owner.codec.strict_json_loads(pub_sync_raw)
            if not isinstance(pub_doc, dict):
                raise ValueError("public-sync-journal.json root must be an object")
            for key in ("targets", "writes", "files", "entries"):
                rows = pub_doc.get(key)
                if isinstance(rows, list):
                    targets_to_check.extend(r for r in rows if isinstance(r, dict))
        except (_owner.codec.CodecError, OSError, ValueError) as exc:
            diag = _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.DECODE,
                entity_id=entity_id,
                expected="valid public-sync-journal.json",
                actual={"path": pub_sync_rel, "error": f"{type(exc).__name__}: {exc}", "return_stage": "3C"},
                resume_ref=pub_sync_rel,
            )
            return {
                "ok": False,
                "blocked": True,
                "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
                "reason": f"damaged_public_sync_journal:{op_id}",
                "return_stage": "3C",
                "resume_ref": pub_sync_rel,
                "post_edit_preserved": True,
                "legacy_routes": [],
                "pending_operations": [{"operation_id": op_id, "resume_ref": pub_sync_rel}],
                "diagnostics": [diag],
            }
    intent_doc = intents.get(op_id)
    if isinstance(intent_doc, dict):
        for key in ("targets", "writes", "files"):
            rows = intent_doc.get(key)
            if isinstance(rows, list):
                targets_to_check.extend(r for r in rows if isinstance(r, dict))
    if not _owner._operation_overlaps_scope(op, tid, scope_set):
        return None
    post_edit_diag = _owner._check_journal_target_post_edits(
        root_path,
        targets_to_check,
        resume_ref=pub_sync_rel if pub_sync_raw is not None else op_ref,
        entity_id=entity_id,
    )
    if post_edit_diag is not None:
        return {
            "ok": False,
            "blocked": True,
            "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
            "reason": f"b_route_journal_post_edit_conflict:{op_id}",
            "return_stage": "3C",
            "resume_ref": post_edit_diag["resume_ref"],
            "post_edit_preserved": True,
            "legacy_routes": [],
            "pending_operations": [{"operation_id": op_id, "resume_ref": op_ref}],
            "diagnostics": [post_edit_diag],
        }
    pending_ops.append(
        {
            "operation_id": op_id,
            "schema_version": op.get("schema_version"),
            "resume_ref": pub_sync_rel if pub_sync_raw is not None else op_ref,
            "scope_ids": list(op.get("scope_ids") or frozen_doc.get("scope_ids") or []),
        }
    )
