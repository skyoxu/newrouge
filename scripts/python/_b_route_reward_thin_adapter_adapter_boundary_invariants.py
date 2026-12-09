"""Adapter boundary invariants."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_ac4(_owner, root: Path, sources: dict[str, str], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)
    adapter_clean = _owner.reward_core._strip_cs_comments(sources.get(_owner.THIN_ADAPTER_PATH, ""))
    bridge_clean = _owner.reward_core._strip_cs_comments(sources.get(_owner.SESSION_BRIDGE_PATH, ""))

    dup_guard_ok = "_submissionInFlight" in adapter_clean and "submission_in_flight" in adapter_clean
    bridge_guard_ok = all(tok in bridge_clean for tok in ("ClaimWritebackCount", "SkipWritebackCount", "CommandService.Confirm", "CommandService.Skip", "CommandService.ResolveRouteReturn"))
    if not dup_guard_ok:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.THIN_ADAPTER_PATH, "duplicate-submit guard (_submissionInFlight / submission_in_flight)", "missing_guard", _owner.THIN_ADAPTER_PATH))
    if not bridge_guard_ok:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.SESSION_BRIDGE_PATH, "writeback counters and governed CommandService Confirm/Skip/ResolveRouteReturn delegation", "missing_bridge_delegation", _owner.SESSION_BRIDGE_PATH))

    new_suite = _owner._inspect_gdunit_suite(root, _owner.NEW_GDUNIT_SUITE_PATH, min_tests=5, diagnostics=diagnostics)
    existing_suites = [_owner._inspect_gdunit_suite(root, srel, min_tests=1, diagnostics=diagnostics) for srel in _owner.EXISTING_GDUNIT_SUITES]
    return {
        "ok": len(diagnostics) == start_len,
        "duplicate_submit_guard_verified": dup_guard_ok and bridge_guard_ok,
        "new_gdunit_suite": new_suite,
        "existing_gdunit_suites": existing_suites,
    }


def _verify_ac5(_owner, root: Path, ctx: dict[str, Any], before_knowledge: dict[str, str | None], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)
    gp_task = ctx.get("gp_task") or {}
    contract_refs = list(gp_task.get("contractRefs") or []) if isinstance(gp_task, dict) else []
    event_types_text = _owner.reward_core._safe_read_text(root, _owner.EVENT_TYPES_PATH, diagnostics) or ""
    missing_refs = [cref for cref in contract_refs if f'"{cref}"' not in event_types_text]
    if not contract_refs or missing_refs:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.MAPPING_MISMATCH, _owner.codec.Stage.CONTENT, _owner.EVENT_TYPES_PATH, contract_refs or "nonempty Task 135 contractRefs", {"missing_refs": missing_refs}, _owner.EVENT_TYPES_PATH))

    after_knowledge = _owner.reward_core._snapshot_knowledge_pointers(root)
    knowledge_unchanged = before_knowledge == after_knowledge
    if not knowledge_unchanged:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "knowledge_pointers", before_knowledge, after_knowledge, None))

    pending_downstream_obligations = [
        {"id": "story_5_6_cross_restart_continue_persistence", "story": "5-6", "status": "pending_downstream"},
        {"id": "story_5_7_windows_dual_path_and_manual_signoff", "story": "5-7", "status": "pending_downstream"},
        {"id": "manual:reward-visual-and-feel-signoff", "task_id": _owner.EXPECTED_CONSUMER_TASK_ID, "story": "5-7", "status": "pending_manual_signoff", "owner": "human_qa"},
    ]
    return {
        "ok": len(diagnostics) == start_len,
        "task_id": _owner.EXPECTED_CONSUMER_TASK_ID,
        "business_id": _owner.EXPECTED_BUSINESS_ID,
        "contract_refs_verified": contract_refs,
        "knowledge_pointers_unchanged": knowledge_unchanged,
        "pending_downstream_obligations": pending_downstream_obligations,
    }
