"""Shared scope reconciliation."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _reconcile_ac2_task_readiness(_owner, ws: Path, task_id: int, req_id: str, contract_rel: str, test_rel: str) -> dict[str, Any]:
    """Run real Chapter 5 reconciliation for an AC-2 task so initial gate readiness is genuinely green."""
    decisions = {
        "acceptance_links": [
            {
                "acceptance_index": 1,
                "requirement_ids": [req_id],
                "authority_refs": [contract_rel],
                "test_refs": [test_rel],
            }
        ],
        "authority_decisions": [
            {
                "authority_ref": contract_rel,
                "status": "compatible",
                "rationale": f"Contract {contract_rel} matches Stage-5 binding for task {task_id}.",
            }
        ],
        "dependency_decisions": [],
        "overlap_decisions": [],
    }
    return _owner.ch5_b.reconcile_b_route_chapter5(
        ws,
        task_id=task_id,
        decisions=decisions,
        require_full_audit_proof=False,
    )


def _ac2_run_drift_parity_worker(_owner, ws_drift: Path) -> dict[str, Any]:
    """Isolated parallel worker testing Scope 1 contract drift against live readiness (Tasks 101 & 301)."""
    c1_contract_path = ws_drift / "Game.Core/Contracts/E2E/Scope1Contract.cs"
    c1_contract_orig = c1_contract_path.read_bytes()
    c1_contract_path.write_bytes(b"public sealed class Scope1Contract { public int V = 2; }\n")
    drift_parity_101 = _owner.parity.evaluate_entrypoint_parity(ws_drift, task_id=101)
    drift_gate_301 = _owner.ch6_gate.evaluate_chapter6_gate(ws_drift, 301, consumer="ac2_drift_301", lock_mode="none")
    drift_committed = _owner.commit.read_committed(ws_drift)
    c1_contract_path.write_bytes(c1_contract_orig)
    gate_101_restored = _owner.ch6_gate.evaluate_chapter6_gate(ws_drift, 101, consumer="ac2_restored_101", lock_mode="none")
    ok = (
        bool(drift_parity_101.get("parity_ok"))
        and (drift_parity_101.get("admitted") is False)
        and drift_parity_101.get("public_reason_code") in (_owner.codec.ReasonCode.INPUT_STALE.value, _owner.codec.ReasonCode.DIGEST_MISMATCH.value)
        and bool(drift_committed.get("formal_adoption"))
        and (drift_gate_301.get("ok") is True)
        and (gate_101_restored.get("ok") is True)
    )
    return {"ok": ok}
