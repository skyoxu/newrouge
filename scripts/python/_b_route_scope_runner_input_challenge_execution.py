"""Scope runner input challenge execution."""

from __future__ import annotations

import _b_route_scope_runner_gdunit_dispatch as _gdunit_dispatch


def _execute_scope_input_challenge(_owner, state, t):
    c_prewarm_eval = _owner.evidence_reuse.evaluate_build_reuse(
        state.execution_root,
        kind="godot_prewarm",
        toolchain_env=state.receipt["environment"],
        prior_build_record=state.godot_prewarm_record,
    )
    need_challenge_prewarm = not (state.godot_ready or bool(c_prewarm_eval["reused"]))
    if not state.godot_ready and c_prewarm_eval["reused"]:
        state.build_reuses += 1
    c_out = state.out / ("challenge-" + t["id"])
    c_iso_dir = state.out / "_isolated" / ("challenge-" + t["id"])
    c_env = _owner.evidence_reuse.prepare_isolated_test_env(state.base_env, c_iso_dir)
    c_env["MVG_INPUT_CHALLENGE"] = "disconnect-reward-input"
    c_res = _owner.execute_test(
        state.execution_root,
        t,
        c_out,
        state.godot_bin,
        state.deadline,
        c_env,
        prewarm=need_challenge_prewarm,
        dotnet_bin=state.dotnet_bin,
        protocol_fixture=state.receipt["environment"]["protocol_fixture_only"],
    )
    state.observed_dispatches += 1
    state.observed_elapsed += float(c_res.get("elapsed_seconds") or 0.0)
    c_iso = _owner.evidence_reuse.verify_post_test_isolation(state.execution_root, state.pre_snapshot_hashes, c_iso_dir)
    state.receipt["state_isolation"]["checks"].append({"test_id": "challenge-" + t["id"], **c_iso})
    if c_iso["pollution_detected"]:
        state.pollution_detected = True
        state.polluted_test_id = "challenge-" + t["id"]
        state.receipt["state_isolation"]["pollution_detected"] = True
        state.receipt["state_isolation"]["polluted_tests"].append(state.polluted_test_id)
    elif need_challenge_prewarm and c_res["exit_code"] not in {124, 127}:
        state.godot_ready = True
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
                "source_step_id": "challenge-" + t["id"],
                "original_created_at": c_res.get("finished_at") or _owner._now(),
            }
            state.receipt["build_artifacts"]["godot_prewarm"] = state.godot_prewarm_record
    detected = (
        not c_iso["pollution_detected"]
        and c_res["exit_code"] not in {0, 124, 127}
        and c_res["evidence"]["failed"] > 0
        and c_res["evidence"]["skipped"] == 0
        and any(
            "MVG_REWARD_INPUT_DID_NOT_OPEN_CHOICES" in msg
            for msg in c_res["evidence"]["failure_messages"]
        )
        and c_res["evidence"]["reason"] == "failed-skipped-or-empty-tests"
    )
    c_res["defect_detected"] = detected
    c_res["build_reuse"] = c_prewarm_eval
    c_res["state_isolation"] = c_iso
    state.summary["challenges"].append(c_res)
    state.receipt["challenges"].append(c_res)
    if not detected:
        state.challenge_failed = True


def _run_scope_input_challenges(_owner, state, _emit_event):
    state.challenge_failed = False
    if state.challenge_input:
        baseline_ok = (
            not state.pollution_detected
            and not state.receipt["stop_loss"]["triggered"]
            and bool(state.receipt["executed_tests"])
            and all(item.get("status") == "passed" for item in state.receipt["executed_tests"])
            and not any(item.get("blocking_current_delivery") for item in state.receipt["not_run"])
        )
        if not baseline_ok:
            state.challenge_failed = True
        elif not state.godot_bin:
            state.challenge_failed = True
            state.receipt["diagnostics"].append({
                "reason_code": "missing_godot_bin",
                "message": "Godot runner binary is required to run --challenge-input verification",
            })
        else:
            targets = [spec["test"] for spec in state.gdunit_specs if spec["test"].get("challenge") == "disconnect-reward-input"]
            if not targets:
                state.challenge_failed = True
                state.receipt["diagnostics"].append({
                    "reason_code": "missing_challenge_target",
                    "message": "No scoped gdunit test declares challenge=disconnect-reward-input",
                })
            else:
                if not state.godot_ready and not state.godot_prewarm_loaded and state.reuse_build_from:
                    _gdunit_dispatch._load_scope_prewarm_prior(_owner, state, _emit_event)
                state.summary["challenges"] = []
                for t in targets:
                    _execute_scope_input_challenge(_owner, state, t)
