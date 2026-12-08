"""Replan replay."""

from __future__ import annotations

from typing import Any


def _prepare_aligned_reward_replan_revision(_owner, plan_id, plan_doc, plan_rel):
    rev2_path = f"docs/planning/b-route/plans/{plan_id}/2.json"
    flow_id = plan_doc["definitions"]["flows"][0]["id"]
    flow_rationale = "Retain combat-reward-return stable Flow identity on explicit revision 2 replan."
    identity_rows = [
        {"kind": "flow", "previous_id": flow_id, "current_id": flow_id, "rationale": flow_rationale},
        *[
            {"kind": "command", "previous_id": c["id"], "current_id": c["id"],
             "rationale": f"Retain command {c['id']} identity."}
            for c in plan_doc["definitions"]["commands"]
        ],
        *[
            {"kind": "state", "previous_id": s["id"], "current_id": s["id"],
             "rationale": f"Retain state {s['id']} identity."}
            for s in plan_doc["definitions"]["states"]
        ],
    ]
    rev2_valid = _owner.copy.deepcopy(plan_doc)
    rev2_valid["revision"] = 2
    rev2_valid["lineage"] = {
        "previous_plan_ref": {
            "path": plan_rel,
            "schema_version": "newrouge.b-route-plan.v1",
            "entity_id": plan_id,
            "revision": 1,
            "digest": _owner.codec.canonical_digest(plan_doc),
            "verification_mode": "canonical",
            "codec_version": _owner.codec.CODEC_VERSION,
        },
        "change_summary": "Explicit revision 2 replan preserving combat-reward-return Flow and command/state identities.",
        "identity_alignment": identity_rows,
    }

    def _bump_owner_rev(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("owner_plan_id") == plan_id and node.get("owner_revision") == 1:
                node["owner_revision"] = 2
            for val in node.values():
                _bump_owner_rev(val)
        elif isinstance(node, list):
            for item in node:
                _bump_owner_rev(item)

    _bump_owner_rev(rev2_valid["definitions"])
    rev2_schema_check = _owner.records.validate_record(_owner._encode_json_bytes(rev2_valid), path=rev2_path)
    alignment_spec = {
        "flows": [{"candidate_id": _owner.EXPECTED_LOGICAL_FLOW_KEY, "mode": "reuse",
                   "stable_id": flow_id, "rationale": flow_rationale}]
    }
    allocs_spec = {"flows": {_owner.EXPECTED_LOGICAL_FLOW_KEY: flow_id}}
    rev2_lineage_ok = False
    try:
        _owner.adoption_svc.validate_lineage(rev2_valid, alignment_spec, allocs_spec, plan_doc)
        rev2_lineage_ok = True
    except _owner.codec.CodecError:
        rev2_lineage_ok = False
    return rev2_path, identity_rows, rev2_valid, rev2_schema_check, alignment_spec, allocs_spec, rev2_lineage_ok


def _verify_exact_replan_lineage_rejections(
    _owner, diagnostics, probes, plan_doc, rev2_path, identity_rows, rev2_valid, rev2_schema_check,
    alignment_spec, allocs_spec, rev2_lineage_ok,
):
    rev2_missing_ref = _owner.copy.deepcopy(rev2_valid)
    rev2_missing_ref["lineage"]["previous_plan_ref"] = None
    rev2_missing_ref["lineage"]["identity_alignment"] = []
    neg_a_schema = _owner.records.validate_record(_owner._encode_json_bytes(rev2_missing_ref), path=rev2_path)
    neg_a_lineage_blocked = False
    try:
        _owner.adoption_svc.validate_lineage(rev2_missing_ref, alignment_spec, allocs_spec, plan_doc)
    except _owner.codec.CodecError:
        neg_a_lineage_blocked = True

    rev2_unaligned = _owner.copy.deepcopy(rev2_valid)
    rev2_unaligned["lineage"]["identity_alignment"] = [
        row for row in identity_rows if row["kind"] != "flow"
    ]
    neg_b_lineage_blocked = False
    try:
        _owner.adoption_svc.validate_lineage(rev2_unaligned, alignment_spec, allocs_spec, plan_doc)
    except _owner.codec.CodecError:
        neg_b_lineage_blocked = True

    p3_ok = bool(
        rev2_schema_check.ok
        and rev2_lineage_ok
        and (not neg_a_schema.ok or neg_a_lineage_blocked)
        and neg_b_lineage_blocked
    )
    probes["explicit_replan_lineage"] = {
        "ok": p3_ok,
        "valid_rev2_schema_ok": bool(rev2_schema_check.ok),
        "valid_rev2_lineage_ok": rev2_lineage_ok,
        "missing_previous_ref_blocked": bool(not neg_a_schema.ok or neg_a_lineage_blocked),
        "unaligned_flow_lineage_blocked": neg_b_lineage_blocked,
    }
    if not p3_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "ac4_probe_replan_lineage",
            "valid rev2 passes and missing/unaligned replan lineage is rejected",
            probes["explicit_replan_lineage"],
            None,
        ))
