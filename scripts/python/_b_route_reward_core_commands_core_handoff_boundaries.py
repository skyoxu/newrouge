"""Core handoff boundaries."""

from __future__ import annotations

from _b_route_reward_core_commands_core_adapter_obligation import _inspect_preserved_story55_adapter_obligations
from pathlib import Path
from typing import Any


def _report_core_handoff_boundaries(
    _owner, start_len, diagnostics, thin_adapter_present, root, story55_mismatches, before_knowledge,
):
    after_knowledge = _owner._snapshot_knowledge_pointers(root)
    knowledge_unchanged = before_knowledge == after_knowledge
    if not knowledge_unchanged:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "knowledge_pointers",
            before_knowledge,
            after_knowledge,
            None,
        ))

    adapter_obligation = {
        "id": "ADP-REWARD-THIN-SCENE",
        "task_id": _owner.EXPECTED_CONSUMER_TASK_ID,
        "story": "5-5",
        "status": "implemented_downstream" if thin_adapter_present else "pending_downstream",
        "owner": "Game.Godot.Scripts.Reward.RewardSceneThinAdapter",
    }
    manual_obligation = {
        "id": "manual:reward-visual-and-feel-signoff",
        "task_id": _owner.EXPECTED_CONSUMER_TASK_ID,
        "story": "5-7",
        "status": "pending_manual_signoff",
        "owner": "human_qa",
    }
    if thin_adapter_present:
        handoff_mode = "story_5_5_plus_adapter_present"
        implemented_downstream_obligations = [adapter_obligation]
        pending_downstream_obligations = [manual_obligation]
    else:
        handoff_mode = "story_5_4_pre_adapter"
        implemented_downstream_obligations = []
        pending_downstream_obligations = [adapter_obligation, manual_obligation]

    return {
        "ok": len(diagnostics) == start_len,
        "handoff_mode": handoff_mode,
        "story_5_5_thin_adapter_path": _owner.STORY_55_THIN_ADAPTER_PATH,
        "story_5_5_thin_adapter_present": thin_adapter_present,
        "story_5_5_untouched_files": list(_owner.STORY_55_UNTOUCHED_FILES),
        "story_5_5_mismatches": story55_mismatches,
        "knowledge_pointers_unchanged": knowledge_unchanged,
        "implemented_downstream_obligations": implemented_downstream_obligations,
        "pending_downstream_obligations": pending_downstream_obligations,
        "local_command_scope_only": True,
        "runtime_verified": False,
        "flow_completed": False,
        "default_b_enabled": False,
    }


def _verify_ac5_handoff_boundaries(_owner, root: Path, baseline_digests: dict[str, str], before_knowledge: dict[str, str | None], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)

    thin_adapter_present, story55_mismatches = _inspect_preserved_story55_adapter_obligations(
        _owner, diagnostics, root, baseline_digests,
    )

    return _report_core_handoff_boundaries(
        _owner, start_len, diagnostics, thin_adapter_present, root, story55_mismatches, before_knowledge,
    )
