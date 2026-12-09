"""Formal binding records."""

from __future__ import annotations

from _b_route_reward_incremental_binding_formal_flow_lineage import _compare_public_origin_and_live_task_assignments
from _b_route_reward_incremental_binding_formal_flow_lineage import _verify_single_flow_and_stage_obligation_membership
from pathlib import Path
from typing import Any


def _read_all_reward_binding_records(
    _owner, diagnostics, plan_id, adoption_op_id, compile_op_id, ch4_op_id, s5_op_id, root,
):
    plan_rel = f"docs/planning/b-route/plans/{plan_id}/1.json"
    b1_rel = f"docs/planning/b-route/bindings/{plan_id}/1.json"
    b2_rel = f"docs/planning/b-route/bindings/{plan_id}/2.json"
    b3_rel = f"docs/planning/b-route/bindings/{plan_id}/3.json"
    adopt_rel = f"docs/planning/b-route/commits/{adoption_op_id}.json"
    c3c_rel = f"docs/planning/b-route/commits/{compile_op_id}.json"
    ch4_rel = f"docs/planning/b-route/commits/{ch4_op_id}.json"
    s5_rel = f"docs/planning/b-route/commits/{s5_op_id}.json"

    formal_rels = (
        _owner.CATALOG_PATH,
        _owner.POLICY_PATH,
        _owner.ORIGINS_PATH,
        plan_rel,
        b1_rel,
        b2_rel,
        b3_rel,
        adopt_rel,
        c3c_rel,
        ch4_rel,
        s5_rel,
    )
    loaded: dict[str, _owner.Any] = {}
    record_digests: dict[str, str | None] = {}
    schema_valid: dict[str, bool] = {}

    for rel in formal_rels:
        doc, dg, raw = _owner._safe_read_json(root, rel, diagnostics, allow_logs=False)
        loaded[rel] = doc
        record_digests[rel] = dg
        if raw is not None:
            chk = _owner.records.validate_record(raw, path=rel)
            schema_valid[rel] = bool(chk.ok)
            if not chk.ok and chk.diagnostic is not None:
                diagnostics.append(chk.diagnostic.to_dict())
        else:
            schema_valid[rel] = False

    cat_doc = loaded.get(_owner.CATALOG_PATH)
    origins_doc = loaded.get(_owner.ORIGINS_PATH)
    plan_doc = loaded.get(plan_rel)
    b1_doc = loaded.get(b1_rel)
    b2_doc = loaded.get(b2_rel)
    b3_doc = loaded.get(b3_rel)
    adopt_doc = loaded.get(adopt_rel)
    c3c_doc = loaded.get(c3c_rel)
    ch4_doc = loaded.get(ch4_rel)
    s5_doc = loaded.get(s5_rel)
    return plan_rel, b2_rel, b3_rel, record_digests, schema_valid, cat_doc, origins_doc, plan_doc, b1_doc, b2_doc, b3_doc, adopt_doc, c3c_doc, ch4_doc, s5_doc


def _select_active_stage5_binding(
    _owner, diagnostics, plan_id, b3_rel, root, cat_doc, origins_doc, b1_doc, b2_doc, b3_doc,
):
    active_binding_doc = b3_doc
    active_binding_rel = b3_rel
    if isinstance(cat_doc, dict):
        for sh in cat_doc.get("scope_heads") or []:
            if not isinstance(sh, dict):
                continue
            for bref in sh.get("binding_refs") or []:
                if isinstance(bref, dict) and bref.get("entity_id") == plan_id and type(bref.get("path")) is str:
                    if bref["path"] != b3_rel:
                        active_binding_rel = bref["path"]
                        extra_b, _, extra_raw = _owner._safe_read_json(root, active_binding_rel, diagnostics, allow_logs=False)
                        if extra_raw is not None:
                            chk_e = _owner.records.validate_record(extra_raw, path=active_binding_rel)
                            if not chk_e.ok and chk_e.diagnostic is not None:
                                diagnostics.append(chk_e.diagnostic.to_dict())
                        if isinstance(extra_b, dict):
                            active_binding_doc = extra_b
                    break

    stages_ok = (
        isinstance(b1_doc, dict) and b1_doc.get("stage") == "3C" and b1_doc.get("binding_revision") == 1
        and isinstance(b2_doc, dict) and b2_doc.get("stage") == "4" and b2_doc.get("binding_revision") == 2
        and isinstance(b3_doc, dict) and b3_doc.get("stage") == "5" and b3_doc.get("binding_revision") == 3
        and isinstance(active_binding_doc, dict) and active_binding_doc.get("stage") == "5"
        and isinstance(cat_doc, dict) and type(cat_doc.get("revision")) is int and cat_doc["revision"] >= 4
        and isinstance(origins_doc, dict) and type(origins_doc.get("revision")) is int and origins_doc["revision"] >= 3
    )
    if not stages_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REVISION_MISMATCH,
            _owner.codec.Stage.BUNDLE,
            plan_id,
            {"b1_stage": "3C", "b2_stage": "4", "b3_stage": "5", "catalog_revision_min": 4, "origins_revision_min": 3},
            {
                "b1_stage": (b1_doc or {}).get("stage") if isinstance(b1_doc, dict) else None,
                "b2_stage": (b2_doc or {}).get("stage") if isinstance(b2_doc, dict) else None,
                "b3_stage": (b3_doc or {}).get("stage") if isinstance(b3_doc, dict) else None,
                "catalog_revision": (cat_doc or {}).get("revision") if isinstance(cat_doc, dict) else None,
                "origins_revision": (origins_doc or {}).get("revision") if isinstance(origins_doc, dict) else None,
            },
            _owner.CATALOG_PATH,
        ))
    return active_binding_doc, active_binding_rel


def _summarize_dual_lineage(
    _owner, start_len, diagnostics, b2_rel, b3_rel, adoption_op_id, record_digests, schema_valid,
    cat_doc, origins_doc, plan_doc, b1_doc, b2_doc, b3_doc, adopt_doc, c3c_doc, ch4_doc, s5_doc,
    active_binding_doc, active_binding_rel, single_flow_preserved, membership_consistent,
    origin_res_summary,
):
    pre_task_ok = (
        isinstance(adopt_doc, dict)
        and adopt_doc.get("operation_id") == adoption_op_id
        and adopt_doc.get("revision") == 1
        and adopt_doc.get("binding_refs") == []
        and not any(isinstance(s, str) and s.startswith("task:") for s in (adopt_doc.get("scopes") or []))
        and not any(
            isinstance(t, dict) and str(t.get("path") or "").startswith(".taskmaster/")
            for t in (adopt_doc.get("targets") or [])
        )
    )
    post_adoption_ok = (
        isinstance(c3c_doc, dict)
        and any(t.get("verification_mode") == "task_definition_projection" for t in (c3c_doc.get("targets") or []) if isinstance(t, dict))
        and f"task:{_owner.EXPECTED_PRODUCER_TASK_ID}" in (c3c_doc.get("scopes") or [])
        and f"task:{_owner.EXPECTED_CONSUMER_TASK_ID}" in (c3c_doc.get("scopes") or [])
        and isinstance(ch4_doc, dict)
        and any(b.get("path") == b2_rel for b in (ch4_doc.get("binding_refs") or []) if isinstance(b, dict))
        and isinstance(s5_doc, dict)
        and any(b.get("path") == b3_rel for b in (s5_doc.get("binding_refs") or []) if isinstance(b, dict))
    )
    if not (pre_task_ok and post_adoption_ok):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "dual_lineage",
            {"pre_task_adoption_verified": True, "post_adoption_incremental_verified": True},
            {"pre_task_adoption_verified": pre_task_ok, "post_adoption_incremental_verified": post_adoption_ok},
            _owner.CATALOG_PATH,
        ))

    return (
        {
            "ok": len(diagnostics) == start_len,
            "record_digests": record_digests,
            "schema_valid": schema_valid,
            "single_flow_preserved": single_flow_preserved,
            "membership_consistent": membership_consistent,
            "origin_resolution": origin_res_summary,
            "pre_task_lineage_verified": pre_task_ok,
            "post_adoption_incremental_lineage_verified": post_adoption_ok,
            "active_stage5_binding_path": active_binding_rel,
        },
        {
            "catalog": cat_doc,
            "origins": origins_doc,
            "plan": plan_doc,
            "b1": b1_doc,
            "b2": b2_doc,
            "b3": b3_doc,
            "active_binding": active_binding_doc,
            "active_stage5_binding_path": active_binding_rel,
            "ch4_receipt": ch4_doc,
        },
    )


def _verify_ac2_dual_lineage_and_shared_publication(_owner, root: Path, plan_id: str, adoption_op_id: str, compile_op_id: str, ch4_op_id: str, s5_op_id: str, diagnostics: list[dict[str, Any]], *, iset_by_tid: dict[int, dict[str, Any]] | None) -> tuple[dict[str, Any], dict[str, Any]]:
    start_len = len(diagnostics)

    plan_rel, b2_rel, b3_rel, record_digests, schema_valid, cat_doc, origins_doc, plan_doc, b1_doc, b2_doc, b3_doc, adopt_doc, c3c_doc, ch4_doc, s5_doc = _read_all_reward_binding_records(
        _owner, diagnostics, plan_id, adoption_op_id, compile_op_id, ch4_op_id, s5_op_id, root,
    )

    # Active Stage-5 binding in catalog (revision >= 3, forward-compatible if later stories bump revision)
    active_binding_doc, active_binding_rel = _select_active_stage5_binding(
        _owner, diagnostics, plan_id, b3_rel, root, cat_doc, origins_doc, b1_doc, b2_doc, b3_doc,
    )

    # Single Flow identity & Requirement verification/route membership preservation
    single_flow_preserved, membership_consistent = _verify_single_flow_and_stage_obligation_membership(
        _owner, diagnostics, plan_rel, plan_id, b3_rel, cat_doc, plan_doc, b1_doc, active_binding_doc,
    )

    # Reverse task_index & Story 3.3 resolve_task_origin parity
    origin_res_summary = _compare_public_origin_and_live_task_assignments(
        _owner, diagnostics, plan_id, root, cat_doc, origins_doc, iset_by_tid,
    )

    # Dual-path lineage proof: Path 1 (pre-Task rev 1) -> Path 2 (incremental rev 2..4)
    return _summarize_dual_lineage(
        _owner, start_len, diagnostics, b2_rel, b3_rel, adoption_op_id, record_digests, schema_valid,
        cat_doc, origins_doc, plan_doc, b1_doc, b2_doc, b3_doc, adopt_doc, c3c_doc, ch4_doc, s5_doc,
        active_binding_doc, active_binding_rel, single_flow_preserved, membership_consistent,
        origin_res_summary,
    )
