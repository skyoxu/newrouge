"""Scope invalidation."""

from __future__ import annotations

from _b_route_migration_closeout_scope_replacement_fixtures import _publish_replacement_binding_evidence
from _b_route_migration_closeout_scope_replacement_fixtures import _revalidate_selected_verification_scope
from _b_route_migration_closeout_scope_replacement_fixtures import _seed_independent_raw_snapshot_receipts
from _b_route_migration_closeout_scope_replacement_fixtures import _seed_prior_scope_and_stale_receipt
from pathlib import Path
from typing import Any


def _observe_pre_change_inputs_and_read_models(_owner, iso):
    ptrs_before = {
        rel: (_owner.codec.raw_digest(raw) if (raw := _owner._read_bytes(iso, rel, optional=True)) is not None else None)
        for rel in _owner.PROTECTED_KNOWLEDGE_POINTERS
    }

    # (1) Baseline before binding compensation (binding rev 5.json) on real Reward workspace.
    base_is_134 = _owner.input_set.resolve_input_set(iso, 134)

    # Seed a baseline Chapter 5 readiness + reconciliation record pinned to pre-compensation InputSet.
    rec_rel = "logs/ci/chapter5/reconciliation/task-134.json"
    rec_doc = {
        "schema_version": "newrouge.b-route-chapter5-reconciliation.v1",
        "route": "B",
        "task_id": "134",
        "input_set_digest": base_is_134["input_set_digest"],
        "applicable_set_digest": base_is_134["applicable_set_digest"],
        "readiness": "READY",
        "blocking_findings": [],
        "concerns": [],
    }
    rec_raw = _owner.projection.serialized(rec_doc)
    rec_path = iso / rec_rel
    rec_path.parent.mkdir(parents=True, exist_ok=True)
    rec_path.write_bytes(rec_raw)
    rdy_doc = {
        "schema_version": "newrouge.chapter5-readiness.v1",
        "b_route_schema_version": "newrouge.b-route-chapter5-readiness.v1",
        "route": "B",
        "task_id": "134",
        "reconciliation_path": rec_rel,
        "reconciliation_sha256": _owner.codec.raw_digest(rec_raw),
        "input_fingerprint": base_is_134["input_set_digest"],
        "input_set_digest": base_is_134["input_set_digest"],
        "applicable_set_digest": base_is_134["applicable_set_digest"],
        "cache_key": {
            "route": "B",
            "task_id": "134",
            "input_set_digest": base_is_134["input_set_digest"],
            "applicable_set_digest": base_is_134["applicable_set_digest"],
        },
        "readiness": "READY",
        "closure_allowed": True,
        "blocking_findings": [],
        "concerns": [],
        "runtime_verified": False,
        "default_b_enabled": False,
    }

    proj_before = _owner.knowledge_projection.build_b_route_knowledge_projection(
        iso, mode="workspace_preview", compute_impact=False,
    )
    page_before = _owner.planning_page.inspect_planning_page_state(
        iso, mode="workspace_preview", _projection=proj_before,
    )
    return ptrs_before, base_is_134, rec_doc, rdy_doc, proj_before, page_before


def _verify_local_binding_change_invalidates_readiness(_owner, iso, base_is_134, rec_doc, rdy_doc):
    bind_comp = _owner._publish_binding_compensation_rev6(
        iso,
        operation_id="OP-bind-comp-selective-511",
        rationale_note="Selective compensation invalidating reward scope while preserving unaffected scope",
        target_stage="5",
    )

    # (3) Re-read Task InputSet & Chapter 5 readiness: affected Task 134 MUST invalidate!
    post_is_134 = _owner.input_set.resolve_input_set(iso, 134, baseline=base_is_134)
    freshness_134 = post_is_134.get("freshness") or {}
    task_input_set_invalidated = (
        base_is_134.get("ok") is True
        and post_is_134.get("valid_input_set") is True
        and freshness_134.get("fresh") is False
        and post_is_134.get("input_set_digest") != base_is_134.get("input_set_digest")
    )

    rdy_fresh_ok, rdy_fresh_reason = _owner.ch5_readiness.validate_b_route_readiness_freshness(
        iso,
        task_id="134",
        reconciliation=rec_doc,
        readiness=rdy_doc,
    )
    ch5_readiness_invalidated = (rdy_fresh_ok is False) and bool(rdy_fresh_reason)
    return bind_comp, post_is_134, task_input_set_invalidated, rdy_fresh_reason, ch5_readiness_invalidated


def _verify_stale_and_partial_verdicts_remain_blocked(
    _owner, ab_ws, flow_a, manifest_rel, base_scope_rel, stale_reward_rcpt, post_scope_rel, rcpt_snap_a,
    rcpt_snap_b,
):
    verdict_stale_reward = _owner.completion_verdict.evaluate_completion_verdict(
        ab_ws,
        level="flow",
        flow_id=flow_a,
        manifest_path=manifest_rel,
        verification_scope_path=base_scope_rel,
        receipt_paths=[stale_reward_rcpt],
    )
    verdict_cross_snap = _owner.completion_verdict.evaluate_completion_verdict(
        ab_ws,
        level="milestone",
        manifest_path=manifest_rel,
        verification_scope_path=post_scope_rel,
        receipt_paths=[rcpt_snap_a, rcpt_snap_b],
    )
    verdict_partial_full = _owner.completion_verdict.evaluate_completion_verdict(
        ab_ws,
        level="milestone",
        manifest_path=manifest_rel,
        verification_scope_path=post_scope_rel,
        receipt_paths=[rcpt_snap_a],
    )
    stale_reward_verdict_blocked = (
        verdict_stale_reward.get("flow_completed") is False
        and verdict_stale_reward.get("ok") is False
    )
    cross_snapshot_splicing_rejected = (
        verdict_cross_snap.get("ok") is False
        and verdict_cross_snap.get("cumulative_full_mvg_completed") is False
        and verdict_cross_snap.get("milestone_completed") is False
        and verdict_cross_snap.get("cross_snapshot_splicing_detected") is True
    )
    partial_cannot_claim_full_mvg = (
        verdict_partial_full.get("ok") is False
        and verdict_partial_full.get("cumulative_full_mvg_completed") is False
        and verdict_partial_full.get("milestone_completed") is False
    )
    return verdict_cross_snap, verdict_partial_full, stale_reward_verdict_blocked, cross_snapshot_splicing_rejected, partial_cannot_claim_full_mvg


def _verify_observation_pointers_and_project_cache(
    _owner, iso, ptrs_before, proj_before, page_before, bind_comp,
):
    proj_after = _owner.knowledge_projection.build_b_route_knowledge_projection(
        iso, mode="workspace_preview", compute_impact=False,
    )
    page_after = _owner.planning_page.inspect_planning_page_state(
        iso, mode="workspace_preview", _projection=proj_after,
    )
    ptrs_after = {
        rel: (_owner.codec.raw_digest(raw) if (raw := _owner._read_bytes(iso, rel, optional=True)) is not None else None)
        for rel in _owner.PROTECTED_KNOWLEDGE_POINTERS
    }
    cat_rec_after = next(
        (r for r in (proj_after.get("records") or []) if isinstance(r, dict) and r.get("path") == _owner.CATALOG_PATH),
        {},
    )
    cat_hex_expected = bind_comp["catalog_digest"].removeprefix("sha256:")
    page_canonical_aligned = (
        proj_after.get("ok") is True
        and page_after.get("ok") is True
        and page_before.get("ok") is True
        and (proj_after.get("catalog") or {}).get("revision") == bind_comp["catalog_revision"]
        and (page_after.get("catalog") or {}).get("revision") == bind_comp["catalog_revision"]
        and (proj_after.get("catalog") or {}).get("revision") != (proj_before.get("catalog") or {}).get("revision")
        and cat_hex_expected in str(cat_rec_after.get("digest", ""))
        and (proj_after.get("invariants") or {}).get("pointers_advanced") is False
        and ptrs_before == ptrs_after
    )
    return ptrs_after, page_canonical_aligned


def _summarize_selective_invalidation(
    _owner, ptrs_before, base_is_134, bind_comp, post_is_134, task_input_set_invalidated,
    rdy_fresh_reason, ch5_readiness_invalidated, reval, affected_scope_invalidated,
    unaffected_flow_reusable, verdict_cross_snap, verdict_partial_full, stale_reward_verdict_blocked,
    cross_snapshot_splicing_rejected, partial_cannot_claim_full_mvg, ptrs_after, page_canonical_aligned,
):
    checks = {
        "affected_task_input_set_invalidated": task_input_set_invalidated,
        "affected_chapter5_readiness_invalidated": ch5_readiness_invalidated,
        "affected_flow_scope_invalidated": affected_scope_invalidated,
        "unaffected_flow_same_snapshot_reusable": unaffected_flow_reusable,
        "stale_reward_runtime_verdict_blocked": stale_reward_verdict_blocked,
        "cross_snapshot_splicing_rejected": cross_snapshot_splicing_rejected,
        "partial_or_single_flow_cannot_claim_full_mvg": partial_cannot_claim_full_mvg,
        "knowledge_and_planning_page_aligned_to_canonical_catalog": page_canonical_aligned,
    }
    return {
        "ok": all(checks.values()),
        "checks": checks,
        "details": {
            "before_task_134_input_set_digest": base_is_134.get("input_set_digest"),
            "after_task_134_input_set_digest": post_is_134.get("input_set_digest"),
            "chapter5_readiness_invalidation_reason": rdy_fresh_reason,
            "before_reward_scope_id": reval.get("old_scope_id"),
            "after_reward_scope_id": reval.get("replacement_scope_id"),
            "retained_prior_conclusions": reval.get("retained_prior_conclusions"),
            "invalidated_prior_conclusions": reval.get("invalidated_prior_conclusions"),
            "cross_snapshot_verdict_reason": verdict_cross_snap.get("reason"),
            "partial_full_mvg_verdict_reason": verdict_partial_full.get("reason"),
            "canonical_catalog_digest_after_comp": bind_comp["catalog_digest"],
            "publish_pointers_unchanged": ptrs_before == ptrs_after,
        },
    }


def verify_selective_invalidation_and_reuse(_owner, root: Path | str, *, _template_root: Path | None, _work_root: Path | None) -> dict[str, Any]:
    """AC-3: Verify contract-scoped invalidation, unaffected reuse, page identity alignment, and anti-splicing."""
    root_path = _owner.observability._validate_root(root)
    own_td = None
    try:
        if _template_root is not None and _work_root is not None:
            tpl, iso = _template_root, _work_root
            _owner._restore_mutable_dirs(tpl, iso)
        else:
            own_td = _owner.tempfile.TemporaryDirectory(prefix="nr-s511-ac3-")
            tpl = _owner.Path(own_td.name) / "tpl"
            iso = _owner.Path(own_td.name) / "work"
            tpl.mkdir()
            iso.mkdir()
            _owner._materialize_isolated_closeout_workspace(root_path, tpl)
            _owner._restore_mutable_dirs(tpl, iso)

        ptrs_before, base_is_134, rec_doc, rdy_doc, proj_before, page_before = _observe_pre_change_inputs_and_read_models(
            _owner, iso,
        )

        # (2) Apply governed binding compensation (5.json -> 6.json) ONLY on combat-reward-return.
        bind_comp, post_is_134, task_input_set_invalidated, rdy_fresh_reason, ch5_readiness_invalidated = _verify_local_binding_change_invalidates_readiness(
            _owner, iso, base_is_134, rec_doc, rdy_doc,
        )

        # (4) Two-Flow B-route workspace: reward binding compensation invalidates reward while retaining unaffected map flow!
        with _owner.tempfile.TemporaryDirectory(prefix="nr-s511-ab-") as ab_td:
            ab_ws, meta, flow_a, flow_c, manifest_rel, base_scope_rel, base_scope, stale_reward_rcpt = _seed_prior_scope_and_stale_receipt(
                _owner, root_path, ab_td,
            )

            # Compensate ONLY P1 binding (flow_a) via immutable v2 + commit receipt -> P2 / flow_c stays untouched!
            b1_v2_ref, ab_rcpt_ref = _publish_replacement_binding_evidence(_owner, ab_ws, flow_a)
            reval, post_scope, post_scope_rel, affected_scope_invalidated, unaffected_flow_reusable = _revalidate_selected_verification_scope(
                _owner, ab_ws, flow_a, flow_c, base_scope_rel, base_scope, b1_v2_ref, ab_rcpt_ref,
            )

            # (5) CompletionVerdict: stale reward receipt blocked; cross-snapshot splicing & partial-as-full-MVG rejected!
            rcpt_snap_a, rcpt_snap_b = _seed_independent_raw_snapshot_receipts(
                _owner, ab_ws, meta, flow_c, manifest_rel, post_scope,
            )
            verdict_cross_snap, verdict_partial_full, stale_reward_verdict_blocked, cross_snapshot_splicing_rejected, partial_cannot_claim_full_mvg = _verify_stale_and_partial_verdicts_remain_blocked(
                _owner, ab_ws, flow_a, manifest_rel, base_scope_rel, stale_reward_rcpt, post_scope_rel,
                rcpt_snap_a, rcpt_snap_b,
            )

        # (6) Knowledge projection & Planning Page stay aligned with canonical catalog.v1.json (zero pointer writes!).
        (ptrs_after, page_canonical_aligned) = _verify_observation_pointers_and_project_cache(
            _owner, iso, ptrs_before, proj_before, page_before, bind_comp,
        )

        return _summarize_selective_invalidation(
            _owner, ptrs_before, base_is_134, bind_comp, post_is_134, task_input_set_invalidated,
            rdy_fresh_reason, ch5_readiness_invalidated, reval, affected_scope_invalidated,
            unaffected_flow_reusable, verdict_cross_snap, verdict_partial_full,
            stale_reward_verdict_blocked, cross_snapshot_splicing_rejected,
            partial_cannot_claim_full_mvg, ptrs_after, page_canonical_aligned,
        )
    finally:
        if own_td is not None:
            own_td.cleanup()
