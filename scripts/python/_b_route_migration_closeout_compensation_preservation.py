"""Compensation preservation."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _rehearse_switch_compensation_preserving_updates(_owner, iso):
    tasks_path = iso / _owner.a_exit_gate.TRIPLET["master"]
    tasks_doc = _owner.codec.strict_json_loads(tasks_path.read_bytes())
    advanced_task_id = 59
    for row in tasks_doc["master"]["tasks"]:
        if row.get("id") == advanced_task_id:
            row["status"] = "done"
            break
    tasks_advanced_bytes = _owner.projection.serialized(tasks_doc)
    tasks_path.write_bytes(tasks_advanced_bytes)
    tasks_advanced_dg = _owner.codec.raw_digest(tasks_advanced_bytes)

    post_edit_rel = "docs/workflows/story-5-11-post-edit-marker.md"
    post_edit_path = iso / post_edit_rel
    post_edit_bytes = b"# Legitimate Post-Switch Edit\nMust never be overwritten by compensation.\n"
    post_edit_path.parent.mkdir(parents=True, exist_ok=True)
    post_edit_path.write_bytes(post_edit_bytes)
    post_edit_dg = _owner.codec.raw_digest(post_edit_bytes)

    _, pol_before = _owner._read_json(iso, _owner.POLICY_PATH)
    prior_switch_raw = _owner._read_bytes(iso, _owner.SWITCH_COMMIT_PATH)
    assert isinstance(pol_before, dict) and prior_switch_raw is not None
    prior_switch_dg = _owner.codec.raw_digest(prior_switch_raw)

    comp_op_id = "OP-comp-policy-switch-511-ac1"
    comp_cand = _owner.default_switch.build_candidate_policy(
        iso,
        current_policy_doc=pol_before,
        target_default_route="A",
        a_write_allowed=True,
    )
    comp_req = _owner.default_switch.build_switch_request(
        iso,
        operation_id=comp_op_id,
        action="compensate_policy_switch",
        candidate_policy=comp_cand,
        rehearsal_receipt_ref=None,
        rehearsal_receipt_digest=None,
        compensates=_owner._switch_compensates_relation(iso, _owner.default_switch.DEFAULT_OPERATION_ID),
    )
    comp_res = _owner.default_switch._execute_commit_lifecycle(iso, comp_op_id, comp_req)
    _, pol_after = _owner._read_json(iso, _owner.POLICY_PATH)
    _, orig_after = _owner._read_json(iso, _owner.ORIGINS_PATH)
    assert isinstance(pol_after, dict) and isinstance(orig_after, dict)
    return tasks_path, advanced_task_id, tasks_advanced_bytes, tasks_advanced_dg, post_edit_path, post_edit_bytes, post_edit_dg, pol_before, prior_switch_dg, comp_op_id, comp_req, comp_res, pol_after, orig_after


def _verify_switch_origin_and_stale_before_boundaries(
    _owner, iso, tasks_path, advanced_task_id, tasks_advanced_dg, post_edit_path, post_edit_bytes,
    post_edit_dg, pol_before, prior_switch_dg, comp_op_id, comp_req, comp_res, pol_after, orig_after,
):
    res_134 = _owner.task_resolver.resolve_task_origin(iso, 134)
    res_135 = _owner.task_resolver.resolve_task_origin(iso, 135)
    policy_switch_comp_ok = (
        comp_res["publish"]["published"] is True
        and pol_after["policy_revision"] == pol_before["policy_revision"] + 1
        and pol_after["switch_boundary"]["default_route"] == "A"
        and pol_after["switch_boundary"]["a_write_allowed"] is True
        and _owner.codec.raw_digest(_owner._read_bytes(iso, _owner.SWITCH_COMMIT_PATH) or b"") == prior_switch_dg
        and (iso / f"docs/planning/b-route/commits/{comp_op_id}.json").is_file()
    )
    post_edit_preserved = (
        post_edit_path.is_file()
        and _owner.codec.raw_digest(post_edit_path.read_bytes()) == post_edit_dg
    )
    live_task_status_preserved = (
        _owner.codec.raw_digest(tasks_path.read_bytes()) == tasks_advanced_dg
        and next(
            r.get("status")
            for r in _owner.codec.strict_json_loads(tasks_path.read_bytes())["master"]["tasks"]
            if r.get("id") == advanced_task_id
        ) == "done"
    )
    preserved_b_ids = sorted(row["task_id"] for row in orig_after.get("tasks", []))
    b_origins_not_downgraded = (
        all(tid in preserved_b_ids for tid in _owner.EXPECTED_B_TASK_IDS)
        and res_134.get("ok") is True and res_134.get("route") == "B"
        and res_135.get("ok") is True and res_135.get("route") == "B"
    )

    # (2) Negative control: stale historical `before` overwrite MUST be rejected!
    stale_req = _owner.deepcopy(comp_req)
    stale_req["operation_id"] = "OP-stale-before-overwrite-511"
    stale_req["expected_before"]["policy_raw_digest"] = "sha256:" + "0" * 64
    stale_pol_before = (iso / _owner.POLICY_PATH).read_bytes()
    stale_before_rejected_code: str | None = None
    try:
        _owner.default_switch.prepare(iso, operation_id=stale_req["operation_id"], request=stale_req)
    except _owner.codec.CodecError as err:
        stale_before_rejected_code = err.diagnostic.reason_code.value
    stale_before_rejected = (
        stale_before_rejected_code in (_owner.codec.ReasonCode.INPUT_STALE.value, _owner.codec.ReasonCode.CONFLICT.value)
        and (iso / _owner.POLICY_PATH).read_bytes() == stale_pol_before
        and post_edit_path.read_bytes() == post_edit_bytes
    )
    return policy_switch_comp_ok, post_edit_preserved, live_task_status_preserved, preserved_b_ids, b_origins_not_downgraded, stale_before_rejected_code, stale_before_rejected


def _verify_insufficient_b_never_routes_a(_owner, iso):
    _owner._publish_binding_compensation_rev6(
        iso,
        operation_id="OP-bind-comp-stage4-block-511",
        rationale_note="Stage-4 rollback making Stage-5 governance insufficient",
        target_stage="4",
    )
    graph_s4 = _owner.journal.operation_state_graph(iso)
    all_ops_terminal = all(
        op["operation_id"] in graph_s4["terminals"] or op["operation_id"] in graph_s4["resolved_by"]
        for op in graph_s4["operations"]
    )
    gate_134 = _owner.ch6_gate.evaluate_chapter6_gate(iso, 134, operation="run-single-task-chapter6")
    gate_135 = _owner.ch6_gate.evaluate_chapter6_gate(iso, 135, operation="run-single-task-chapter6")
    origin_134_after_bind_comp = _owner.task_resolver.resolve_task_origin(iso, 134)
    origin_135_after_bind_comp = _owner.task_resolver.resolve_task_origin(iso, 135)
    insufficient_b_blocked_not_legacy_a = (
        all_ops_terminal
        and origin_134_after_bind_comp.get("ok") is True
        and origin_134_after_bind_comp.get("route") == "B"
        and origin_135_after_bind_comp.get("ok") is True
        and origin_135_after_bind_comp.get("route") == "B"
        and gate_134.get("ok") is False
        and gate_134.get("execution_allowed") is False
        and gate_134.get("route") == "B"
        and bool(gate_134.get("diagnostics"))
        and gate_135.get("ok") is False
        and gate_135.get("execution_allowed") is False
        and gate_135.get("route") == "B"
        and bool(gate_135.get("diagnostics"))
    )
    return gate_134, insufficient_b_blocked_not_legacy_a


def _verify_retained_changes_after_binding_compensation(
    _owner, tpl, iso, tasks_path, tasks_advanced_bytes, post_edit_path, post_edit_bytes,
):
    real_comp = _owner._verify_real_compensation_producer()
    _owner._restore_mutable_dirs(tpl, iso)
    tasks_path.write_bytes(tasks_advanced_bytes)
    post_edit_path.parent.mkdir(parents=True, exist_ok=True)
    post_edit_path.write_bytes(post_edit_bytes)

    plan_stale_overwrite_code = real_comp["stale_code"]
    plan_preserve_rejects_stale_overwrite = (
        plan_stale_overwrite_code == _owner.codec.ReasonCode.INPUT_STALE.value and real_comp["ok"] is True
    )

    bind_comp_meta = _owner._publish_binding_compensation_rev6(
        iso,
        operation_id="OP-bind-comp-preserve-511",
        rationale_note="Reviewed Stage-5 binding compensation preserving post-edits and B origins",
        target_stage="5",
    )
    res_134_b6 = _owner.task_resolver.resolve_task_origin(iso, 134)
    res_135_b6 = _owner.task_resolver.resolve_task_origin(iso, 135)
    binding_comp_preserved = (
        real_comp["ok"] is True
        and bind_comp_meta["catalog_revision"] >= 8
        and (iso / "docs/planning/b-route/commits/OP-reward-57-s5-20261130.json").is_file()
        and (iso / bind_comp_meta["commit_path"]).is_file()
        and post_edit_path.read_bytes() == post_edit_bytes
        and tasks_path.read_bytes() == tasks_advanced_bytes
        and res_134_b6.get("ok") is True and res_134_b6.get("route") == "B"
        and res_135_b6.get("ok") is True and res_135_b6.get("route") == "B"
    )
    return plan_stale_overwrite_code, plan_preserve_rejects_stale_overwrite, bind_comp_meta, binding_comp_preserved


def _summarize_compensation_preservation(
    _owner, advanced_task_id, pol_after, policy_switch_comp_ok, post_edit_preserved,
    live_task_status_preserved, preserved_b_ids, b_origins_not_downgraded, stale_before_rejected_code,
    stale_before_rejected, gate_134, insufficient_b_blocked_not_legacy_a, plan_stale_overwrite_code,
    plan_preserve_rejects_stale_overwrite, bind_comp_meta, binding_comp_preserved,
):
    checks = {
        "policy_switch_compensation_committed": policy_switch_comp_ok,
        "post_edit_preserved": post_edit_preserved,
        "live_task_status_preserved": live_task_status_preserved,
        "b_origins_not_downgraded_to_a": b_origins_not_downgraded,
        "stale_before_overwrite_rejected": stale_before_rejected,
        "insufficient_b_governance_blocked_not_legacy_a": insufficient_b_blocked_not_legacy_a,
        "plan_preserve_rejects_stale_overwrite": plan_preserve_rejects_stale_overwrite,
        "binding_compensation_preserved_history_status_and_b_origins": binding_comp_preserved,
    }
    return {
        "ok": all(checks.values()),
        "checks": checks,
        "details": {
            "compensated_policy_revision": pol_after["policy_revision"],
            "compensated_default_route": pol_after["switch_boundary"]["default_route"],
            "preserved_b_task_ids": preserved_b_ids,
            "advanced_task_id": advanced_task_id,
            "stale_before_rejected_code": stale_before_rejected_code,
            "insufficient_b_gate_reason": gate_134.get("reason") or gate_134.get("reason_code"),
            "plan_stale_overwrite_code": plan_stale_overwrite_code,
            "binding_compensation_commit": bind_comp_meta["commit_path"],
        },
    }


def verify_compensation_preservation_counterexamples(_owner, root: Path | str, *, _template_root: Path | None, _work_root: Path | None) -> dict[str, Any]:
    """AC-1: Verify policy-switch and plan/binding compensation preserve post-edits, Task status & B origins."""
    root_path = _owner.observability._validate_root(root)
    own_td = None
    try:
        if _template_root is not None and _work_root is not None:
            tpl, iso = _template_root, _work_root
            _owner._restore_mutable_dirs(tpl, iso)
        else:
            own_td = _owner.tempfile.TemporaryDirectory(prefix="nr-s511-ac1-")
            tpl = _owner.Path(own_td.name) / "tpl"
            iso = _owner.Path(own_td.name) / "work"
            tpl.mkdir()
            iso.mkdir()
            _owner._materialize_isolated_closeout_workspace(root_path, tpl)
            _owner._restore_mutable_dirs(tpl, iso)

        # (1) Policy-switch rollback ("B" -> "A") with post-edits, Task status advance & B-origin tasks.
        tasks_path, advanced_task_id, tasks_advanced_bytes, tasks_advanced_dg, post_edit_path, post_edit_bytes, post_edit_dg, pol_before, prior_switch_dg, comp_op_id, comp_req, comp_res, pol_after, orig_after = _rehearse_switch_compensation_preserving_updates(
            _owner, iso,
        )

        policy_switch_comp_ok, post_edit_preserved, live_task_status_preserved, preserved_b_ids, b_origins_not_downgraded, stale_before_rejected_code, stale_before_rejected = _verify_switch_origin_and_stale_before_boundaries(
            _owner, iso, tasks_path, advanced_task_id, tasks_advanced_dg, post_edit_path,
            post_edit_bytes, post_edit_dg, pol_before, prior_switch_dg, comp_op_id, comp_req, comp_res,
            pol_after, orig_after,
        )

        # (3) Negative control: insufficient B governance after binding rollback blocks B tasks 134 & 135 (never routes to A!).
        gate_134, insufficient_b_blocked_not_legacy_a = _verify_insufficient_b_never_routes_a(_owner, iso)

        # (4) Real _b_route_compensation.build + governed Stage-5 binding compensation preserving post-edits, Task status & B origins.
        plan_stale_overwrite_code, plan_preserve_rejects_stale_overwrite, bind_comp_meta, binding_comp_preserved = _verify_retained_changes_after_binding_compensation(
            _owner, tpl, iso, tasks_path, tasks_advanced_bytes, post_edit_path, post_edit_bytes,
        )

        return _summarize_compensation_preservation(
            _owner, advanced_task_id, pol_after, policy_switch_comp_ok, post_edit_preserved,
            live_task_status_preserved, preserved_b_ids, b_origins_not_downgraded,
            stale_before_rejected_code, stale_before_rejected, gate_134,
            insufficient_b_blocked_not_legacy_a, plan_stale_overwrite_code,
            plan_preserve_rejects_stale_overwrite, bind_comp_meta, binding_comp_preserved,
        )
    finally:
        if own_td is not None:
            own_td.cleanup()
