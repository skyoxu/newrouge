"""Exit governance document reads."""

from __future__ import annotations

def _read_exit_governance_documents(_owner, diagnostics, inflight_before_candidates, root_path):
    authority_missing_or_corrupt = False

    # 1. Load and formally validate policy.v1.json, catalog.v1.json, task-origins.v1.json.
    if inflight_before_candidates and _owner.POLICY_PATH in inflight_before_candidates:
        pol_raw = inflight_before_candidates[_owner.POLICY_PATH]
        pol_err = None
        pol_doc = _owner.codec.strict_json_loads(pol_raw)
    else:
        pol_raw, pol_doc, pol_err = _owner._safe_read_json(root_path, _owner.POLICY_PATH)
    if pol_err is not None or pol_raw is None or not isinstance(pol_doc, dict):
        authority_missing_or_corrupt = True
        diagnostics.append(pol_err or _owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.SCHEMA, _owner.POLICY_PATH, "policy object", type(pol_doc).__name__, _owner.POLICY_PATH,
        ))
        pol_doc = None
    else:
        try:
            _owner._validate_formal_record(pol_raw, path=_owner.POLICY_PATH, expected_schema="newrouge.b-route-policy.v1")
        except _owner.codec.CodecError as exc:
            authority_missing_or_corrupt = True
            diagnostics.append(exc.diagnostic.to_dict())

    if inflight_before_candidates and _owner.CATALOG_PATH in inflight_before_candidates:
        cat_raw = inflight_before_candidates[_owner.CATALOG_PATH]
        cat_err = None
        cat_doc = _owner.codec.strict_json_loads(cat_raw)
    else:
        cat_raw, cat_doc, cat_err = _owner._safe_read_json(root_path, _owner.CATALOG_PATH)
    if cat_err is not None or cat_raw is None or not isinstance(cat_doc, dict):
        authority_missing_or_corrupt = True
        diagnostics.append(cat_err or _owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.SCHEMA, _owner.CATALOG_PATH, "catalog object", type(cat_doc).__name__, _owner.CATALOG_PATH,
        ))
        cat_doc = None
    else:
        try:
            _owner._validate_formal_record(cat_raw, path=_owner.CATALOG_PATH, expected_schema="newrouge.b-route-catalog.v1")
        except _owner.codec.CodecError as exc:
            authority_missing_or_corrupt = True
            diagnostics.append(exc.diagnostic.to_dict())

    orig_raw, orig_doc, orig_err = _owner._safe_read_json(root_path, _owner.ORIGINS_PATH)
    if orig_err is not None or orig_raw is None or not isinstance(orig_doc, dict):
        authority_missing_or_corrupt = True
        diagnostics.append(orig_err or _owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.SCHEMA, _owner.ORIGINS_PATH, "origins object", type(orig_doc).__name__, _owner.ORIGINS_PATH,
        ))
        orig_doc = None
    else:
        try:
            _owner._validate_formal_record(orig_raw, path=_owner.ORIGINS_PATH, expected_schema="newrouge.b-route-origins.v1")
        except _owner.codec.CodecError as exc:
            authority_missing_or_corrupt = True
            diagnostics.append(exc.diagnostic.to_dict())

    pol_dg = _owner.codec.raw_digest(pol_raw) if pol_raw is not None else None
    cat_dg = _owner.codec.raw_digest(cat_raw) if cat_raw is not None else None
    orig_dg = _owner.codec.raw_digest(orig_raw) if orig_raw is not None else None
    return authority_missing_or_corrupt, pol_doc, cat_raw, cat_doc, orig_doc, pol_dg, cat_dg, orig_dg


def _verify_exit_catalog_head_refs(
    _owner, diagnostics, authority_missing_or_corrupt, cat_doc, pol_dg, orig_dg,
):
    if cat_doc is not None and pol_dg is not None:
        cat_pol_ref = cat_doc.get("policy_ref")
        if not isinstance(cat_pol_ref, dict) or cat_pol_ref.get("digest") != pol_dg:
            authority_missing_or_corrupt = True
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.DIGEST_MISMATCH,
                _owner.codec.Stage.REFERENCE,
                "catalog.policy_ref",
                pol_dg,
                cat_pol_ref.get("digest") if isinstance(cat_pol_ref, dict) else None,
                _owner.CATALOG_PATH,
            ))
    if cat_doc is not None and orig_dg is not None:
        cat_orig_ref = cat_doc.get("origins_ref")
        if not isinstance(cat_orig_ref, dict) or cat_orig_ref.get("digest") != orig_dg:
            authority_missing_or_corrupt = True
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.DIGEST_MISMATCH,
                _owner.codec.Stage.REFERENCE,
                "catalog.origins_ref",
                orig_dg,
                cat_orig_ref.get("digest") if isinstance(cat_orig_ref, dict) else None,
                _owner.CATALOG_PATH,
            ))
    return authority_missing_or_corrupt


def _load_exit_catalog_and_closure_indexes(
    _owner, diagnostics, authority_missing_or_corrupt, pol_doc, root_path, cat_doc, pol_dg,
):
    if cat_doc is not None:
        pub_plans, pub_bindings, receipts_by_op, committed_pub_digests, cat_pub_corrupt = _owner._index_catalog_publications(
            root_path, cat_doc, diagnostics,
        )
        if cat_pub_corrupt:
            authority_missing_or_corrupt = True
    else:
        pub_plans, pub_bindings, receipts_by_op, committed_pub_digests = {}, {}, {}, []

    if pol_doc is not None:
        closure_proofs, closure_proof_digests, closure_corrupt = _owner._load_exit_closure_proofs(
            root_path, pol_doc, pol_dg, receipts_by_op, diagnostics,
        )
        if closure_corrupt:
            authority_missing_or_corrupt = True
    else:
        closure_proofs, closure_proof_digests = {}, []
    return authority_missing_or_corrupt, pub_plans, pub_bindings, committed_pub_digests, closure_proofs, closure_proof_digests
