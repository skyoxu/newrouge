"""Authenticity suite."""

from __future__ import annotations

from _b_route_e2e_fault_matrix_authenticity_execution_evidence import _prepare_shared_evidence_scope
from _b_route_e2e_fault_matrix_authenticity_execution_evidence import _run_initial_scoped_fixture
from _b_route_e2e_fault_matrix_authenticity_execution_evidence import _summarize_authenticity_labels
from _b_route_e2e_fault_matrix_authenticity_execution_evidence import _verify_empty_and_skipped_report_rejection
from _b_route_e2e_fault_matrix_authenticity_execution_evidence import _verify_same_snapshot_reuse
from _b_route_e2e_fault_matrix_authenticity_execution_evidence import _verify_scene_input_authenticity
from _b_route_e2e_fault_matrix_authenticity_execution_evidence import _verify_single_flow_and_manual_signoff
from pathlib import Path
from typing import Any


def _verify_protocol_only_input_cannot_claim_completion(
    _owner, ws, meta, flow_a, flow_c, manifest_rel, sc_ac, sc_ac_rel, sc_full, sc_full_rel, ch7_ac4_rel,
):
    ch7_ac4_ac_rel = _owner._write_verified_ch7_report(ws, "logs/ci/2026-11-26/e2e/ch7-ac4-ac.json", flow_a, sc_ac["input_set_digest"], meta)
    v_proto_flow = _owner._evaluate_matrix_completion_verdict(
        ws,
        level="flow",
        flow_id=flow_a,
        manifest_path=manifest_rel,
        verification_scope_path=sc_ac_rel,
        receipt_paths=["logs/ci/mvg-acceptance/ac4-run1/coverage-receipt.json"],
        chapter7_slice_report=ch7_ac4_ac_rel,
    )
    trx_fake = _owner._write_raw_trx(ws, "logs/ci/mvg-acceptance/snap-fake-input", "reward-core", "RewardTests")
    xml_fake = _owner._write_raw_gdunit_xml(ws, "logs/ci/mvg-acceptance/snap-fake-input", "reward-input", "test_reward_input_journey")
    rcpt_fake_input = _owner._write_synthetic_real_receipt(
        ws, "snap-fake-input", scope=sc_full, manifest_rel=manifest_rel,
        snapshot_digest="sha256:" + "1" * 64, source_revision=meta["rev"],
        executed_tests=[
            {
                "id": "reward-core", "kind": "dotnet", "selector": "RewardTests", "status": "passed",
                "evidence_level": "domain-xunit", "evidence_tier": "domain-xunit", "evidence_authenticity": "real_runtime",
                "flows": [flow_a, flow_c], "report_paths": [trx_fake], "raw_report": trx_fake,
                "total": 1, "passed": 1, "failed": 0, "skipped": 0,
                "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
                "input_authenticity": {"checked": False, "valid": True, "reason": "domain_xunit"},
                "executed_at": "2026-11-26T00:00:00Z",
            },
            {
                "id": "reward-input", "kind": "gdunit", "path": "Tests.Godot/tests/Integration/Mvg/test_fake_method_only.gd", "status": "passed",
                "evidence_level": "engine-input", "evidence_tier": "engine-input", "evidence_authenticity": "real_runtime",
                "flows": [flow_a], "report_paths": [xml_fake], "raw_report": xml_fake,
                "total": 1, "passed": 1, "failed": 0, "skipped": 0,
                "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
                "input_authentic": False,
                "input_authenticity": {"checked": True, "valid": False, "player_action_input_detected": False, "reason": "direct_method_call_without_input_event"},
                "executed_at": "2026-11-26T00:00:00Z",
            },
        ],
    )
    v_fake_input_flow = _owner._evaluate_matrix_completion_verdict(
        ws,
        level="flow",
        flow_id=flow_a,
        manifest_path=manifest_rel,
        verification_scope_path=sc_full_rel,
        receipt_paths=[rcpt_fake_input],
        chapter7_slice_report=ch7_ac4_rel,
    )
    return v_proto_flow, v_fake_input_flow


def _verify_cumulative_milestone_boundaries(_owner, ws, meta, flow_a, flow_c, manifest_rel):
    m_crit = _owner.copy.deepcopy(_owner._read_json(ws, manifest_rel))
    m_crit["coverage"]["mode"] = "critical"
    crit_rel = "docs/testing/mvg/m1-critical.json"
    _owner._put_json(ws, crit_rel, m_crit)
    try:
        sc_crit = _owner.verification_scope.build_verification_scope(
            ws,
            change_roots=[{"kind": "contract", "id": meta["contract_a"]}],
            in_scope_flow_ids=[flow_a],
            manifest_paths=[crit_rel],
        )
        sc_crit_rel = "logs/ci/2026-11-26/e2e/scope-crit.json"
        _owner._put_json(ws, sc_crit_rel, sc_crit)
        trx_crit = _owner._write_raw_trx(ws, "logs/ci/mvg-acceptance/snap-crit", "reward-core", "RewardTests")
        xml_crit = _owner._write_raw_gdunit_xml(ws, "logs/ci/mvg-acceptance/snap-crit", "reward-input", "test_reward_input_journey")
        rcpt_crit = _owner._write_synthetic_real_receipt(
            ws, "snap-crit", scope=sc_crit, manifest_rel=crit_rel,
            snapshot_digest="sha256:" + "1" * 64, source_revision=meta["rev"],
            executed_tests=[
                {
                    "id": "reward-core", "kind": "dotnet", "selector": "RewardTests", "status": "passed",
                    "evidence_level": "domain-xunit", "evidence_tier": "domain-xunit", "evidence_authenticity": "real_runtime",
                    "flows": [flow_a, flow_c], "report_paths": [trx_crit], "raw_report": trx_crit,
                    "total": 1, "passed": 1, "failed": 0, "skipped": 0,
                    "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
                    "input_authenticity": {"checked": False, "valid": True, "reason": "domain_xunit"},
                    "executed_at": "2026-11-26T00:00:00Z",
                },
                {
                    "id": "reward-input", "kind": "gdunit", "path": meta["input_test_a"], "status": "passed",
                    "evidence_level": "engine-input", "evidence_tier": "engine-input", "evidence_authenticity": "real_runtime",
                    "flows": [flow_a], "report_paths": [xml_crit], "raw_report": xml_crit,
                    "total": 1, "passed": 1, "failed": 0, "skipped": 0,
                    "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
                    "input_authentic": True,
                    "input_authenticity": {"checked": True, "valid": True, "player_action_input_detected": True, "reason": "verified_real_input"},
                    "executed_at": "2026-11-26T00:00:00Z",
                },
            ],
        )
        ch7_crit_rel = _owner._write_verified_ch7_report(ws, "logs/ci/2026-11-26/e2e/ch7-crit.json", flow_a, sc_crit["input_set_digest"], meta)
        v_crit = _owner._evaluate_matrix_completion_verdict(
            ws,
            level="milestone",
            manifest_path=crit_rel,
            verification_scope_path=sc_crit_rel,
            receipt_paths=[rcpt_crit],
            chapter7_slice_report=ch7_crit_rel,
        )
    finally:
        if (ws / crit_rel).exists():
            (ws / crit_rel).unlink()
    return crit_rel, v_crit


def _verify_cross_snapshot_splicing_rejection(
    _owner, ws, meta, flow_c, manifest_rel, sc_full, sc_full_rel, rcpt_s1,
):
    _owner._put_bytes(ws, "docs/gdd/rev2-note.md", "# Rev 2\n")
    _owner._git(ws, "add", "docs/gdd/rev2-note.md")
    _owner._git(ws, "commit", "-q", "-m", "second snapshot rev")
    rev2 = _owner._git(ws, "rev-parse", "HEAD")
    trx2 = _owner._write_raw_trx(ws, "logs/ci/mvg-acceptance/snap2", "map-core", "MapRouteTests")
    trx3 = _owner._write_raw_trx(ws, "logs/ci/mvg-acceptance/snap2", "shop-core", "ShopTests")
    rcpt_s2 = _owner._write_synthetic_real_receipt(
        ws, "snap2", scope=sc_full, manifest_rel=manifest_rel,
        snapshot_digest="sha256:" + "2" * 64, source_revision=rev2,
        executed_tests=[
            {
                "id": "map-core", "kind": "dotnet", "selector": "MapRouteTests", "status": "passed",
                "evidence_level": "domain-xunit", "evidence_tier": "domain-xunit", "evidence_authenticity": "real_runtime",
                "flows": [flow_c], "report_paths": [trx2], "raw_report": trx2,
                "total": 1, "passed": 1, "failed": 0, "skipped": 0,
                "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
                "input_authenticity": {"checked": False, "valid": True, "reason": "domain_xunit"},
                "executed_at": "2026-11-26T00:02:00Z",
            },
            {
                "id": "shop-core", "kind": "dotnet", "selector": "ShopTests", "status": "passed",
                "evidence_level": "domain-xunit", "evidence_tier": "domain-xunit", "evidence_authenticity": "real_runtime",
                "flows": [meta["flow_b"]], "report_paths": [trx3], "raw_report": trx3,
                "total": 1, "passed": 1, "failed": 0, "skipped": 0,
                "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
                "input_authenticity": {"checked": False, "valid": True, "reason": "domain_xunit"},
                "executed_at": "2026-11-26T00:02:00Z",
            },
        ],
    )
    v_splice = _owner._evaluate_matrix_completion_verdict(
        ws,
        level="milestone",
        manifest_path=manifest_rel,
        verification_scope_path=sc_full_rel,
        receipt_paths=[rcpt_s1, rcpt_s2],
    )
    cross_snapshot_splicing_rejected = (
        (v_splice.get("ok") is False)
        and (v_splice.get("cross_snapshot_splicing_detected") is True)
    )
    return cross_snapshot_splicing_rejected


def _summarize_shared_evidence(
    _owner, diagnostics, isolation_zero_leak, distinct_isolated_dirs, shared_executed_once,
    same_snapshot_reuse_ok, empty_report_rejected, skipped_report_rejected,
    scene_method_without_input_rejected, fortest_backdoor_rejected, missing_manual_signoff_rejected,
    cross_snapshot_splicing_rejected, protocol_fixture_honest, single_flow_bounded_label,
):
    checks = {
        "shared_test_executed_once_across_flows": shared_executed_once,
        "per_test_isolated_dirs_zero_leak": isolation_zero_leak and distinct_isolated_dirs,
        "same_snapshot_reuse_preserves_original_executed_at": same_snapshot_reuse_ok,
        "cross_snapshot_splicing_rejected": cross_snapshot_splicing_rejected,
        "empty_report_rejected": empty_report_rejected,
        "skipped_test_rejected": skipped_report_rejected,
        "scene_method_without_input_event_rejected": scene_method_without_input_rejected,
        "fortest_backdoor_rejected": fortest_backdoor_rejected,
        "missing_manual_independent_signoff_rejected": missing_manual_signoff_rejected,
        "protocol_fixture_honest_runtime_verified_false": protocol_fixture_honest,
        "single_flow_bounded_scope_not_full_mvg": single_flow_bounded_label,
    }
    all_ok = all(checks.values())
    if not all_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "ac4_evidence_authenticity",
            "all shared evidence reuse, isolation, cross-snapshot rejection, and authenticity checks pass",
            checks,
            None,
        ))
    return {
        "ok": all_ok,
        "status": "passed" if all_ok else "blocked",
        "checks": checks,
        "diagnostics": diagnostics,
    }


def _run_ac4_shared_evidence_and_authenticity_matrix(_owner, source_root: Path) -> dict[str, Any]:
    diagnostics: list[dict[str, _owner.Any]] = []
    with _owner._temp_workspace("nr410-ac4-") as ws:
        meta, dotnet_bin, godot_bin, flow_a, flow_c, manifest_rel, sc_ac, sc_ac_rel = _prepare_shared_evidence_scope(
            _owner, ws, source_root,
        )

        inv_log_path = ws / "logs/ci/2026-11-26/e2e/invocations.jsonl"
        old_env = {k: _owner.os.environ.get(k) for k in ("E2E_FIXTURE_INVOCATIONS", "E2E_FIXTURE_ASSERT_CLEAN", "E2E_FIXTURE_EMIT_EMPTY", "E2E_FIXTURE_EMIT_SKIPPED")}
        _owner.os.environ["E2E_FIXTURE_INVOCATIONS"] = str(inv_log_path)
        _owner.os.environ["E2E_FIXTURE_ASSERT_CLEAN"] = "1"
        _owner.os.environ.pop("E2E_FIXTURE_EMIT_EMPTY", None)
        _owner.os.environ.pop("E2E_FIXTURE_EMIT_SKIPPED", None)
        try:
            # Run 1: Shared test (reward-core) referenced by BOTH Flow A and Flow C executes ONCE with isolated dirs!
            rcpt1, isolation_zero_leak, distinct_isolated_dirs, shared_executed_once, r1_ts_by_id = _run_initial_scoped_fixture(
                _owner, ws, dotnet_bin, godot_bin, manifest_rel, sc_ac_rel, inv_log_path,
            )

            # Run 2 on SAME snapshot with --reuse-evidence-from Run 1 -> zero redundant execution + original_executed_at preserved!
            same_snapshot_reuse_ok = _verify_same_snapshot_reuse(
                _owner, ws, dotnet_bin, godot_bin, manifest_rel, sc_ac_rel, inv_log_path, rcpt1,
                r1_ts_by_id,
            )

            # Empty report (total=0) -> REJECTED!
            empty_report_rejected, skipped_report_rejected = _verify_empty_and_skipped_report_rejection(
                _owner, ws, dotnet_bin, godot_bin, manifest_rel, sc_ac_rel,
            )
        finally:
            for k, v in old_env.items():
                if v is None:
                    _owner.os.environ.pop(k, None)
                else:
                    _owner.os.environ[k] = v

        # Input authenticity negative checks: method call without InputEvent & ForTest backdoor -> REJECTED!
        scene_method_without_input_rejected, fortest_backdoor_rejected = _verify_scene_input_authenticity(
            _owner, ws,
        )

        # Cross-snapshot splicing rejection in cumulative milestone (full-MVG) verdict!
        sc_full, sc_full_rel, rcpt_s1, ch7_ac4_rel, v_no_manual, missing_manual_signoff_rejected = _verify_single_flow_and_manual_signoff(
            _owner, ws, meta, flow_a, flow_c, manifest_rel,
        )

        # Protocol fixture receipt AND fake scene-method/ForTest receipt supplied to completion_verdict -> MUST fail!
        v_proto_flow, v_fake_input_flow = _verify_protocol_only_input_cannot_claim_completion(
            _owner, ws, meta, flow_a, flow_c, manifest_rel, sc_ac, sc_ac_rel, sc_full, sc_full_rel,
            ch7_ac4_rel,
        )
        # Non-full manifest ("critical") -> verified_scope MUST be "critical" / "partial" (never "full")!
        crit_rel, v_crit = _verify_cumulative_milestone_boundaries(
            _owner, ws, meta, flow_a, flow_c, manifest_rel,
        )

        # Create a second commit so source_revision & snapshot_digest genuinely differ!
        cross_snapshot_splicing_rejected = _verify_cross_snapshot_splicing_rejection(
            _owner, ws, meta, flow_c, manifest_rel, sc_full, sc_full_rel, rcpt_s1,
        )

        # Real verified_scope labels + protocol_fixture & fake-input receipt rejection on Flow completion!
        protocol_fixture_honest, single_flow_bounded_label = _summarize_authenticity_labels(
            _owner, rcpt1, v_no_manual, v_proto_flow, v_fake_input_flow, v_crit,
        )

    return _summarize_shared_evidence(
        _owner, diagnostics, isolation_zero_leak, distinct_isolated_dirs, shared_executed_once,
        same_snapshot_reuse_ok, empty_report_rejected, skipped_report_rejected,
        scene_method_without_input_rejected, fortest_backdoor_rejected, missing_manual_signoff_rejected,
        cross_snapshot_splicing_rejected, protocol_fixture_honest, single_flow_bounded_label,
    )
