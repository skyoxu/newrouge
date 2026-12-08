"""Dual verdict truth."""

from __future__ import annotations

from typing import Any


def _verify_ac3(_owner, evidence: dict[str, Any], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)
    verdicts = evidence.get("completion_verdicts_summary")
    invariants = evidence.get("invariants")
    if not isinstance(verdicts, dict) or not isinstance(invariants, dict):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.SCHEMA_MISMATCH, _owner.codec.Stage.CONTENT, "completion_verdicts_summary", "dict with invariants", type(verdicts).__name__, _owner.EXPECTED_EVIDENCE_PATH))
        return {"ok": False}

    t134 = verdicts.get("task_134") if isinstance(verdicts.get("task_134"), dict) else {}
    t135 = verdicts.get("task_135") if isinstance(verdicts.get("task_135"), dict) else {}
    f_reward = verdicts.get("flow_combat_reward_return") if isinstance(verdicts.get("flow_combat_reward_return"), dict) else {}
    f_plan = verdicts.get("flow_plan_id") if isinstance(verdicts.get("flow_plan_id"), dict) else {}

    if t134.get("task_local_satisfied") is not True or t134.get("flow_completed") is not False:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "verdicts.task_134", {"task_local_satisfied": True, "flow_completed": False}, t134, _owner.EXPECTED_EVIDENCE_PATH))
    if t135.get("manual_pending") is not True or t135.get("flow_completed") is not False:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "verdicts.task_135", {"manual_pending": True, "flow_completed": False}, t135, _owner.EXPECTED_EVIDENCE_PATH))

    for label, fdoc in (("flow_combat_reward_return", f_reward), ("flow_plan_id", f_plan)):
        if (
            fdoc.get("automated_flow_passed") is not True
            or fdoc.get("runtime_verified") is not True
            or fdoc.get("manual_pending") is not True
            or fdoc.get("flow_completed") is not False
            or fdoc.get("verdict_status") != "manual_pending"
        ):
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                f"verdicts.{label}",
                {"verdict_status": "manual_pending", "automated_flow_passed": True, "runtime_verified": True, "manual_pending": True, "flow_completed": False},
                fdoc,
                _owner.EXPECTED_EVIDENCE_PATH,
            ))

    if invariants.get("manual_pending") is not True or invariants.get("flow_completed") is not False:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "invariants.flow_completed",
            {"manual_pending": True, "flow_completed": False},
            {"manual_pending": invariants.get("manual_pending"), "flow_completed": invariants.get("flow_completed")},
            _owner.EXPECTED_EVIDENCE_PATH,
        ))

    return {
        "ok": len(diagnostics) == start_len,
        "automated_flow_passed": f_reward.get("automated_flow_passed") is True and f_plan.get("automated_flow_passed") is True,
        "manual_signoff_id": _owner.MANUAL_SIGNOFF_ID,
        "manual_pending": True,
        "flow_completed": False,
    }
