"""Dual verdict isolation."""

from __future__ import annotations

from _b_route_reward_dual_path_evidence_dual_verdict_boundaries import _verify_dual_completion_and_isolation
from _b_route_reward_dual_path_evidence_dual_verdict_scope import _check_dual_scope_tiers
from _b_route_reward_dual_path_evidence_dual_verdict_scope import _verify_dual_receipt_snapshots
from _b_route_reward_dual_path_evidence_dual_verdict_summary import _verify_dual_receipt_verdicts
from typing import Any


def _verify_ac4(_owner, evidence: dict[str, Any], loaded_scope: tuple[str, dict[str, Any]] | None, loaded_receipts: list[tuple[str, dict[str, Any]]], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)
    env = _verify_dual_completion_and_isolation(_owner, diagnostics, evidence)

    scope_tiers_found = _check_dual_scope_tiers(_owner, diagnostics, env, loaded_scope)

    # Cross-snapshot splicing check across all supplied receipts and sealed evidence snapshot_digest
    seen_snaps = _verify_dual_receipt_snapshots(_owner, diagnostics, env, loaded_receipts)

    return _verify_dual_receipt_verdicts(
        _owner, start_len, diagnostics, scope_tiers_found, seen_snaps, loaded_receipts,
    )
