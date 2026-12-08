"""Compensation native replay."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _prepare_compensated_plan_and_binding(_owner, ws):
    original = _owner.journal.read_operation(ws, operation_id="OP-one")
    old_op_raw = (ws / _owner.journal._operation_ref("OP-one")).read_bytes()
    old_plan_path = original["frozen"]["targets"][0]["path"]
    p1_raw = (ws / old_plan_path).read_bytes()
    p2 = _owner.deepcopy(original["frozen"]["targets"][0]["after_payload"])
    p2["revision"] = 2
    p2["requirements"][0]["acceptance_intent"] += " Preserve later legitimate clarification."
    p2["lineage"] = {
        "previous_plan_ref": _owner.projection.reference(old_plan_path, p1_raw),
        "change_summary": "Later legitimate current formal clarification",
        "identity_alignment": [],
    }
    p2_path = _owner.records._managed_path(p2)
    p2_raw = _owner.projection.serialized(p2)
    (ws / p2_path).parent.mkdir(parents=True, exist_ok=True)
    (ws / p2_path).write_bytes(p2_raw)
    p2_ref = _owner.projection.reference(p2_path, p2_raw)

    rid = p2["requirements"][0]["requirement_id"]
    b1 = {
        "schema_version": "newrouge.b-route-binding.v1", "plan_id": p2["plan_id"],
        "binding_revision": 1, "plan_ref": p2_ref, "stage": "3C",
        "task_mappings": [{
            "task_id": 11,
            "view_refs": [{"view": "back", "business_id": "BACK-11"}, {"view": "gameplay", "business_id": "GAME-11"}],
            "requirement_ids": [rid], "flow_ids": [], "part_kinds": ["domain_rules"],
            "roles": ["integration_only_owner"], "obligation_ids": [],
        }],
        "parts": [{"kind": "domain_rules", "applicability": "applicable",
                   "rationale": "Declared responsibility", "responsibilities": ["Preserve documented boundary"]}],
        "implementation_objects": [], "obligations": [], "manifest_refs": [], "other_verification_refs": [],
    }
    b1_path = _owner.records._managed_path(b1)
    b1_raw = _owner.projection.serialized(b1)
    (ws / b1_path).parent.mkdir(parents=True, exist_ok=True)
    (ws / b1_path).write_bytes(b1_raw)
    b1_ref = _owner.projection.reference(b1_path, b1_raw)
    return original, old_op_raw, old_plan_path, p1_raw, p2, p2_path, p2_ref, b1_path, b1_ref


def _publish_fixture_compensating_catalog(_owner, original, ws, p2_path, p2_ref, b1_path, b1_ref, owned):
    orig_before_dg = _owner.codec.raw_digest((ws / _owner.ORIGINS_PATH).read_bytes())
    orig2 = {
        "schema_version": "newrouge.b-route-origins.v1", "origins_id": "task-origins", "revision": 2,
        "tasks": [{"task_id": 11, "plan_refs": [p2_ref], "binding_refs": [b1_ref],
                   "source_refs": [owned("source_manifest", "sources/manifest.json")]}],
        "frozen_legacy_refs": [owned("source_manifest", "sources/manifest.json")],
    }
    orig2_raw = _owner.projection.serialized(orig2)
    (ws / _owner.ORIGINS_PATH).write_bytes(orig2_raw)
    orig2_ref = _owner.projection.reference(_owner.ORIGINS_PATH, orig2_raw)

    t_rows = sorted([
        {"path": p2_path, "before_digest": None, "after_digest": p2_ref["digest"],
         "verification_mode": "immutable_bytes", "codec_version": None, "projection_digest": p2_ref["digest"]},
        {"path": b1_path, "before_digest": None, "after_digest": b1_ref["digest"],
         "verification_mode": "immutable_bytes", "codec_version": None, "projection_digest": b1_ref["digest"]},
        {"path": _owner.ORIGINS_PATH, "before_digest": orig_before_dg, "after_digest": orig2_ref["digest"],
         "verification_mode": "immutable_bytes", "codec_version": None, "projection_digest": orig2_ref["digest"]},
    ], key=lambda r: r["path"])
    t_paths = [r["path"] for r in t_rows]
    base_auth = [
        pin for pin in _owner.deepcopy(_owner.commit.validate_local(ws, original)["receipt"]["authority"])
        if pin["path"] not in set(t_paths)
    ]
    rcpt2_path = "docs/planning/b-route/commits/existing-bound-chain.json"
    rcpt2 = {
        "schema_version": "newrouge.b-route-commit.v1", "operation_id": "existing-bound-chain",
        "revision": 1, "operation_digest": _owner.codec.raw_digest(b"existing-bound-chain"),
        "scopes": ["scope-main"], "authority": base_auth, "targets": t_rows,
        "plan_refs": [p2_ref], "binding_refs": [b1_ref], "resolved_definitions": [],
        "result": {"target_paths": t_paths, "scope_ids": ["scope-main"]},
    }
    rcpt2_raw = _owner.projection.serialized(rcpt2)
    (ws / rcpt2_path).write_bytes(rcpt2_raw)
    cat2 = {
        "schema_version": "newrouge.b-route-catalog.v1", "catalog_id": "catalog", "revision": 2,
        "policy_ref": _owner.projection.reference(_owner.POLICY_PATH, (ws / _owner.POLICY_PATH).read_bytes()),
        "origins_ref": orig2_ref,
        "scope_heads": [{"scope_id": "scope-main", "plan_refs": [p2_ref], "binding_refs": [b1_ref],
                         "receipt_ref": _owner.projection.reference(rcpt2_path, rcpt2_raw)}],
        "definition_owners": [], "task_index": [{"task_id": 11, "plan_refs": [p2_ref], "binding_refs": [b1_ref]}],
    }
    (ws / _owner.CATALOG_PATH).write_bytes(_owner.projection.serialized(cat2))
    _owner.records.published_bundle(ws, task_join=_owner.commit._task_join(ws))


def _probe_stale_plan_and_orphaned_inputs(_owner, original, ws, old_plan_path, p1_raw, p2, b1_ref):
    post_marker = ws / "docs/workflows/comp-post-edit.md"
    post_marker.parent.mkdir(parents=True, exist_ok=True)
    post_bytes = b"# Compensation Post-Edit\n"
    post_marker.write_bytes(post_bytes)
    triplet_before = {n: (ws / n).read_bytes() for n in _owner.adoption.TRIPLET.values()}

    stale_plan_code = None
    try:
        p1_doc = _owner.codec.strict_json_loads(p1_raw)
        _owner.compensation._preserve_plan(p2, p1_doc, p1_doc)
    except _owner.codec.CodecError as err:
        stale_plan_code = err.diagnostic.reason_code.value

    orphan_sel_code = None
    try:
        _owner.compensation.build(ws, {
            "schema_version": _owner.journal.COMPENSATION_REQUEST, "producer": "compensation",
            "operation_id": "COMP-stale", "compensates": _owner.compensation.relation_for(original),
            "selection": {"plan_ref": _owner.projection.reference(old_plan_path, p1_raw), "binding_ref": b1_ref},
            "reason": "Reject stale before plan selection",
        })
    except _owner.codec.CodecError as err:
        orphan_sel_code = err.diagnostic.reason_code.value
    return post_marker, post_bytes, triplet_before, stale_plan_code, orphan_sel_code


def _check_stale_task_before_image(_owner, original, ws, p2_ref, b1_ref, triplet_before):
    comp_req = {
        "schema_version": _owner.journal.COMPENSATION_REQUEST, "producer": "compensation",
        "operation_id": "COMP-one", "compensates": _owner.compensation.relation_for(original),
        "selection": {"plan_ref": p2_ref, "binding_ref": b1_ref},
        "reason": "Retain current formally published meaning and done Task status",
    }
    _built_snap, built_frozen = _owner.compensation.build(ws, comp_req)
    creq_rel = "request-COMP-one.json"
    (ws / creq_rel).write_bytes(_owner.projection.serialized(comp_req))
    _owner.adoption.prepare_review(ws, operation_id="COMP-one", request_ref=creq_rel)
    _owner._complete_synthetic_review_protocol(ws, "COMP-one", thread_id="compensation-independent-COMP-one")
    comp_req["host_review_ref"] = _owner.adoption.complete_review(ws, operation_id="COMP-one")["host_review_ref"]
    (ws / creq_rel).write_bytes(_owner.projection.serialized(comp_req))

    # Simulate post-review Task definition edit before prepare -> MUST reject with INPUT_STALE!
    stale_before_code = None
    m_doc = _owner.codec.strict_json_loads(triplet_before[_owner.adoption.TRIPLET["master"]])
    m_doc["master"]["tasks"][0]["acceptance"] = ["Later Task definition edit must not be overwritten"]
    (ws / _owner.adoption.TRIPLET["master"]).write_bytes(_owner.projection.serialized(m_doc))
    try:
        _owner.adoption.prepare(ws, operation_id="COMP-one", request_ref=creq_rel)
    except _owner.codec.CodecError as err:
        stale_before_code = err.diagnostic.reason_code.value
    (ws / _owner.adoption.TRIPLET["master"]).write_bytes(triplet_before[_owner.adoption.TRIPLET["master"]])
    return built_frozen, creq_rel, stale_before_code


def _publish_and_replay_real_compensation(
    _owner, ws, old_op_raw, post_marker, post_bytes, triplet_before, stale_plan_code, orphan_sel_code,
    built_frozen, creq_rel, stale_before_code,
):
    _owner.adoption.prepare(ws, operation_id="COMP-one", request_ref=creq_rel)
    _owner.adoption.reserve(ws, operation_id="COMP-one")
    _owner.commit.execute(ws, operation_id="COMP-one", stage="apply")
    _owner.commit.execute(ws, operation_id="COMP-one", stage="verify")
    pub_res = _owner.commit.execute(ws, operation_id="COMP-one", stage="publish")
    rec_res = _owner.commit.recover(ws, operation_id="COMP-one")
    graph = _owner.journal.operation_state_graph(ws)
    return {
        "ok": (
            isinstance(built_frozen, dict)
            and built_frozen.get("producer") == "compensation"
            and stale_plan_code == _owner.codec.ReasonCode.INPUT_STALE.value
            and stale_before_code == _owner.codec.ReasonCode.INPUT_STALE.value
            and orphan_sel_code == _owner.codec.ReasonCode.CONFLICT.value
            and pub_res.get("published") is True
            and rec_res.get("noop") is True
            and graph["resolved_by"].get("OP-one") == "COMP-one"
            and {n: (ws / n).read_bytes() for n in _owner.adoption.TRIPLET.values()} == triplet_before
            and post_marker.read_bytes() == post_bytes
            and (ws / _owner.journal._operation_ref("OP-one")).read_bytes() == old_op_raw
        ),
        "stale_code": stale_plan_code,
        "stale_before_code": stale_before_code,
        "orphan_sel_code": orphan_sel_code,
        "published": pub_res.get("published"),
        "recover_noop": rec_res.get("noop"),
        "resolved_by": graph["resolved_by"].get("OP-one"),
    }


def _finish_real_compensation_probe(_owner, ws: Path, owned: Any) -> dict[str, Any]:
    original, old_op_raw, old_plan_path, p1_raw, p2, p2_path, p2_ref, b1_path, b1_ref = _prepare_compensated_plan_and_binding(
        _owner, ws,
    )

    _publish_fixture_compensating_catalog(_owner, original, ws, p2_path, p2_ref, b1_path, b1_ref, owned)

    post_marker, post_bytes, triplet_before, stale_plan_code, orphan_sel_code = _probe_stale_plan_and_orphaned_inputs(
        _owner, original, ws, old_plan_path, p1_raw, p2, b1_ref,
    )

    built_frozen, creq_rel, stale_before_code = _check_stale_task_before_image(
        _owner, original, ws, p2_ref, b1_ref, triplet_before,
    )

    return _publish_and_replay_real_compensation(
        _owner, ws, old_op_raw, post_marker, post_bytes, triplet_before, stale_plan_code,
        orphan_sel_code, built_frozen, creq_rel, stale_before_code,
    )
