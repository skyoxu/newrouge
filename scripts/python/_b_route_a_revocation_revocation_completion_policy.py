"""Revocation completion policy."""

from __future__ import annotations

from typing import Any


def _read_story510_policy_scope_completion(_owner, root_path, diagnostics):
    req1_ok = False
    policy_detail: dict[str, _owner.Any] = {
        "policy_revision": None,
        "default_route": None,
        "a_write_allowed": None,
        "allowed_a_operations": [],
        "catalog_policy_ref_matches": False,
        "policy_head_receipt_seals_policy": False,
    }
    try:
        pol_raw, pol_doc = _owner._read_json(root_path, _owner.POLICY_PATH)
        cat_raw, cat_doc = _owner._read_json(root_path, _owner.CATALOG_PATH)
        assert pol_raw is not None and cat_raw is not None
        pol_vr = _owner.records.validate_record(pol_raw, path=_owner.POLICY_PATH)
        cat_vr = _owner.records.validate_record(cat_raw, path=_owner.CATALOG_PATH)
        if pol_vr.ok and cat_vr.ok and isinstance(pol_doc, dict) and isinstance(cat_doc, dict):
            sb = pol_doc.get("switch_boundary") or {}
            pol_dg = _owner.codec.raw_digest(pol_raw)
            pref = cat_doc.get("policy_ref") or {}
            pref_matches = isinstance(pref, dict) and pref.get("digest") == pol_dg
            head_receipt_ok = False
            for head in cat_doc.get("scope_heads") or []:
                if isinstance(head, dict) and head.get("scope_id") == _owner.TARGET_SCOPE:
                    rref = head.get("receipt_ref") or {}
                    rpath = rref.get("path")
                    if type(rpath) is str:
                        rraw, rdoc = _owner._read_json(root_path, rpath, optional=True)
                        if (
                            rraw is not None
                            and _owner.codec.raw_digest(rraw) == rref.get("digest")
                            and isinstance(rdoc, dict)
                            and any(
                                isinstance(t, dict)
                                and t.get("path") == _owner.POLICY_PATH
                                and t.get("after_digest") == pol_dg
                                for t in (rdoc.get("targets") or [])
                            )
                        ):
                            head_receipt_ok = True
            policy_detail = {
                "policy_revision": pol_doc.get("policy_revision"),
                "default_route": sb.get("default_route"),
                "a_write_allowed": sb.get("a_write_allowed"),
                "allowed_a_operations": list(sb.get("allowed_a_operations") or []),
                "catalog_policy_ref_matches": pref_matches,
                "policy_head_receipt_seals_policy": head_receipt_ok,
            }
            req1_ok = bool(
                sb.get("default_route") == "B"
                and sb.get("a_write_allowed") is False
                and list(sb.get("allowed_a_operations") or []) == list(_owner.REVOKED_ALLOWED_A_OPERATIONS)
                and pref_matches
                and head_receipt_ok
            )
    except (_owner.codec.CodecError, OSError, ValueError) as exc:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            _owner.codec.Stage.BUNDLE,
            "policy_revocation_committed",
            "valid committed policy.v1.json and catalog.v1.json",
            str(exc)[:200],
            _owner.POLICY_PATH,
        ))
    return req1_ok, policy_detail
