"""Revocation completion evidence."""

from __future__ import annotations

from typing import Any


def _read_story510_code_and_historical_contract(_owner, root_path, diagnostics, sample_legacy_a_task_id):
    code_cleanup = _owner._audit_legacy_write_code_cleanup(root_path)
    req2_ok = bool(code_cleanup["verified"])

    # Requirement 3: Historical read-only access verified intact.
    req3_ok = False
    hist_detail: dict[str, _owner.Any] = {
        "knowledge_projection_ok": False,
        "origins_readable": False,
        "historical_origin_readable": False,
        "sample_task_id": None,
    }
    try:
        _, p_doc = _owner._read_json(root_path, _owner.POLICY_PATH)
        _, o_doc = _owner._read_json(root_path, _owner.ORIGINS_PATH)
        hist_detail["origins_readable"] = isinstance(o_doc, dict)
        proj = _owner.knowledge_projection.build_b_route_knowledge_projection(
            root_path, mode="workspace_preview", compute_impact=False,
        )
        hist_detail["knowledge_projection_ok"] = bool(proj.get("ok"))
        sample_tid = sample_legacy_a_task_id if sample_legacy_a_task_id is not None else _owner._pick_sample_legacy_a_task_id(root_path)
        if sample_tid is None and isinstance(p_doc, dict) and isinstance(o_doc, dict):
            refs_ok, expected_hist_ids, _ = _owner._expected_historical_task_ids_from_governance(root_path, p_doc, o_doc)
            b_ids = {
                r["task_id"]
                for r in (o_doc.get("tasks") or [])
                if isinstance(r, dict) and type(r.get("task_id")) is int
            }
            if refs_ok and expected_hist_ids and expected_hist_ids <= b_ids:
                sample_tid = sorted(expected_hist_ids)[0]
        hist_detail["sample_task_id"] = sample_tid
        if sample_tid is not None:
            ro_check = _owner._verify_historical_origin_readonly(
                root_path, sample_tid, post_code_cleanup=req2_ok, expect_revoked_policy=False,
            )
            hist_detail["historical_origin_readable"] = bool(ro_check.get("ok"))
        else:
            hist_detail["historical_origin_readable"] = False
        req3_ok = bool(
            hist_detail["origins_readable"]
            and hist_detail["knowledge_projection_ok"]
            and hist_detail["historical_origin_readable"]
        )
    except (_owner.codec.CodecError, OSError, ValueError) as exc:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.READ_ERROR,
            _owner.codec.Stage.BUNDLE,
            "historical_read_access_verified",
            "intact read-only historical record and evidence access",
            str(exc)[:200],
            _owner.CATALOG_PATH,
        ))
    return code_cleanup, req2_ok, req3_ok, hist_detail
