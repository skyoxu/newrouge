"""Core governed origin."""

from __future__ import annotations

def _verify_core_b_origin(_owner, diagnostics, pol_doc, plan_id, in_master, orig_row, cat_row, b_map_row):
    orig_plan_ids = [
        p.get("entity_id")
        for p in ((orig_row or {}).get("plan_refs") or [])
        if isinstance(p, dict) and type(p.get("entity_id")) is str
    ]
    policy_ok = (
        isinstance(pol_doc, dict)
        and pol_doc.get("schema_version") == "newrouge.b-route-policy.v1"
        and isinstance(pol_doc.get("switch_boundary"), dict)
        and (
            pol_doc["switch_boundary"].get("default_route") == "A"
            or (
                pol_doc["switch_boundary"].get("default_route") == "B"
                and type(pol_doc.get("policy_revision")) is int
                and pol_doc["policy_revision"] >= 2
            )
        )
    )
    origin_ok = (
        in_master
        and policy_ok
        and orig_row is not None
        and cat_row is not None
        and b_map_row is not None
        and plan_id in orig_plan_ids
        and orig_row.get("plan_refs") == cat_row.get("plan_refs")
        and orig_row.get("binding_refs") == cat_row.get("binding_refs")
        and "producer" in (b_map_row.get("roles") or [])
    )
    resolved_route = "B" if origin_ok else "blocked"
    if not origin_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            f"task:{_owner.EXPECTED_PRODUCER_TASK_ID}",
            {"ok": True, "route": "B", "plan_id": plan_id},
            {
                "in_master": in_master,
                "policy_ok": policy_ok,
                "in_origins": orig_row is not None,
                "in_catalog": cat_row is not None,
                "in_binding": b_map_row is not None,
                "origin_plan_ids": orig_plan_ids,
            },
            _owner.task_resolver.ORIGINS_PATH,
        ))
    return resolved_route
