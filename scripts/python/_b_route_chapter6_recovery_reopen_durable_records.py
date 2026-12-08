"""Chapter6 recovery reopen durable records."""

from __future__ import annotations


def _check_durable_reopen_records(_owner, root_path, entity_id, active_plan_ids, active_scope_ids, live_epoch):
    reopen_root = root_path / _owner.REOPEN_DIR
    if reopen_root.is_dir():
        for rec_file in sorted(reopen_root.rglob("*.json")):
            if not rec_file.is_file():
                continue
            rel = _owner._repo_rel(root_path, rec_file)
            doc = _owner._safe_read_json(rec_file)
            if doc is None:
                diag = _owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    stage=_owner.codec.Stage.DECODE,
                    entity_id=entity_id,
                    expected="valid reopen/revocation record JSON",
                    actual={"path": rel, "return_stage": "3B"},
                    resume_ref=rel,
                )
                return {
                    "ok": False,
                    "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
                    "reason": "damaged_reopen_record",
                    "return_stage": "3B",
                    "resume_ref": rel,
                    "live_epoch": live_epoch,
                    "diagnostics": [diag],
                }
            status_val = str(doc.get("status") or "").strip().lower()
            is_revoking = bool(
                doc.get("revoked") is True
                or doc.get("reopened") is True
                or doc.get("superseded") is True
                or doc.get("epoch_revoked") is True
                or status_val in {"revoked", "reopened", "invalidated", "active"}
            )
            if not is_revoking:
                continue
            doc_tids = {str(x) for x in (doc.get("task_ids") or []) if x is not None}
            if doc.get("task_id") is not None:
                doc_tids.add(str(doc["task_id"]))
            doc_plans = {str(x) for x in (doc.get("plan_ids") or []) if x}
            if doc.get("plan_id"):
                doc_plans.add(str(doc["plan_id"]))
            doc_scopes = {str(x) for x in (doc.get("scope_ids") or []) if x}
            if doc.get("scope_id"):
                doc_scopes.add(str(doc["scope_id"]))
            is_global = bool(doc.get("global") is True or (not doc_tids and not doc_plans and not doc_scopes))
            matches = (
                is_global
                or entity_id in doc_tids
                or bool(active_plan_ids & doc_plans)
                or bool(active_scope_ids & doc_scopes)
            )
            if matches:
                rc = _owner.codec.ReasonCode.INPUT_STALE if doc.get("epoch_revoked") is True else _owner.codec.ReasonCode.CONFLICT
                diag = _owner._diag(
                    rc,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=entity_id,
                    expected={"reopen_revoked": False, "return_stage": "3B"},
                    actual={
                        "reopen_record": rel,
                        "status": status_val or "revoked",
                        "epoch": doc.get("epoch"),
                        "return_stage": "3B",
                    },
                    resume_ref=rel,
                )
                return {
                    "ok": False,
                    "reason_code": rc.value,
                    "reason": f"reopen_or_epoch_revoked:{rel}",
                    "return_stage": "3B",
                    "resume_ref": rel,
                    "live_epoch": live_epoch,
                    "diagnostics": [diag],
                }
