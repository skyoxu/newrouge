"""Continue verification."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def verify_reward_continue_recovery(_owner, root: Path | str, *, plan_id: str, xunit_report: str | None, gdunit_report: str | None) -> dict[str, Any]:
    """Execute fast read-only Story 5.6 verification covering AC-1 through AC-5."""
    root_resolved = _owner.observability._validate_root(root)
    pl_id = _owner.reward_core.validate_id_arg(plan_id, "plan_id")
    diagnostics: list[dict[str, _owner.Any]] = []

    before_knowledge = _owner.reward_core._snapshot_knowledge_pointers(root_resolved)
    ac1, sources = _owner._verify_ac1(root_resolved, pl_id, diagnostics)
    ac2 = _owner._verify_ac2(sources, diagnostics)
    ac3 = _owner._verify_ac3(root_resolved, sources, diagnostics)
    ac4 = _owner._verify_ac4(root_resolved, sources, xunit_report, gdunit_report, diagnostics)
    ac5 = _owner._verify_ac5(root_resolved, before_knowledge, diagnostics)

    ok = len(diagnostics) == 0
    invariants_out = {"continue_boundary_verified": bool(ok), **_owner.INVARIANTS}
    return {
        "schema_version": _owner.SCHEMA_VERSION,
        "story_key": _owner.STORY_KEY_ID,
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "reason_code": None if ok else diagnostics[0]["reason_code"],
        "captured_at": _owner.dt.datetime.now(_owner.dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "plan_id": pl_id,
        "producer_task_id": _owner.EXPECTED_PRODUCER_TASK_ID,
        "consumer_task_id": _owner.EXPECTED_CONSUMER_TASK_ID,
        "flow_id": _owner.EXPECTED_FLOW_ID,
        "logical_flow_key": _owner.EXPECTED_LOGICAL_FLOW_KEY,
        "ac1_reentry_and_continue_locked_offer_determinism": ac1,
        "ac2_settled_idempotency_and_no_parallel_state_authority": ac2,
        "ac3_combat_boundary_and_atomic_write_preservation": ac3,
        "ac4_corrupt_incompatible_tampered_fail_closed_and_evidence_separation": ac4,
        "ac5_reused_offer_save_tests_and_preserved_5_7_obligations": ac5,
        "diagnostics": diagnostics,
        **invariants_out,
        "invariants": dict(invariants_out),
    }
