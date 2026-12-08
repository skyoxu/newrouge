"""Exit catalog receipt index."""

from __future__ import annotations

def _index_exit_catalog_receipt(
    _owner, receipts_by_op, verified_digests, verified_docs, corrupt, head, root, diagnostics,
):
    receipt_ref = head.get("receipt_ref")
    receipt_ok = False
    receipt_op_id = None
    if isinstance(receipt_ref, dict) and type(receipt_ref.get("path")) is str and type(receipt_ref.get("digest")) is str:
        rpath = receipt_ref["path"]
        rdg = receipt_ref["digest"]
        if rpath not in verified_docs:
            raw_r, doc_r, err_r = _owner._safe_read_json(root, rpath)
            if err_r is not None or raw_r is None or not isinstance(doc_r, dict):
                corrupt = True
                diagnostics.append(err_r or _owner._diag(
                    _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
                    _owner.codec.Stage.REFERENCE,
                    rpath,
                    "valid published commit receipt JSON",
                    "unreadable receipt",
                    _owner.CATALOG_PATH,
                ))
            else:
                try:
                    _owner._validate_formal_record(raw_r, path=rpath, expected_schema="newrouge.b-route-commit.v1")
                    verified_digests[rpath] = _owner.codec.raw_digest(raw_r)
                    verified_docs[rpath] = doc_r
                except _owner.codec.CodecError as exc:
                    corrupt = True
                    diagnostics.append(exc.diagnostic.to_dict())
        if rpath in verified_docs:
            live_rdg = verified_digests[rpath]
            doc_r = verified_docs[rpath]
            if live_rdg != rdg:
                corrupt = True
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.DIGEST_MISMATCH,
                    _owner.codec.Stage.REFERENCE,
                    rpath,
                    rdg,
                    live_rdg,
                    _owner.CATALOG_PATH,
                ))
            else:
                receipt_ok = True
                receipt_op_id = doc_r.get("operation_id")
                if type(receipt_op_id) is str:
                    seals_pol = any(
                        isinstance(t, dict)
                        and t.get("path") == _owner.POLICY_PATH
                        and t.get("verification_mode") == "immutable_bytes"
                        for t in (doc_r.get("targets") or [])
                    )
                    receipts_by_op[receipt_op_id] = {
                        "path": rpath,
                        "digest": live_rdg,
                        "scope_id": head.get("scope_id"),
                        "seals_policy": seals_pol,
                        "doc": doc_r,
                    }
    else:
        corrupt = True

    if not receipt_ok:
        return True, corrupt, receipt_op_id
    return False, corrupt, receipt_op_id
