"""Continue actual handoff."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_ac5(_owner, root: Path, before_knowledge: dict[str, str | None], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)
    new_xunit = _owner._inspect_xunit_suite(root, _owner.NEW_XUNIT_SUITE_PATH, min_facts=8, strict_naming=True, diagnostics=diagnostics)
    new_gdunit = _owner.reward_adapter._inspect_gdunit_suite(root, _owner.NEW_GDUNIT_SUITE_PATH, min_tests=7, diagnostics=diagnostics)
    existing_xunit = [
        _owner._inspect_xunit_suite(root, rel, min_facts=1, strict_naming=False, diagnostics=diagnostics)
        for rel in _owner.EXISTING_XUNIT_OFFER_SAVE_SUITES
    ]
    existing_gdunit = [
        _owner.reward_adapter._inspect_gdunit_suite(root, rel, min_tests=1, diagnostics=diagnostics)
        for rel in _owner.EXISTING_GDUNIT_CONTINUE_SUITES
    ]

    after_knowledge = _owner.reward_core._snapshot_knowledge_pointers(root)
    knowledge_unchanged = before_knowledge == after_knowledge
    if not knowledge_unchanged:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "knowledge_pointers", before_knowledge, after_knowledge, None))

    pending_downstream_obligations = [
        {"id": "story_5_7_windows_dual_path_and_manual_signoff", "story": "5-7", "status": "pending_downstream"},
        {"id": "manual:reward-visual-and-feel-signoff", "task_id": _owner.EXPECTED_CONSUMER_TASK_ID, "story": "5-7", "status": "pending_manual_signoff", "owner": "human_qa"},
    ]
    return {
        "ok": len(diagnostics) == start_len,
        "new_xunit_suite": new_xunit,
        "new_gdunit_suite": new_gdunit,
        "existing_xunit_offer_save_suites": existing_xunit,
        "existing_gdunit_continue_suites": existing_gdunit,
        "knowledge_pointers_unchanged": knowledge_unchanged,
        "pending_downstream_obligations": pending_downstream_obligations,
    }
