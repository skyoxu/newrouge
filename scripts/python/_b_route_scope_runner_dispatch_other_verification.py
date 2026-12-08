"""Scope runner dispatch other verification."""

from __future__ import annotations


def _execute_scoped_other_verification(_owner, state):
    for item in state.scoped_other_scripts:
        if state.pollution_detected:
            state.receipt["not_run"].append({
                "id": item["test_id"],
                "obligation_id": item["obligation_id"],
                "tier": item.get("tier", "current_new"),
                "kind": "other_verification",
                "evidence_level": "other-verification",
                "reason_code": "mutable_test_state_pollution_detected",
                "reason": f"Aborted after mutable snapshot state pollution by {state.polluted_test_id}",
                "blocking_current_delivery": True,
            })
            continue
        if _owner.time.monotonic() >= state.deadline:
            state.receipt["not_run"].append({
                "id": item["test_id"],
                "obligation_id": item["obligation_id"],
                "tier": item.get("tier", "current_new"),
                "kind": "other_verification",
                "evidence_level": "other-verification",
                "reason_code": "timeout_budget_exhausted",
                "reason": "Global runtime budget exhausted",
                "blocking_current_delivery": True,
            })
            continue
        ov_name = "other-" + _owner.re.sub(r"[^A-Za-z0-9._-]+", "_", item["test_id"])
        ov_dir = state.out / ov_name
        ov_iso = state.out / "_isolated" / ov_name
        ov_env = _owner.evidence_reuse.prepare_isolated_test_env(state.base_env, ov_iso)
        ov_res = _owner._run_other_verification_script(state.execution_root, item, ov_dir, state.deadline, ov_env)
        state.observed_dispatches += 1
        state.observed_elapsed += float(ov_res.get("elapsed_seconds") or 0.0)
        iso = _owner.evidence_reuse.verify_post_test_isolation(state.execution_root, state.pre_snapshot_hashes, ov_iso)
        state.receipt["state_isolation"]["checks"].append({"test_id": item["test_id"], **iso})
        ov_res["state_isolation"] = iso
        ov_res["evidence_authenticity"] = state.evidence_authenticity
        if iso["pollution_detected"]:
            state.pollution_detected = True
            state.polluted_test_id = item["test_id"]
            state.receipt["state_isolation"]["pollution_detected"] = True
            state.receipt["state_isolation"]["polluted_tests"].append(item["test_id"])
            ov_res["status"] = "failed"
            ov_res["evidence_reason"] = "mutable_test_state_pollution_detected"
        state.receipt["executed_tests"].append(ov_res)
        if ov_res["status"] != "passed" and state.deterministic_failed_id is None:
            state.deterministic_failed_id = item["test_id"]
