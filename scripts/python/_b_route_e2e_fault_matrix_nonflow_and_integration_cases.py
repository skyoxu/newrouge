"""Nonflow and integration cases."""

from __future__ import annotations

from pathlib import Path


def _prepare_integration_owner_positive(_owner, ws, source_root):
    pos_dir = ws / "pos"
    pos_dir.mkdir(parents=True, exist_ok=True)
    meta_pos = _owner._seed_flow_ab_git_repo(pos_dir, source_root, flow_b_implemented=True, include_nonflow_plan=True, nonflow_valid=True, owner200_is_integration_owner=True)
    sc_pos = _owner.verification_scope.build_verification_scope(
        pos_dir,
        change_roots=[{"kind": "contract", "id": meta_pos["contract_a"]}],
        in_scope_flow_ids=[meta_pos["flow_a"]],
        manifest_paths=[meta_pos["manifest_rel"]],
    )
    sc_pos_rel = "logs/ci/2026-11-26/e2e/scope-pos.json"
    _owner._put_json(pos_dir, sc_pos_rel, sc_pos)
    snap_dg = "sha256:" + "a" * 64
    run_id = "run-intowner-pos"
    trx_rel = _owner._write_raw_trx(pos_dir, f"logs/ci/mvg-acceptance/{run_id}", "reward-core", "RewardTests")
    xml_rel = _owner._write_raw_gdunit_xml(pos_dir, f"logs/ci/mvg-acceptance/{run_id}", "reward-input", "test_reward_input_journey")
    rcpt_rel = _owner._write_synthetic_real_receipt(
        pos_dir, run_id, scope=sc_pos, manifest_rel=meta_pos["manifest_rel"],
        snapshot_digest=snap_dg, source_revision=meta_pos["rev"],
        executed_tests=[
            {
                "id": "reward-core", "kind": "dotnet", "selector": "RewardTests", "status": "passed",
                "evidence_level": "domain-xunit", "evidence_tier": "domain-xunit", "evidence_authenticity": "real_runtime",
                "flows": [meta_pos["flow_a"]], "report_paths": [trx_rel], "raw_report": trx_rel,
                "total": 1, "passed": 1, "failed": 0, "skipped": 0,
                "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
                "input_authenticity": {"checked": False, "valid": True, "reason": "domain_xunit"},
                "executed_at": "2026-11-26T00:00:00Z",
            },
            {
                "id": "reward-input", "kind": "gdunit", "path": meta_pos["input_test_a"], "status": "passed",
                "evidence_level": "engine-input", "evidence_tier": "engine-input", "evidence_authenticity": "real_runtime",
                "flows": [meta_pos["flow_a"]], "report_paths": [xml_rel], "raw_report": xml_rel,
                "total": 1, "passed": 1, "failed": 0, "skipped": 0,
                "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
                "input_authentic": True,
                "input_authenticity": {"checked": True, "valid": True, "player_action_input_detected": True, "reason": "verified_real_input"},
                "executed_at": "2026-11-26T00:00:00Z",
            },
        ],
    )
    ch7_pos_rel = _owner._write_verified_ch7_report(pos_dir, "logs/ci/2026-11-26/e2e/ch7-pos.json", meta_pos["flow_a"], sc_pos["input_set_digest"], meta_pos)
    return pos_dir, meta_pos, sc_pos, sc_pos_rel, snap_dg, rcpt_rel, ch7_pos_rel


def _verify_manual_signoff_bound_to_owner(
    _owner, pos_dir, meta_pos, sc_pos, sc_pos_rel, snap_dg, rcpt_rel, ch7_pos_rel,
):
    manual_rel = "logs/ci/2026-11-26/e2e/manual-signoff.json"
    pos_manual_ids = [
        m["manual_id"]
        for m in ((sc_pos.get("execution_plan") or {}).get("manual_obligations") or [])
        if isinstance(m, dict) and m.get("manual_id")
    ]
    _owner._put_json(pos_dir, manual_rel, {
        "schema_version": _owner.completion_verdict.MANUAL_SIGNOFF_SCHEMA,
        "scope_id": sc_pos["scope_id"],
        "snapshot_digest": snap_dg,
        "reviewer": "human-qa-windows",
        "entries": [
            {"manual_id": mid, "status": "approved", "notes": "Confirmed reward claim animation, layout, and controller input feel on Windows build.", "signed_at": "2026-11-26T00:05:00Z"}
            for mid in pos_manual_ids
        ],
    })
    v_io_pos = _owner._evaluate_matrix_completion_verdict(
        pos_dir,
        level="flow",
        flow_id=meta_pos["flow_a"],
        manifest_path=meta_pos["manifest_rel"],
        verification_scope_path=sc_pos_rel,
        receipt_paths=[rcpt_rel],
        chapter7_slice_report=ch7_pos_rel,
        manual_signoff_path=manual_rel,
    )
    return v_io_pos


def _verify_positive_nonflow_scope(_owner, pos_dir, meta_pos, snap_dg):
    sc_nf_pos = _owner.verification_scope.build_verification_scope(
        pos_dir,
        change_roots=["requirement:FR-NF-95"],
        in_scope_plan_ids=["P4"],
    )
    sc_nf_pos_rel = "logs/ci/2026-11-26/e2e/scope-nf-pos.json"
    _owner._put_json(pos_dir, sc_nf_pos_rel, sc_nf_pos)
    ov_log = "logs/ci/mvg-acceptance/run-nf-pos/other-ov/console.log"
    _owner._put_bytes(pos_dir, ov_log, "nonflow ok\n")
    ov_oids = [
        o["obligation_id"]
        for o in (sc_nf_pos.get("obligations") or [])
        if o.get("execution_kind") == "other_verification" or o.get("evidence_level") == "other-verification"
    ]
    rcpt_nf_pos = _owner._write_synthetic_real_receipt(
        pos_dir, "run-nf-pos", scope=sc_nf_pos, manifest_rel=meta_pos["manifest_rel"],
        snapshot_digest=snap_dg, source_revision=meta_pos["rev"],
        runtime_verified=False, protocol_fixture_only=False,
        executed_tests=[{
            "id": "scripts/python/verify_nonflow_budget.py",
            "obligation_id": ov_oids[0] if ov_oids else "OB-NF-95",
            "obligation_ids": ov_oids,
            "kind": "other_verification",
            "evidence_level": "other-verification",
            "evidence_authenticity": "real_runtime",
            "status": "passed",
            "exit_code": 0,
            "passed_cases": 1,
            "failed_cases": 0,
            "skipped_cases": 0,
            "log_path": ov_log,
            "script_path": "scripts/python/verify_nonflow_budget.py",
        }],
    )
    v_nf_pos = _owner._evaluate_matrix_completion_verdict(
        pos_dir,
        level="non_flow",
        task_id=95,
        verification_scope_path=sc_nf_pos_rel,
        receipt_paths=[rcpt_nf_pos],
    )
    return v_nf_pos


def _prepare_integration_owner_negative(_owner, ws, source_root, snap_dg):
    neg_dir = ws / "neg"
    neg_dir.mkdir(parents=True, exist_ok=True)
    meta_neg = _owner._seed_flow_ab_git_repo(neg_dir, source_root, flow_b_implemented=True, include_nonflow_plan=True, nonflow_valid=False, owner200_is_integration_owner=False)
    sc_neg = _owner.verification_scope.build_verification_scope(
        neg_dir,
        change_roots=[{"kind": "contract", "id": meta_neg["contract_a"]}],
        in_scope_flow_ids=[meta_neg["flow_a"]],
        manifest_paths=[meta_neg["manifest_rel"]],
    )
    sc_neg_rel = "logs/ci/2026-11-26/e2e/scope-neg.json"
    _owner._put_json(neg_dir, sc_neg_rel, sc_neg)
    run_id_n = "run-intowner-neg"
    trx_n = _owner._write_raw_trx(neg_dir, f"logs/ci/mvg-acceptance/{run_id_n}", "reward-core", "RewardTests")
    xml_n = _owner._write_raw_gdunit_xml(neg_dir, f"logs/ci/mvg-acceptance/{run_id_n}", "reward-input", "test_reward_input_journey")
    rcpt_n = _owner._write_synthetic_real_receipt(
        neg_dir, run_id_n, scope=sc_neg, manifest_rel=meta_neg["manifest_rel"],
        snapshot_digest=snap_dg, source_revision=meta_neg["rev"],
        executed_tests=[
            {
                "id": "reward-core", "kind": "dotnet", "selector": "RewardTests", "status": "passed",
                "evidence_level": "domain-xunit", "evidence_tier": "domain-xunit", "evidence_authenticity": "real_runtime",
                "flows": [meta_neg["flow_a"]], "report_paths": [trx_n], "raw_report": trx_n,
                "total": 1, "passed": 1, "failed": 0, "skipped": 0,
                "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
                "input_authenticity": {"checked": False, "valid": True, "reason": "domain_xunit"},
                "executed_at": "2026-11-26T00:00:00Z",
            },
            {
                "id": "reward-input", "kind": "gdunit", "path": meta_neg["input_test_a"], "status": "passed",
                "evidence_level": "engine-input", "evidence_tier": "engine-input", "evidence_authenticity": "real_runtime",
                "flows": [meta_neg["flow_a"]], "report_paths": [xml_n], "raw_report": xml_n,
                "total": 1, "passed": 1, "failed": 0, "skipped": 0,
                "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
                "input_authentic": True,
                "input_authenticity": {"checked": True, "valid": True, "player_action_input_detected": True, "reason": "verified_real_input"},
                "executed_at": "2026-11-26T00:00:00Z",
            },
        ],
    )
    ch7_neg_rel = _owner._write_verified_ch7_report(neg_dir, "logs/ci/2026-11-26/e2e/ch7-neg.json", meta_neg["flow_a"], sc_neg["input_set_digest"], meta_neg)
    return neg_dir, meta_neg, sc_neg, sc_neg_rel, rcpt_n, ch7_neg_rel


def _verify_wrong_owner_and_missing_nonflow(
    _owner, snap_dg, neg_dir, meta_neg, sc_neg, sc_neg_rel, rcpt_n, ch7_neg_rel,
):
    manual_n = "logs/ci/2026-11-26/e2e/manual-signoff-neg.json"
    neg_manual_ids = [
        m["manual_id"]
        for m in ((sc_neg.get("execution_plan") or {}).get("manual_obligations") or [])
        if isinstance(m, dict) and m.get("manual_id")
    ]
    _owner._put_json(neg_dir, manual_n, {
        "schema_version": _owner.completion_verdict.MANUAL_SIGNOFF_SCHEMA,
        "scope_id": sc_neg["scope_id"],
        "snapshot_digest": snap_dg,
        "reviewer": "human-qa-windows",
        "entries": [
            {"manual_id": mid, "status": "approved", "notes": "Confirmed reward claim animation, layout, and controller input feel on Windows build.", "signed_at": "2026-11-26T00:05:00Z"}
            for mid in neg_manual_ids
        ],
    })
    v_io_neg = _owner._evaluate_matrix_completion_verdict(
        neg_dir,
        level="flow",
        flow_id=meta_neg["flow_a"],
        manifest_path=meta_neg["manifest_rel"],
        verification_scope_path=sc_neg_rel,
        receipt_paths=[rcpt_n],
        chapter7_slice_report=ch7_neg_rel,
        manual_signoff_path=manual_n,
    )
    sc_nf_neg = _owner.verification_scope.build_verification_scope(
        neg_dir,
        change_roots=[{"kind": "plan", "id": "P4"}],
        in_scope_plan_ids=["P4"],
        manifest_paths=[meta_neg["manifest_rel"]],
    )
    sc_nf_neg_rel = "logs/ci/2026-11-26/e2e/scope-nf-neg.json"
    _owner._put_json(neg_dir, sc_nf_neg_rel, sc_nf_neg)
    v_nf_neg = _owner._evaluate_matrix_completion_verdict(
        neg_dir,
        level="non_flow",
        task_id=95,
        verification_scope_path=sc_nf_neg_rel,
    )
    return v_io_neg, v_nf_neg


def _verify_integration_owner_and_nonflow_verdicts(_owner, ws: Path, source_root: Path) -> dict[str, bool]:
    # Positive: dedicated integration_only_owner (Task 200 in-progress) + valid manual signoff + Ch7 report -> Flow A verdict PASSES
    pos_dir, meta_pos, sc_pos, sc_pos_rel, snap_dg, rcpt_rel, ch7_pos_rel = _prepare_integration_owner_positive(
        _owner, ws, source_root,
    )
    v_io_pos = _verify_manual_signoff_bound_to_owner(
        _owner, pos_dir, meta_pos, sc_pos, sc_pos_rel, snap_dg, rcpt_rel, ch7_pos_rel,
    )
    # Legal non-flow positive verdict (pure non-Flow without MVG flows in scope + sealed non-fixture receipt)
    v_nf_pos = _verify_positive_nonflow_scope(_owner, pos_dir, meta_pos, snap_dg)

    # Negative: Task 200 is a regular producer (not integration_only_owner) while still in-progress -> Flow A verdict BLOCKS!
    neg_dir, meta_neg, sc_neg, sc_neg_rel, rcpt_n, ch7_neg_rel = _prepare_integration_owner_negative(
        _owner, ws, source_root, snap_dg,
    )
    v_io_neg, v_nf_neg = _verify_wrong_owner_and_missing_nonflow(
        _owner, snap_dg, neg_dir, meta_neg, sc_neg, sc_neg_rel, rcpt_n, ch7_neg_rel,
    )
    return {
        "integration_owner_pos_ok": bool(v_io_pos.get("ok")),
        "integration_owner_neg_blocked": not v_io_neg.get("ok"),
        "nonflow_verdict_pos_ok": bool(v_nf_pos.get("ok")),
        "nonflow_verdict_neg_blocked": not v_nf_neg.get("ok"),
    }
