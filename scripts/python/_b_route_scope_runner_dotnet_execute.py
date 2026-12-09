"""Scope runner dotnet execute."""

from __future__ import annotations


def _run_new_dotnet_evidence(_owner, state, t, _emit_event):
    build_eval = _owner.evidence_reuse.evaluate_build_reuse(
        state.execution_root,
        kind="dotnet_build",
        toolchain_env=state.receipt["environment"],
        prior_build_record=state.dotnet_build_record,
    )
    if build_eval["reused"]:
        state.build_reuses += 1
    _emit_event({
        "event_type": "build_reuse_evaluated",
        "scope_id": state.receipt["scope_id"],
        "snapshot_digest": state.receipt["snapshot_digest"],
        "test_id": t["id"],
        "kind": "dotnet_build",
        "reused": build_eval["reused"],
        "artifact_id": build_eval["artifact_id"],
        "source_run_id": build_eval["source_run_id"],
        "reason_code": build_eval["reason_code"],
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
        prewarm=False,
        no_build=bool(build_eval["reused"]),
        dotnet_bin=state.dotnet_bin,
        protocol_fixture=state.receipt["environment"]["protocol_fixture_only"],
    )
    state.observed_dispatches += 1
    step_elapsed = float(res.get("elapsed_seconds") or 0.0)
    state.observed_elapsed += step_elapsed
    if not build_eval["reused"]:
        state.missed_build_elapsed += step_elapsed
    iso = _owner.evidence_reuse.verify_post_test_isolation(state.execution_root, state.pre_snapshot_hashes, step_iso)
    state.receipt["state_isolation"]["checks"].append({"test_id": t["id"], **iso})

    effective_status = res["status"]
    ev = res["evidence"]
    effective_reason = ev.get("reason", "")
    if iso["pollution_detected"]:
        state.pollution_detected = True
        state.polluted_test_id = t["id"]
        state.receipt["state_isolation"]["pollution_detected"] = True
        state.receipt["state_isolation"]["polluted_tests"].append(t["id"])
        effective_status = "failed"
        effective_reason = "mutable_test_state_pollution_detected"

    if effective_status == "passed" and not build_eval["reused"]:
        post_build = _owner.evidence_reuse.compute_build_artifact_identity(
            state.execution_root,
            kind="dotnet_build",
            toolchain_env=state.receipt["environment"],
        )
        if post_build["artifact_present"]:
            state.dotnet_build_record = {
                **post_build,
                "status": "ready",
                "source_run_id": state.run_id,
                "source_step_id": t["id"],
                "original_created_at": res.get("finished_at") or _owner._now(),
            }
            state.receipt["build_artifacts"]["dotnet_build"] = state.dotnet_build_record
    return build_eval, res, step_elapsed, iso, ev, effective_status, effective_reason


def _record_new_dotnet_evidence(
    _owner, state, spec, t, req_cov, test_identity, build_eval, res, step_elapsed, iso, ev,
    effective_status, effective_reason, _emit_event,
):
    res["build_reuse"] = build_eval
    res["state_isolation"] = iso
    res["reused"] = False
    res["freshly_executed"] = True
    res["original_executed_at"] = res.get("finished_at") or _owner._now()
    res["referencing_flow_ids"] = list(spec["flow_ids"])
    state.summary["steps"].append(res)
    passed_cases = max(0, int(ev.get("tests", 0)) - int(ev.get("failed", 0)) - int(ev.get("skipped", 0)))
    state.receipt["executed_tests"].append({
        "id": t["id"],
        "obligation_id": spec["obligation_id"],
        "obligation_ids": list(spec.get("obligation_ids") or []),
        "tier": spec["tier"],
        "kind": "dotnet",
        "evidence_level": "domain-xunit",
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
        "input_authenticity": {"checked": False, "valid": True, "reason": "domain_xunit"},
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
        "build_reuse": build_eval,
        "state_isolation": iso,
        "elapsed_seconds": step_elapsed,
    })
    _emit_event({
        "event_type": "test_executed",
        "scope_id": state.receipt["scope_id"],
        "snapshot_digest": state.receipt["snapshot_digest"],
        "test_id": t["id"],
        "kind": "dotnet",
        "status": effective_status,
        "build_reused": build_eval["reused"],
        "evidence_reason": effective_reason,
        "original_executed_at": res.get("finished_at") or _owner._now(),
    })
    if effective_status != "passed" and state.deterministic_failed_id is None:
        state.deterministic_failed_id = t["id"]
