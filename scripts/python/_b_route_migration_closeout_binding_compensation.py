"""Binding compensation."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _stage_binding_compensation_for_obligations(
    _owner, iso, b5_doc, req_rel, operation_id, req_path, rationale_note,
):
    obl_specs: list[dict[str, _owner.Any]] = []
    for idx, obl in enumerate(b5_doc.get("obligations") or []):
        plain_resp, meta = _owner.s5_obligations._parse_stage5_obl_meta(obl["responsibility"])
        resp = f"{plain_resp} [{rationale_note}]" if idx == 0 else plain_resp
        eff_flows = sorted(set(obl["flow_ids"]) | set(meta.get("manifest_flow_ids") or []))
        spec: dict[str, _owner.Any] = {
            "id": obl["id"],
            "task_ids": list(meta.get("task_ids") or []),
            "requirement_ids": list(obl["requirement_ids"]),
            "flow_ids": eff_flows,
            "test_ids": list(obl["test_ids"]),
            "category": str(meta.get("category") or "current_new"),
            "responsibility": resp,
            "verification_refs": _owner.deepcopy(obl["verification_refs"]),
        }
        if meta.get("exemption_basis") is not None:
            spec["exemption_basis"] = meta["exemption_basis"]
        if meta.get("exemption_rationale") is not None:
            spec["exemption_rationale"] = meta["exemption_rationale"]
        obl_specs.append(spec)
    s5_req = {
        "schema_version": _owner.s5_obligations.REQUEST_SCHEMA,
        "producer": _owner.s5_obligations.PRODUCER,
        "operation_id": operation_id,
        "plan_id": _owner.dual_path.DEFAULT_PLAN_ID,
        "scope_id": "combat-reward-return",
        "manifest_refs": _owner.deepcopy(b5_doc.get("manifest_refs", [])),
        "other_verification_refs": _owner.deepcopy(b5_doc.get("other_verification_refs", [])),
        "obligations": obl_specs,
    }
    req_path.write_bytes(_owner.projection.serialized(s5_req))
    _owner.s5_obligations.prepare(iso, operation_id=operation_id, request_ref=req_rel)
    _owner.s5_obligations.reserve(iso, operation_id=operation_id)


def _collect_stage4_required_obligations(_owner, plan_doc, b5_doc):
    s4_sem = _owner.ch4_binding.extract_stage4_semantics(plan_doc, b5_doc)
    ui = s4_sem["ui_slice"]
    ch4_obls: list[dict[str, _owner.Any]] = []
    for obl in b5_doc.get("obligations") or []:
        plain_resp, meta = _owner.s5_obligations._parse_stage5_obl_meta(obl["responsibility"])
        ch4_obls.append({
            "id": obl["id"],
            "requirement_ids": list(obl["requirement_ids"]),
            "flow_ids": list(obl["flow_ids"]),
            "test_ids": list(obl["test_ids"]),
            "responsibility": plain_resp,
            "task_ids": list(meta.get("task_ids") or [134, 135]),
            "verification_refs": _owner.deepcopy(obl["verification_refs"]),
        })
    return s4_sem, ui, ch4_obls


def _stage_binding_compensation_for_stage4(
    _owner, iso, b5_doc, req_rel, operation_id, req_path, rationale_note, s4_sem, ui, ch4_obls,
):
    ch4_req = {
        "schema_version": _owner.ch4_binding.REQUEST_SCHEMA,
        "producer": _owner.ch4_binding.PRODUCER,
        "operation_id": operation_id,
        "plan_id": _owner.dual_path.DEFAULT_PLAN_ID,
        "scope_id": "combat-reward-return",
        "reason": rationale_note,
        "commands": [{k: v for k, v in c.items() if k != "kind"} for c in s4_sem["commands"]],
        "read_only_states": [{k: v for k, v in s.items() if k != "kind"} for s in s4_sem["read_only_states"]],
        "adapters": [
            {
                "id": a["id"],
                "dependencies": list(a["dependencies"]),
                "lifecycle": a["lifecycle_spec"],
                "arbitrates_domain_rules": False,
                "direct_state_mutation": False,
                "responsible_task_ids": list(a["responsible_task_ids"]),
                "availability": a["availability"],
                "expected_type": a["expected_type"],
                "target_ref": _owner.deepcopy(a["target_ref"]),
                "later_checks": list(a["later_checks"]),
                "handoff": a["handoff"] or f"adapter:{a['id']}",
            }
            for a in s4_sem["adapters"]
        ],
        "bindings": [
            {
                "id": b["id"],
                "control_to_target": _owner.deepcopy(b["control_to_target"]),
                "responsible_task_ids": list(b["responsible_task_ids"]),
                "availability": b["availability"],
                "expected_type": b["expected_type"],
                "target_ref": _owner.deepcopy(b["target_ref"]),
                "later_checks": list(b["later_checks"]),
                "handoff": b["handoff"] or f"binding:{b['id']}",
            }
            for b in s4_sem["bindings"]
        ],
        "scenes_and_resources": [
            {
                "id": sr["id"],
                "kind": sr["kind"],
                "scene_entry": list(sr["scene_entry"]),
                "scene_return": list(sr["scene_return"]),
                "responsible_task_ids": list(sr["responsible_task_ids"]),
                "availability": sr["availability"],
                "expected_type": sr["expected_type"],
                "target_ref": _owner.deepcopy(sr["target_ref"]),
                "later_checks": list(sr["later_checks"]),
                "handoff": sr["handoff"] or f"{sr['kind']}:{sr['id']}",
            }
            for sr in s4_sem["scenes_and_resources"]
        ],
        "obligations": ch4_obls,
        "other_verification_refs": _owner.deepcopy(b5_doc.get("other_verification_refs", [])),
        "ui_slice": {
            "applicable": bool(ui["applicable"]),
            "rationale": f"{ui['rationale']} [{rationale_note}]",
            "inputs": list(ui["inputs"]),
            "methods": list(ui["methods"]),
            "wiring": list(ui["wiring"]),
            "human_zones": list(ui["human_zones"]),
            "modified_zones": [],
            "direct_state_writes": [],
        },
    }
    req_path.write_bytes(_owner.projection.serialized(ch4_req))
    _owner.ch4_binding.prepare(iso, operation_id=operation_id, request_ref=req_rel)
    _owner.ch4_binding.reserve(iso, operation_id=operation_id)


def _publish_and_verify_revised_binding(_owner, iso, b5_dg, operation_id):
    _owner.commit.execute(iso, operation_id=operation_id, stage="apply")
    _owner.commit.execute(iso, operation_id=operation_id, stage="verify")
    pub = _owner.commit.execute(iso, operation_id=operation_id, stage="publish")
    graph = _owner.journal.operation_state_graph(iso)
    assert pub.get("published") is True
    assert all(
        op["operation_id"] in graph["terminals"] or op["operation_id"] in graph["resolved_by"]
        for op in graph["operations"]
    )
    _owner.records.published_bundle(iso, task_join=_owner.commit._task_join(iso))
    b6_raw = _owner._read_bytes(iso, _owner.BINDING_6_REL)
    cat_after_raw, cat_after = _owner._read_json(iso, _owner.CATALOG_PATH)
    assert b6_raw is not None and cat_after_raw is not None and isinstance(cat_after, dict)
    commit_rel = f"docs/planning/b-route/commits/{operation_id}.json"
    return {
        "operation_id": operation_id,
        "commit_path": commit_rel,
        "binding_path": _owner.BINDING_6_REL,
        "binding_digest": _owner.codec.raw_digest(b6_raw),
        "before_binding_digest": b5_dg,
        "catalog_revision": cat_after["revision"],
        "catalog_digest": _owner.codec.raw_digest(cat_after_raw),
        "updated_scopes": list(pub.get("scope_ids") or []),
    }


def _publish_binding_compensation_rev6(_owner, iso: Path, *, operation_id: str, rationale_note: str, target_stage: str) -> dict[str, Any]:
    """Publish a governed Stage-5 or Stage-4 binding revision (5.json -> 6.json) via journal + commit.execute."""
    _, plan_doc = _owner._read_json(iso, _owner.PLAN_1_REL)
    b5_raw, b5_doc = _owner._read_json(iso, _owner.BINDING_5_REL)
    assert isinstance(plan_doc, dict) and b5_raw is not None and isinstance(b5_doc, dict)
    b5_dg = _owner.codec.raw_digest(b5_raw)
    req_rel = f"logs/ci/2026-12-01/story-5-11-probe/{operation_id}.request.json"
    req_path = iso / req_rel
    req_path.parent.mkdir(parents=True, exist_ok=True)

    if target_stage == "5":
        _stage_binding_compensation_for_obligations(
            _owner, iso, b5_doc, req_rel, operation_id, req_path, rationale_note,
        )
    elif target_stage == "4":
        s4_sem, ui, ch4_obls = _collect_stage4_required_obligations(_owner, plan_doc, b5_doc)
        _stage_binding_compensation_for_stage4(
            _owner, iso, b5_doc, req_rel, operation_id, req_path, rationale_note, s4_sem, ui, ch4_obls,
        )
    else:
        _owner._fail(_owner.codec.ReasonCode.INVALID_ARGUMENT, "target_stage in ('4', '5')", target_stage, entity_id=operation_id)

    return _publish_and_verify_revised_binding(_owner, iso, b5_dg, operation_id)
