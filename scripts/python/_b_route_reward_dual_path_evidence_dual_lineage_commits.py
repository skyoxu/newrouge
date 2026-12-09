"""Dual lineage commits."""

from __future__ import annotations

def _verify_dual_lineage_publication(_owner, diagnostics, plan_id, root, catalog_doc):
    commits_verified: list[str] = []
    for c_rel in _owner.REQUIRED_LINEAGE_COMMITS:
        cdoc = _owner.reward_core._safe_read_json(root, c_rel, diagnostics)
        expected_op_id = _owner.Path(c_rel).stem
        if not isinstance(cdoc, dict):
            continue
        if cdoc.get("operation_id") != expected_op_id:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                _owner.codec.Stage.CONTENT,
                c_rel,
                expected_op_id,
                cdoc.get("operation_id"),
                c_rel,
            ))
            continue
        commits_verified.append(c_rel)

    plan_doc = _owner.reward_core._safe_read_json(root, f"docs/planning/b-route/plans/{plan_id}/1.json", diagnostics)
    plan_flows = (((plan_doc or {}).get("definitions") or {}).get("flows") or []) if isinstance(plan_doc, dict) else []
    plan_flow_ids = [f.get("id") for f in plan_flows if isinstance(f, dict)]
    if plan_flow_ids != [_owner.EXPECTED_FLOW_ID]:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            _owner.codec.Stage.CONTENT,
            f"docs/planning/b-route/plans/{plan_id}/1.json",
            [_owner.EXPECTED_FLOW_ID],
            plan_flow_ids,
            f"docs/planning/b-route/plans/{plan_id}/1.json",
        ))

    bindings_verified: list[int] = []
    for rev in _owner.REQUIRED_BINDING_REVISIONS:
        b_rel = f"docs/planning/b-route/bindings/{plan_id}/{rev}.json"
        bdoc = _owner.reward_core._safe_read_json(root, b_rel, diagnostics)
        if not isinstance(bdoc, dict):
            continue
        if bdoc.get("binding_revision") != rev:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                _owner.codec.Stage.CONTENT,
                b_rel,
                rev,
                bdoc.get("binding_revision"),
                b_rel,
            ))
            continue
        bindings_verified.append(rev)

    # Verify catalog points to active binding rev >= 5
    catalog_active_revs: list[int] = []
    if isinstance(catalog_doc, dict):
        for sh in catalog_doc.get("scope_heads") or []:
            if not isinstance(sh, dict):
                continue
            for bref in sh.get("binding_refs") or []:
                if isinstance(bref, dict) and bref.get("entity_id") == plan_id and type(bref.get("revision")) is int:
                    catalog_active_revs.append(bref["revision"])
    if not catalog_active_revs or max(catalog_active_revs) < 5:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            _owner.codec.Stage.CONTENT,
            "docs/planning/b-route/catalog.v1.json",
            f"active binding revision >= 5 for {plan_id}",
            catalog_active_revs,
            "docs/planning/b-route/catalog.v1.json",
        ))
    return commits_verified, bindings_verified
