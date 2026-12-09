"""Core stage4 binding."""

from __future__ import annotations

from typing import Any


def _verify_core_stage4_state_types(_owner, diagnostics, binding_rel, plan_doc, binding_doc):
    stage4_sem: dict[str, _owner.Any] = {}
    if isinstance(plan_doc, dict) and isinstance(binding_doc, dict):
        try:
            stage4_sem = _owner.ch4_binding.extract_stage4_semantics(plan_doc, binding_doc)
        except _owner.codec.CodecError as exc:
            diagnostics.append(exc.diagnostic.to_dict())

    expected_types = sorted({
        obj.get("expected_type")
        for obj in (binding_doc.get("implementation_objects") or [])
        if type(obj) is dict
        and _owner.EXPECTED_PRODUCER_TASK_ID in (obj.get("responsible_task_ids") or [])
        and type(obj.get("expected_type")) is str
        and obj["expected_type"].startswith("Game.Core.Services.Reward.")
    }) if isinstance(binding_doc, dict) else []

    stage4_types_expected = [
        "Game.Core.Services.Reward.RewardPresentationSnapshot",
        "Game.Core.Services.Reward.RewardProductionCommandService",
    ]
    stage4_owner_expected = "RewardProductionStateOwner"
    state_owners = sorted({
        str(meta.get("single_owner") or "")
        for meta in (stage4_sem.get("read_only_states") or [])
        if type(meta) is dict
        and _owner.EXPECTED_PRODUCER_TASK_ID in (meta.get("responsible_task_ids") or [])
        and meta.get("single_owner")
    })
    stage4_binding_ok = (
        expected_types == stage4_types_expected
        and state_owners == [stage4_owner_expected]
    )
    if not stage4_binding_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            binding_rel,
            {"expected_types": stage4_types_expected, "single_owner": [stage4_owner_expected]},
            {"expected_types": expected_types, "single_owner": state_owners},
            binding_rel,
        ))
    return expected_types, state_owners
