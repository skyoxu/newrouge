"""Scope replacement fixtures."""

from __future__ import annotations

def _seed_prior_scope_and_stale_receipt(_owner, root_path, ab_td):
    ab_ws = _owner.Path(ab_td) / "ab"
    ab_ws.mkdir()
    meta = _owner.e2e_matrix._seed_flow_ab_git_repo(ab_ws, root_path, flow_b_implemented=True)
    flow_a, flow_c = meta["flow_a"], meta["flow_c"]
    manifest_rel = meta["manifest_rel"]
    base_scope_rel = "logs/ci/2026-12-01/story-5-11-probe/base-scope.json"
    base_scope = _owner.verification_scope.build_verification_scope(
        ab_ws,
        change_roots=[{"kind": "contract", "id": meta["contract_a"]}, {"kind": "contract", "id": "Game.Core/Contracts/MapRouteContract.cs"}],
        in_scope_flow_ids=[flow_a, flow_c],
        manifest_paths=[manifest_rel],
        report_path=base_scope_rel,
    )
    trx_stale = _owner.e2e_matrix._write_raw_trx(ab_ws, "logs/ci/mvg-acceptance/stale-reward", "reward-core", "RewardTests")
    stale_reward_rcpt = _owner.e2e_matrix._write_synthetic_real_receipt(
        ab_ws,
        "stale-reward",
        scope=base_scope,
        manifest_rel=manifest_rel,
        snapshot_digest="sha256:" + "1" * 64,
        source_revision=meta["rev"],
        executed_tests=[{
            "id": "reward-core", "kind": "dotnet", "selector": "RewardTests", "status": "passed",
            "evidence_level": "domain-xunit", "evidence_tier": "domain-xunit", "evidence_authenticity": "real_runtime",
            "flows": [flow_a], "report_paths": [trx_stale], "raw_report": trx_stale,
            "total": 1, "passed": 1, "failed": 0, "skipped": 0,
            "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
            "input_authenticity": {"checked": False, "valid": True, "reason": "domain_xunit"},
            "executed_at": "2026-12-01T00:00:00Z",
        }],
    )
    return ab_ws, meta, flow_a, flow_c, manifest_rel, base_scope_rel, base_scope, stale_reward_rcpt


def _publish_replacement_binding_evidence(_owner, ab_ws, flow_a):
    p1_plan_rel = "docs/planning/b-route/plans/P1.plan.v1.json"
    p1_bind_v1_rel = "docs/planning/b-route/bindings/P1.binding.v1.json"
    p1_bind_v2_rel = "docs/planning/b-route/bindings/P1.binding.v2.json"
    p1_v1_raw = (ab_ws / p1_bind_v1_rel).read_bytes()
    p1_plan_raw = (ab_ws / p1_plan_rel).read_bytes()
    p1_bdoc = _owner.codec.strict_json_loads(p1_v1_raw)
    p1_bdoc["binding_revision"] = 2
    p1_bdoc["obligations"] = [{
        "id": "OB-REWARD-COMP-511",
        "flow_ids": [flow_a],
        "requirement_ids": ["FR-1"],
        "task_ids": [84],
        "test_ids": ["reward-core"],
        "responsibility": "Compensated reward binding verification.",
        "verification_refs": [],
    }]
    p1_v2_raw = _owner.projection.serialized(p1_bdoc)
    (ab_ws / p1_bind_v2_rel).write_bytes(p1_v2_raw)
    assert (ab_ws / p1_bind_v1_rel).read_bytes() == p1_v1_raw
    p1_plan_ref = _owner.e2e_matrix._canonical_ref(ab_ws, "newrouge.b-route-plan.v1", p1_plan_rel, "P1", revision=1)
    b1_v2_ref = _owner.e2e_matrix._canonical_ref(ab_ws, "newrouge.b-route-binding.v1", p1_bind_v2_rel, "P1", revision=2)
    ab_rcpt_rel = "docs/planning/b-route/commits/OP-ab-p1-comp-511.json"
    ab_rcpt_doc = {
        "schema_version": "newrouge.b-route-commit.v1",
        "operation_id": "OP-ab-p1-comp-511",
        "revision": 1,
        "operation_digest": _owner.codec.canonical_digest({"operation_id": "OP-ab-p1-comp-511", "after": _owner.codec.raw_digest(p1_v2_raw)}),
        "scopes": ["S1"],
        "authority": [
            {"path": p1_bind_v1_rel, "before_digest": _owner.codec.raw_digest(p1_v1_raw), "after_digest": _owner.codec.raw_digest(p1_v1_raw)},
            {"path": p1_plan_rel, "before_digest": _owner.codec.raw_digest(p1_plan_raw), "after_digest": _owner.codec.raw_digest(p1_plan_raw)},
        ],
        "targets": [{
            "path": p1_bind_v2_rel,
            "before_digest": None,
            "after_digest": _owner.codec.raw_digest(p1_v2_raw),
            "verification_mode": "immutable_bytes",
            "codec_version": None,
            "projection_digest": _owner.codec.raw_digest(p1_v2_raw),
        }],
        "plan_refs": [p1_plan_ref],
        "binding_refs": [b1_v2_ref],
        "resolved_definitions": [],
        "result": {"target_paths": [p1_bind_v2_rel], "scope_ids": ["S1"]},
    }
    ab_rcpt_raw = _owner.projection.serialized(ab_rcpt_doc)
    checked_ab_rcpt = _owner.records.validate_record(ab_rcpt_raw, path=ab_rcpt_rel)
    if not checked_ab_rcpt.ok:
        raise _owner.codec.CodecError(checked_ab_rcpt.diagnostic)
    (ab_ws / ab_rcpt_rel).parent.mkdir(parents=True, exist_ok=True)
    (ab_ws / ab_rcpt_rel).write_bytes(ab_rcpt_raw)
    ab_rcpt_ref = _owner.projection.reference(ab_rcpt_rel, ab_rcpt_raw)
    return b1_v2_ref, ab_rcpt_ref


def _revalidate_selected_verification_scope(
    _owner, ab_ws, flow_a, flow_c, base_scope_rel, base_scope, b1_v2_ref, ab_rcpt_ref,
):
    ab_cat = _owner.codec.strict_json_loads((ab_ws / _owner.CATALOG_PATH).read_bytes())
    ab_cat["revision"] = 2
    for sh in ab_cat["scope_heads"]:
        if sh["scope_id"] == "S1":
            sh["binding_refs"] = [b1_v2_ref]
            sh["receipt_ref"] = ab_rcpt_ref
    for ti in ab_cat["task_index"]:
        if ti["task_id"] in (84, 114, 200):
            ti["binding_refs"] = [
                b1_v2_ref if r.get("entity_id") == "P1" else r for r in ti["binding_refs"]
            ]
    (ab_ws / _owner.CATALOG_PATH).write_bytes(_owner.projection.serialized(ab_cat))

    reval = _owner.verification_scope.revalidate_verification_scope(
        ab_ws,
        base_scope_rel,
        prior_conclusions=[
            {"conclusion_id": "conc-reward", "flow_ids": [flow_a], "task_ids": [84]},
            {"conclusion_id": "conc-continue", "flow_ids": [flow_c], "task_ids": [60]},
        ],
    )
    post_scope = reval.get("replacement_scope") or {}
    post_scope_rel = "logs/ci/2026-12-01/story-5-11-probe/post-scope.json"
    (ab_ws / post_scope_rel).parent.mkdir(parents=True, exist_ok=True)
    (ab_ws / post_scope_rel).write_bytes(_owner.projection.serialized(post_scope))

    affected_scope_invalidated = (
        base_scope.get("ok") is True
        and reval.get("ok") is True
        and reval.get("stale") is True
        and reval.get("replacement_scope_id") != reval.get("old_scope_id")
        and "conc-reward" in (reval.get("invalidated_prior_conclusions") or [])
    )
    unaffected_flow_reusable = (
        reval.get("ok") is True
        and "conc-continue" in (reval.get("retained_prior_conclusions") or [])
        and flow_c not in (reval.get("invalidated_flows") or [])
    )
    return reval, post_scope, post_scope_rel, affected_scope_invalidated, unaffected_flow_reusable


def _seed_independent_raw_snapshot_receipts(_owner, ab_ws, meta, flow_c, manifest_rel, post_scope):
    trx_a = _owner.e2e_matrix._write_raw_trx(ab_ws, "logs/ci/mvg-acceptance/snap-a", "map-core", "MapRouteTests")
    trx_b = _owner.e2e_matrix._write_raw_trx(ab_ws, "logs/ci/mvg-acceptance/snap-b", "map-core", "MapRouteTests")
    rcpt_snap_a = _owner.e2e_matrix._write_synthetic_real_receipt(
        ab_ws,
        "snap-a",
        scope=post_scope,
        manifest_rel=manifest_rel,
        snapshot_digest="sha256:" + "a" * 64,
        source_revision=meta["rev"],
        executed_tests=[{
            "id": "map-core", "kind": "dotnet", "selector": "MapRouteTests", "status": "passed",
            "evidence_level": "domain-xunit", "evidence_tier": "domain-xunit", "evidence_authenticity": "real_runtime",
            "flows": [flow_c], "report_paths": [trx_a], "raw_report": trx_a,
            "total": 1, "passed": 1, "failed": 0, "skipped": 0,
            "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
            "input_authenticity": {"checked": False, "valid": True, "reason": "domain_xunit"},
            "executed_at": "2026-12-01T00:01:00Z",
        }],
    )
    rcpt_snap_b = _owner.e2e_matrix._write_synthetic_real_receipt(
        ab_ws,
        "snap-b",
        scope=post_scope,
        manifest_rel=manifest_rel,
        snapshot_digest="sha256:" + "b" * 64,
        source_revision="2" * 40,
        executed_tests=[{
            "id": "map-core", "kind": "dotnet", "selector": "MapRouteTests", "status": "passed",
            "evidence_level": "domain-xunit", "evidence_tier": "domain-xunit", "evidence_authenticity": "real_runtime",
            "flows": [flow_c], "report_paths": [trx_b], "raw_report": trx_b,
            "total": 1, "passed": 1, "failed": 0, "skipped": 0,
            "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
            "input_authenticity": {"checked": False, "valid": True, "reason": "domain_xunit"},
            "executed_at": "2026-12-01T00:02:00Z",
        }],
    )
    return rcpt_snap_a, rcpt_snap_b
