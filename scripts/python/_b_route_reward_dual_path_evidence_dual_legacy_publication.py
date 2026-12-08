"""Dual legacy publication."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_ac6(_owner, root: Path, evidence: dict[str, Any], policy_doc: dict[str, Any] | None, catalog_doc: dict[str, Any] | None, before_knowledge: dict[str, str | None], diagnostics: list[dict[str, Any]]) -> tuple[dict[str, Any], bool]:
    start_len = len(diagnostics)
    summary = evidence.get("pre_switch_review_summary")
    if not isinstance(summary, dict):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.SCHEMA_MISMATCH, _owner.codec.Stage.CONTENT, "pre_switch_review_summary", "dict", type(summary).__name__, _owner.EXPECTED_EVIDENCE_PATH))
        return {"ok": False}, False

    timing = summary.get("timing_and_dispatches") if isinstance(summary.get("timing_and_dispatches"), dict) else {}
    gates = summary.get("quality_and_verdict_gates") if isinstance(summary.get("quality_and_verdict_gates"), dict) else {}
    remaining = summary.get("remaining_obligations_before_flow_or_milestone_completion")
    locators = summary.get("recovery_locators")

    if timing.get("billed_cost") != "unknown" or timing.get("speed_or_cost_gate_used") is not False:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "pre_switch_review_summary.timing_and_dispatches",
            {"billed_cost": "unknown", "speed_or_cost_gate_used": False},
            {"billed_cost": timing.get("billed_cost"), "speed_or_cost_gate_used": timing.get("speed_or_cost_gate_used")},
            _owner.EXPECTED_EVIDENCE_PATH,
        ))

    for gkey, gexp in (
        ("quality_floor_violated", False),
        ("automated_flow_passed", True),
        ("manual_pending", True),
        ("flow_completed", False),
        ("cumulative_full_mvg_completed", False),
        ("milestone_completed", False),
        ("publish_pointer_mutated", False),
        ("speed_or_cost_gate_used", False),
    ):
        if gates.get(gkey) is not gexp:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, f"pre_switch_review_summary.quality_and_verdict_gates.{gkey}", gexp, gates.get(gkey), _owner.EXPECTED_EVIDENCE_PATH))

    rem_ids = {r.get("id") for r in (remaining or []) if isinstance(r, dict) and _owner._is_nonempty_str(r.get("id"))} if isinstance(remaining, list) else set()
    if _owner.MANUAL_SIGNOFF_ID not in rem_ids or not any("m1-full" in rid for rid in rem_ids):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            "pre_switch_review_summary.remaining_obligations",
            f"must list {_owner.MANUAL_SIGNOFF_ID} and m1-full cumulative obligations",
            sorted(rem_ids),
            _owner.EXPECTED_EVIDENCE_PATH,
        ))

    if not isinstance(locators, dict):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.SCHEMA_MISMATCH, _owner.codec.Stage.CONTENT, "pre_switch_review_summary.recovery_locators", "dict", type(locators).__name__, _owner.EXPECTED_EVIDENCE_PATH))
    else:
        missing_loc = [k for k in _owner.REQUIRED_RECOVERY_LOCATOR_KEYS if not _owner._is_nonempty_str(locators.get(k))]
        if missing_loc:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING, _owner.codec.Stage.CONTENT, "pre_switch_review_summary.recovery_locators", list(_owner.REQUIRED_RECOVERY_LOCATOR_KEYS), {"missing": missing_loc}, _owner.EXPECTED_EVIDENCE_PATH))

    default_b_enabled, policy_state = _owner._inspect_live_policy_and_switch_boundary(root, policy_doc, catalog_doc, diagnostics)

    after_knowledge = _owner.reward_core._snapshot_knowledge_pointers(root)
    knowledge_unchanged = before_knowledge == after_knowledge
    if not knowledge_unchanged:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "knowledge_pointers", before_knowledge, after_knowledge, None))

    return {
        "ok": len(diagnostics) == start_len,
        "billed_cost": timing.get("billed_cost"),
        "policy_state": policy_state,
        "knowledge_pointers_unchanged": knowledge_unchanged,
        "remaining_obligation_ids": sorted(rem_ids),
    }, default_b_enabled
