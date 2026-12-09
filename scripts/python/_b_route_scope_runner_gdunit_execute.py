"""Scope runner gdunit execute."""

from __future__ import annotations


def _run_new_gdunit_evidence(_owner, state, t, _emit_event):
    prewarm_eval = _owner.evidence_reuse.evaluate_build_reuse(
        state.execution_root,
        kind="godot_prewarm",
        toolchain_env=state.receipt["environment"],
        prior_build_record=state.godot_prewarm_record,
    )
    if prewarm_eval["reused"]:
        state.build_reuses += 1
    _emit_event({
        "event_type": "build_reuse_evaluated",
        "scope_id": state.receipt["scope_id"],
        "snapshot_digest": state.receipt["snapshot_digest"],
        "test_id": t["id"],
        "kind": "godot_prewarm",
        "reused": prewarm_eval["reused"],
        "artifact_id": prewarm_eval["artifact_id"],
        "source_run_id": prewarm_eval["source_run_id"],
        "reason_code": prewarm_eval["reason_code"],
    })

    step_out = state.out / t["id"]
    step_iso = state.out / "_isolated" / t["id"]
    step_env = _owner.evidence_reuse.prepare_isolated_test_env(state.base_env, step_iso)
    res = _owner.execute_test(
        state.execution_root,
        t,
        step_out,
        state.godot_bin,
        state.deadline,
        step_env,
        prewarm=not bool(prewarm_eval["reused"]),
        dotnet_bin=state.dotnet_bin,
        protocol_fixture=state.receipt["environment"]["protocol_fixture_only"],
    )
    state.observed_dispatches += 1
    step_elapsed = float(res.get("elapsed_seconds") or 0.0)
    state.observed_elapsed += step_elapsed
    if not prewarm_eval["reused"]:
        state.missed_build_elapsed += step_elapsed
    iso = _owner.evidence_reuse.verify_post_test_isolation(state.execution_root, state.pre_snapshot_hashes, step_iso)
    state.receipt["state_isolation"]["checks"].append({"test_id": t["id"], **iso})
    return prewarm_eval, res, step_elapsed, iso


def _interpret_gdunit_execution(_owner, state, t, auth_check, prewarm_eval, res, iso):
    ev = res["evidence"]
    passed_cases = max(0, int(ev.get("tests", 0)) - int(ev.get("failed", 0)) - int(ev.get("skipped", 0)))
    effective_status = res["status"]
    effective_reason = ev.get("reason", "")
    if iso["pollution_detected"]:
        state.pollution_detected = True
        state.polluted_test_id = t["id"]
        state.receipt["state_isolation"]["pollution_detected"] = True
        state.receipt["state_isolation"]["polluted_tests"].append(t["id"])
        effective_status = "failed"
        effective_reason = "mutable_test_state_pollution_detected"
    elif not auth_check["valid"]:
        effective_status = "failed"
        effective_reason = auth_check["reason"]

    if effective_status == "passed":
        state.godot_ready = True
    if effective_status == "passed" and not prewarm_eval["reused"]:
        post_prewarm = _owner.evidence_reuse.compute_build_artifact_identity(
            state.execution_root,
            kind="godot_prewarm",
            toolchain_env=state.receipt["environment"],
        )
        if post_prewarm["artifact_present"]:
            state.godot_prewarm_record = {
                **post_prewarm,
                "status": "ready",
                "source_run_id": state.run_id,
                "source_step_id": t["id"],
                "original_created_at": res.get("finished_at") or _owner._now(),
            }
            state.receipt["build_artifacts"]["godot_prewarm"] = state.godot_prewarm_record
    return ev, passed_cases, effective_status, effective_reason


def _record_new_gdunit_evidence(
    _owner, state, spec, t, ev_tier, auth_check, req_cov, test_identity, prewarm_eval, res,
    step_elapsed, iso, ev, passed_cases, effective_status, effective_reason, _emit_event,
):
    res["build_reuse"] = prewarm_eval
    res["state_isolation"] = iso
    res["reused"] = False
    res["freshly_executed"] = True
    res["original_executed_at"] = res.get("finished_at") or _owner._now()
    res["referencing_flow_ids"] = list(spec["flow_ids"])
    state.summary["steps"].append(res)
    state.receipt["executed_tests"].append({
        "id": t["id"],
        "obligation_id": spec["obligation_id"],
        "obligation_ids": list(spec.get("obligation_ids") or []),
        "tier": spec["tier"],
        "kind": "gdunit",
        "evidence_level": ev_tier,
        "manifest_evidence_level": t.get("evidence_level"),
        "evidence_authenticity": state.evidence_authenticity,
        "command": res["command"],
        "command_record": res.get("command_record"),
        "exit_code": res["exit_code"],
        "status": effective_status,
        "passed_cases": passed_cases,
        "failed_cases": int(ev.get("failed", 0)),
        "skipped_cases": int(ev.get("skipped", 0)),
        "log_path": res["log"],
        "report_paths": list(ev.get("reports") or []),
        "input_authenticity": auth_check,
        "evidence_reason": effective_reason,
        "reused": False,
        "freshly_executed": True,
        "original_executed_at": res.get("finished_at") or _owner._now(),
        "referencing_flow_ids": list(spec["flow_ids"]),
        "requirement_ids": list(req_cov.get("requirement_ids") or []),
        "requirement_dispositions": dict(req_cov.get("requirement_dispositions") or {}),
        "observable_roles": list(req_cov.get("observable_roles") or []),
        "requirement_routes": list(req_cov.get("route_memberships") or []),
        "test_identity": test_identity,
        "build_reuse": prewarm_eval,
        "state_isolation": iso,
        "elapsed_seconds": step_elapsed,
    })
    _emit_event({
        "event_type": "test_executed",
        "scope_id": state.receipt["scope_id"],
        "snapshot_digest": state.receipt["snapshot_digest"],
        "test_id": t["id"],
        "kind": "gdunit",
        "status": effective_status,
        "build_reused": prewarm_eval["reused"],
        "evidence_reason": effective_reason,
        "original_executed_at": res.get("finished_at") or _owner._now(),
    })
