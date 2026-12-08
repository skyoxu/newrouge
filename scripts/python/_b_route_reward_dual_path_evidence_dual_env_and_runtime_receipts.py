"""Dual env and runtime receipts."""

from __future__ import annotations

from _b_route_reward_dual_path_evidence_dual_coverage_receipt_checks import _verify_loaded_dual_coverage_receipts
from _b_route_reward_dual_path_evidence_dual_real_runtime_environment import _detect_dual_path_production_hooks
from _b_route_reward_dual_path_evidence_dual_real_runtime_environment import _verify_dual_runtime_environment
from pathlib import Path
from typing import Any


def _verify_ac1(_owner, root: Path, evidence: dict[str, Any], loaded_receipts: list[tuple[str, dict[str, Any]]], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)
    env = evidence.get("environment_and_snapshot")
    if not isinstance(env, dict):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.SCHEMA_MISMATCH, _owner.codec.Stage.CONTENT, "environment_and_snapshot", "object", type(env).__name__, _owner.EXPECTED_EVIDENCE_PATH))
        return {"ok": False}

    env_checks, digest_info = _verify_dual_runtime_environment(_owner, diagnostics, env, root)

    # Verify zero production *ForTest backdoor in RewardScene.gd, Main.gd, RewardSceneThinAdapter.cs
    prod_hits = _detect_dual_path_production_hooks(_owner, diagnostics, root)

    receipt_runtime_checks: list[dict[str, _owner.Any]] = []
    raw_report_reverified_count = 0
    total_engine_input_tests = 0
    challenge_verified_in_receipt = False
    raw_report_reverified_count, total_engine_input_tests, challenge_verified_in_receipt = _verify_loaded_dual_coverage_receipts(
        _owner, diagnostics, root, receipt_runtime_checks, raw_report_reverified_count,
        total_engine_input_tests, challenge_verified_in_receipt, loaded_receipts,
    )

    if loaded_receipts and total_engine_input_tests == 0:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "receipts:engine_input",
            "at least one passed engine-input test across supplied receipts",
            0,
            loaded_receipts[0][0],
        ))
    if loaded_receipts and not challenge_verified_in_receipt:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "receipts:challenges",
            "at least one supplied receipt containing --challenge-input negative probe with defect_detected=true",
            "missing_challenge_input_proof",
            loaded_receipts[0][0],
        ))

    return {
        "ok": len(diagnostics) == start_len,
        "environment_checks": env_checks,
        "tracked_digests": digest_info,
        "production_forbidden_hits": prod_hits,
        "supplied_receipt_checks": receipt_runtime_checks,
        "raw_trx_xml_reverified_count": raw_report_reverified_count,
    }
