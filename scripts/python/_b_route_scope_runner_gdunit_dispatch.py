"""Scope runner gdunit dispatch."""

from __future__ import annotations

from typing import Any
import _b_route_scope_runner_dispatch_state as _dispatch_state
import _b_route_scope_runner_gdunit_execute as _gdunit_execute


def _execute_scoped_gdunit(_owner, state, _emit_event):
    if _apply_gdunit_group_stop_loss(_owner, state):
        return
    if state.gdunit_specs and state.reuse_build_from:
        _load_scope_prewarm_prior(_owner, state, _emit_event)
    for spec in state.gdunit_specs:
        t = spec["test"]
        ev_tier = _owner.normalize_evidence_tier("gdunit", t.get("evidence_level"))
        if not _allow_gdunit_dispatch(_owner, state, spec, t, ev_tier):
            continue
        auth_check, req_cov, test_identity = _build_gdunit_evidence_identity(_owner, state, spec, t, ev_tier)
        if _reuse_gdunit_test_evidence(_owner, state, spec, t, auth_check, req_cov, test_identity, _emit_event):
            continue
        prewarm_eval, res, step_elapsed, iso = _gdunit_execute._run_new_gdunit_evidence(_owner, state, t, _emit_event)
        ev, passed_cases, effective_status, effective_reason = _gdunit_execute._interpret_gdunit_execution(_owner,
            state, t, auth_check, prewarm_eval, res, iso,
        )
        _gdunit_execute._record_new_gdunit_evidence(_owner,
            state, spec, t, ev_tier, auth_check, req_cov, test_identity, prewarm_eval, res,
            step_elapsed, iso, ev, passed_cases, effective_status, effective_reason, _emit_event,
        )


def _apply_gdunit_group_stop_loss(_owner, state) -> bool:
    state.godot_prewarm_record: dict[str, Any] | None = None
    state.godot_prewarm_loaded = False
    state.godot_ready = False
    if state.pollution_detected and state.gdunit_specs:
        for spec in state.gdunit_specs:
            t = spec["test"]
            state.receipt["not_run"].append({
                "id": t["id"],
                "obligation_id": spec["obligation_id"],
                "tier": spec["tier"],
                "kind": "gdunit",
                "evidence_level": _owner.normalize_evidence_tier("gdunit", t.get("evidence_level")),
                "reason_code": "mutable_test_state_pollution_detected",
                "reason": f"Aborted after mutable snapshot state pollution by {state.polluted_test_id}",
                "blocking_current_delivery": True,
            })
    elif state.deterministic_failed_id is not None and state.stop_on_deterministic_failure and state.gdunit_specs:
        skipped_ids: list[str] = []
        for spec in state.gdunit_specs:
            t = spec["test"]
            skipped_ids.append(t["id"])
            state.receipt["not_run"].append({
                "id": t["id"],
                "obligation_id": spec["obligation_id"],
                "tier": spec["tier"],
                "kind": "gdunit",
                "evidence_level": _owner.normalize_evidence_tier("gdunit", t.get("evidence_level")),
                "reason_code": "deterministic_stop_loss",
                "reason": f"stopped_by_deterministic_stop_loss:{state.deterministic_failed_id}",
                "blocking_current_delivery": True,
            })
        state.receipt["stop_loss"] = {
            "triggered": True,
            "source": "intra_run_deterministic_failure",
            "signals": [{"failed_prerequisite_id": state.deterministic_failed_id}],
            "task_ids": state.in_scope_tasks,
            "failed_prerequisite_id": state.deterministic_failed_id,
            "skipped_test_ids": skipped_ids,
        }
        return True
    return bool(state.pollution_detected and state.gdunit_specs)


def _allow_gdunit_dispatch(_owner, state, spec, t, ev_tier) -> bool:
    if state.pollution_detected:
        state.receipt["not_run"].append({
            "id": t["id"],
            "obligation_id": spec["obligation_id"],
            "tier": spec["tier"],
            "kind": "gdunit",
            "evidence_level": ev_tier,
            "reason_code": "mutable_test_state_pollution_detected",
            "reason": f"Aborted after mutable snapshot state pollution by {state.polluted_test_id}",
            "blocking_current_delivery": True,
        })
        return False
    if not state.godot_bin:
        state.receipt["not_run"].append({
            "id": t["id"],
            "obligation_id": spec["obligation_id"],
            "tier": spec["tier"],
            "kind": "gdunit",
            "evidence_level": ev_tier,
            "reason_code": "missing_godot_bin",
            "reason": "Godot runner binary not provided; cannot execute gdunit suite",
            "blocking_current_delivery": True,
        })
        return False
    if _owner.time.monotonic() >= state.deadline:
        state.receipt["not_run"].append({
            "id": t["id"],
            "obligation_id": spec["obligation_id"],
            "tier": spec["tier"],
            "kind": "gdunit",
            "evidence_level": ev_tier,
            "reason_code": "timeout_budget_exhausted",
            "reason": "Global runtime budget exhausted",
            "blocking_current_delivery": True,
        })
        return False
    return True


def _build_gdunit_evidence_identity(_owner, state, spec, t, ev_tier):
    auth_check = _owner.inspect_gdunit_input_authenticity(
        state.execution_root, t["path"], t.get("evidence_level") or ""
    )
    req_cov = spec.get("requirement_coverage") or {}
    test_relevant_paths = _dispatch_state._collect_per_test_relevant_paths(_owner, state, spec)
    test_identity = _owner.evidence_reuse.compute_test_evidence_identity(
        state.execution_root,
        test_spec={**t, "relevant_paths": test_relevant_paths},
        snapshot_digest=state.receipt["snapshot_digest"] or "",
        source_revision=state.receipt["source_revision"] or "",
        workspace_dirty=state.receipt["workspace_dirty"],
        toolchain_env=state.receipt["environment"],
        verification_semantics={
            "challenge": t.get("challenge") or "",
            "challenge_input": False,
            "input_authenticity_required": ev_tier == "engine-input",
            "input_authenticity_valid": bool(auth_check["valid"]),
            "evidence_authenticity": state.evidence_authenticity,
            "protocol_fixture_only": state.receipt["environment"]["protocol_fixture_only"],
        },
    )
    return auth_check, req_cov, test_identity


def _reuse_gdunit_test_evidence(_owner, state, spec, t, auth_check, req_cov, test_identity, _emit_event) -> bool:
    if state.reuse_candidates and auth_check["valid"]:
        reuse_eval = _owner.evidence_reuse.evaluate_test_evidence_reuse(
            state.root,
            state.execution_root,
            test_spec=t,
            current_identity=test_identity,
            candidate_run_dirs=state.reuse_candidates,
            referencing_flow_ids=spec["flow_ids"],
            requirement_routes=req_cov.get("route_memberships"),
        )
        for rej in reuse_eval["rejections"]:
            state.receipt["reuse_rejections"].append(rej)
            _emit_event({
                "event_type": "reuse_rejected",
                "scope_id": state.receipt["scope_id"],
                "snapshot_digest": state.receipt["snapshot_digest"],
                **rej,
            })
        if reuse_eval["reused"] and reuse_eval["reused_entry"] is not None:
            entry = dict(reuse_eval["reused_entry"])
            entry["obligation_id"] = spec["obligation_id"]
            entry["obligation_ids"] = list(spec.get("obligation_ids") or [])
            entry["tier"] = spec["tier"]
            entry["input_authenticity"] = auth_check
            entry["requirement_dispositions"] = dict(req_cov.get("requirement_dispositions") or {})
            state.receipt["executed_tests"].append(entry)
            state.summary["steps"].append(entry)
            state.reused_dispatches += 1
            _emit_event({
                "event_type": "test_evidence_reused",
                "scope_id": state.receipt["scope_id"],
                "snapshot_digest": state.receipt["snapshot_digest"],
                "test_id": t["id"],
                "reused_from_run_id": entry["reused_from_run_id"],
                "reused_evidence_id": entry["reused_evidence_id"],
                "original_executed_at": entry["original_executed_at"],
                "match_reason": entry["match_reason"],
                "referencing_flow_ids": entry["referencing_flow_ids"],
            })
            return True
    return False


def _load_scope_prewarm_prior(_owner, state, _emit_event):
    state.godot_prewarm_loaded = True
    state.godot_prewarm_record, pr_rejs = _owner.evidence_reuse.load_prior_build_record(
        state.root,
        state.reuse_build_from,
        kind="godot_prewarm",
        execution_root=state.execution_root,
        toolchain_env=state.receipt["environment"],
    )
    for rej in pr_rejs:
        state.receipt["reuse_rejections"].append(rej)
        _emit_event({
            "event_type": "reuse_rejected",
            "scope_id": state.receipt["scope_id"],
            "snapshot_digest": state.receipt["snapshot_digest"],
            **rej,
        })
    if state.godot_prewarm_record is not None:
        state.receipt["build_artifacts"]["godot_prewarm"] = state.godot_prewarm_record
