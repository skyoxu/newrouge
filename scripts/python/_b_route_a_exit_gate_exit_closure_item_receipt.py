"""Exit closure item receipt."""

from __future__ import annotations

def _read_exit_closure_receipt(
    _owner, any_corrupt, diagnostics, fpath, item, catalog_receipts_by_op, policy_live_digest,
):
    if not isinstance(item, dict):
        any_corrupt = True
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE,
            _owner.codec.Stage.SCHEMA,
            fpath,
            "closure object",
            type(item).__name__,
            fpath,
        ))
        return True, any_corrupt, None, None, None, None, None, None
    tid = item.get("task_id")
    if type(tid) is not int or tid < 1:
        any_corrupt = True
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE,
            _owner.codec.Stage.SCHEMA,
            fpath,
            "positive integer task_id",
            tid,
            fpath,
        ))
        return True, any_corrupt, None, None, None, None, None, None
    op_id = item.get("reviewed_by_operation_id")
    ev_refs = item.get("historical_evidence_refs")
    receipt_entry = catalog_receipts_by_op.get(op_id) if type(op_id) is str else None
    receipt_doc = receipt_entry.get("doc") if isinstance(receipt_entry, dict) else None
    seals_policy = bool(
        isinstance(receipt_doc, dict)
        and any(
            isinstance(t, dict)
            and t.get("path") == _owner.POLICY_PATH
            and t.get("verification_mode") == "immutable_bytes"
            and (policy_live_digest is None or t.get("after_digest") == policy_live_digest or receipt_entry.get("seals_policy"))
            for t in (receipt_doc.get("targets") or [])
        )
    )
    return False, any_corrupt, tid, op_id, ev_refs, receipt_doc, seals_policy, receipt_entry


def _validate_exit_closure_receipt(
    _owner, any_corrupt, diagnostics, fpath, live_dg, item, tid, op_id, ev_refs, receipt_entry,
    receipt_doc, seals_policy,
):
    pins_closure_proof = bool(
        isinstance(receipt_doc, dict)
        and (
            any(
                isinstance(a, dict)
                and a.get("path") == fpath
                and a.get("after_digest") == live_dg
                for a in (receipt_doc.get("authority") or [])
            )
            or any(
                isinstance(t, dict)
                and t.get("path") == fpath
                and t.get("after_digest") == live_dg
                for t in (receipt_doc.get("targets") or [])
            )
        )
    )
    if (
        item.get("zero_active_a_write_obligation") is not True
        or item.get("zero_active_a_recovery_obligation") is not True
        or type(item.get("definition_digest")) is not str
        or item.get("status") not in ("done", "cancelled")
        or type(op_id) is not str
        or receipt_entry is None
        or not seals_policy
        or not pins_closure_proof
        or not isinstance(ev_refs, list)
        or not ev_refs
    ):
        any_corrupt = True
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            _owner.codec.Stage.BUNDLE,
            f"task:{tid}",
            "complete governed exit closure proof sealed by a committed policy receipt pinning proof_raw_digest",
            {
                "reviewed_by_operation_id": op_id,
                "receipt_found": receipt_entry is not None,
                "receipt_seals_policy": seals_policy,
                "receipt_pins_closure_proof": pins_closure_proof,
            },
            fpath,
        ))
        return True, any_corrupt
    return False, any_corrupt
