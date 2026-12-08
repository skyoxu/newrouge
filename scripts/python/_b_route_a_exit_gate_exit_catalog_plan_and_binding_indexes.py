"""Exit catalog plan and binding indexes."""

from __future__ import annotations

def _index_exit_catalog_plans(
    _owner, published_plans, verified_digests, verified_docs, corrupt, head, receipt_op_id, root,
    diagnostics,
):
    for pref in head.get("plan_refs") or []:
        if not isinstance(pref, dict) or type(pref.get("path")) is not str or type(pref.get("digest")) is not str:
            corrupt = True
            continue
        ppath, pdg = pref["path"], pref["digest"]
        if ppath not in verified_docs:
            raw_p, doc_p, err_p = _owner._safe_read_json(root, ppath)
            if err_p is not None or raw_p is None or not isinstance(doc_p, dict):
                corrupt = True
                diagnostics.append(err_p or _owner._diag(
                    _owner.codec.ReasonCode.FILE_NOT_FOUND,
                    _owner.codec.Stage.REFERENCE,
                    ppath,
                    pdg,
                    "missing published plan",
                    _owner.CATALOG_PATH,
                ))
                continue
            try:
                _owner._validate_formal_record(raw_p, path=ppath, expected_schema="newrouge.b-route-plan.v1")
                verified_digests[ppath] = _owner.codec.raw_digest(raw_p)
                verified_docs[ppath] = doc_p
            except _owner.codec.CodecError as exc:
                corrupt = True
                diagnostics.append(exc.diagnostic.to_dict())
                continue
        if verified_digests[ppath] != pdg:
            corrupt = True
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.DIGEST_MISMATCH,
                _owner.codec.Stage.REFERENCE,
                ppath,
                pdg,
                verified_digests[ppath],
                _owner.CATALOG_PATH,
            ))
            continue
        published_plans[(ppath, pdg)] = {
            "path": ppath,
            "digest": pdg,
            "entity_id": pref.get("entity_id"),
            "revision": pref.get("revision"),
            "receipt_operation_id": receipt_op_id,
            "doc": verified_docs[ppath],
        }
    return corrupt


def _index_exit_catalog_bindings(
    _owner, published_bindings, verified_digests, verified_docs, corrupt, head, receipt_op_id, root,
    diagnostics,
):
    for bref in head.get("binding_refs") or []:
        if not isinstance(bref, dict) or type(bref.get("path")) is not str or type(bref.get("digest")) is not str:
            corrupt = True
            continue
        bpath, bdg = bref["path"], bref["digest"]
        if bpath not in verified_docs:
            raw_b, doc_b, err_b = _owner._safe_read_json(root, bpath)
            if err_b is not None or raw_b is None or not isinstance(doc_b, dict):
                corrupt = True
                diagnostics.append(err_b or _owner._diag(
                    _owner.codec.ReasonCode.FILE_NOT_FOUND,
                    _owner.codec.Stage.REFERENCE,
                    bpath,
                    bdg,
                    "missing published binding",
                    _owner.CATALOG_PATH,
                ))
                continue
            try:
                _owner._validate_formal_record(raw_b, path=bpath, expected_schema="newrouge.b-route-binding.v1")
                verified_digests[bpath] = _owner.codec.raw_digest(raw_b)
                verified_docs[bpath] = doc_b
            except _owner.codec.CodecError as exc:
                corrupt = True
                diagnostics.append(exc.diagnostic.to_dict())
                continue
        if verified_digests[bpath] != bdg:
            corrupt = True
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.DIGEST_MISMATCH,
                _owner.codec.Stage.REFERENCE,
                bpath,
                bdg,
                verified_digests[bpath],
                _owner.CATALOG_PATH,
            ))
            continue
        published_bindings[(bpath, bdg)] = {
            "path": bpath,
            "digest": bdg,
            "entity_id": bref.get("entity_id"),
            "revision": bref.get("revision"),
            "receipt_operation_id": receipt_op_id,
            "doc": verified_docs[bpath],
        }
    return corrupt
