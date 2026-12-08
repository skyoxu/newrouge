"""Tamper and drift."""

from __future__ import annotations

from typing import Any


def _verify_tampered_plan_and_policy_blocks(_owner, read_target_op_id, plan_doc, plan_rel, tmp_root):
    dummy_budget_rel = "logs/ci/mvg-planning/probe-run/run.json"
    dummy_proof_rel = "logs/ci/mvg-planning/probe-run/accepted-chain/admission-review.json"
    dummy_budget_bytes = _owner._encode_json_bytes({"run_id": "probe-run", "request_budget": 96, "logical_reserved_calls": 61})
    dummy_proof_bytes = _owner._encode_json_bytes({"schema_version": "newrouge.b-route-admission-chain.v1", "input_identity": _owner.EXPECTED_INPUT_IDENTITY_3B})
    _owner._write_temp_file(tmp_root, dummy_budget_rel, dummy_budget_bytes)
    _owner._write_temp_file(tmp_root, dummy_proof_rel, dummy_proof_bytes)
    orig_budget_dg = _owner.codec.raw_digest(dummy_budget_bytes)
    orig_proof_dg = _owner.codec.raw_digest(dummy_proof_bytes)

    orig_plan_bytes = _owner._safe_read_bytes(tmp_root, plan_rel)
    tampered_plan = _owner.copy.deepcopy(plan_doc)
    tampered_plan["lineage"]["change_summary"] = "tampered post-edit"
    _owner._write_temp_file(tmp_root, plan_rel, _owner._encode_json_bytes(tampered_plan))
    t_plan_rc, t_plan_out, _ = _owner._run_adoption_cli(
        tmp_root, ["--stage", "read", "--operation-id", read_target_op_id, "--context"]
    )
    _owner._write_temp_file(tmp_root, plan_rel, orig_plan_bytes)

    orig_policy_bytes = _owner._safe_read_bytes(tmp_root, _owner.POLICY_PATH)
    tampered_policy = _owner.codec.strict_json_loads(orig_policy_bytes)
    cur_route = tampered_policy["switch_boundary"].get("default_route")
    tampered_policy["switch_boundary"]["default_route"] = "B" if cur_route == "A" else "A"
    _owner._write_temp_file(tmp_root, _owner.POLICY_PATH, _owner._encode_json_bytes(tampered_policy))
    t_pol_rc, t_pol_out, _ = _owner._run_adoption_cli(
        tmp_root, ["--stage", "read", "--operation-id", read_target_op_id, "--context"]
    )
    _owner._write_temp_file(tmp_root, _owner.POLICY_PATH, orig_policy_bytes)
    return dummy_budget_rel, dummy_proof_rel, orig_budget_dg, orig_proof_dg, t_plan_rc, t_plan_out, t_pol_rc, t_pol_out


def _verify_drift_preserves_evidence(
    _owner, diagnostics, plan_id, operation_id, probes, plan_doc, commit_doc, tmp_root, dummy_budget_rel,
    dummy_proof_rel, orig_budget_dg, orig_proof_dg, t_plan_rc, t_plan_out, t_pol_rc, t_pol_out,
):
    orig_receipt_bytes = _owner._safe_read_bytes(tmp_root, f"docs/planning/b-route/commits/{operation_id}.json")
    orig_gdd_bytes = _owner._safe_read_bytes(tmp_root, _owner.INCREMENTAL_GDD_PATH)
    _owner._write_temp_file(tmp_root, _owner.INCREMENTAL_GDD_PATH, orig_gdd_bytes + b"\n<!-- drifted -->\n")
    drift_diags: list[dict[str, _owner.Any]] = []
    _owner._verify_ac1_source_accounting_and_audit(tmp_root, plan_doc, commit_doc, plan_id, False, drift_diags)
    drift_blocked = any(d.get("reason_code") == _owner.codec.ReasonCode.DIGEST_MISMATCH.value for d in drift_diags)
    receipt_untouched = _owner._safe_read_bytes(tmp_root, f"docs/planning/b-route/commits/{operation_id}.json") == orig_receipt_bytes
    budget_untouched = _owner.codec.raw_digest(_owner._safe_read_bytes(tmp_root, dummy_budget_rel, allow_logs=True)) == orig_budget_dg
    proof_untouched = _owner.codec.raw_digest(_owner._safe_read_bytes(tmp_root, dummy_proof_rel, allow_logs=True)) == orig_proof_dg

    p4_ok = (
        t_plan_rc == 2
        and (t_plan_out or {}).get("formal_adoption") is False
        and t_pol_rc == 2
        and (t_pol_out or {}).get("formal_adoption") is False
        and drift_blocked
        and receipt_untouched
        and budget_untouched
        and proof_untouched
    )
    probes["tamper_and_source_drift_fail_closed"] = {
        "ok": p4_ok,
        "plan_tamper_rc": t_plan_rc,
        "policy_tamper_rc": t_pol_rc,
        "source_drift_blocked": drift_blocked,
        "original_receipt_untouched": receipt_untouched,
        "original_budget_untouched": budget_untouched,
        "original_proof_untouched": proof_untouched,
    }
    if not p4_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "ac4_probe_tamper_drift",
            "tampering plan/policy or drifting source fails closed while preserving receipt, budget, and proof",
            probes["tamper_and_source_drift_fail_closed"],
            None,
        ))
