"""Continue domain ownership."""

from __future__ import annotations

def _verify_continue_domain_and_bridge(_owner, diagnostics, sources):
    owner_clean = _owner._strip_cs_comments_safe(sources.get(_owner.reward_core.REWARD_STATE_OWNER_PATH, ""))
    cmd_clean = _owner._strip_cs_comments_safe(sources.get(_owner.reward_core.REWARD_COMMAND_SERVICE_PATH, ""))
    bridge_clean = _owner._strip_cs_comments_safe(sources.get(_owner.reward_adapter.SESSION_BRIDGE_PATH, ""))
    menu_clean = _owner._strip_cs_comments_safe(sources.get(_owner.MAIN_MENU_CS_PATH, ""))
    main_gd_clean = _owner.reward_adapter._strip_gd_comments(sources.get(_owner.reward_adapter.MAIN_GD_PATH, ""))
    reward_gd_clean = _owner.reward_adapter._strip_gd_comments(sources.get(_owner.reward_adapter.REWARD_GD_PATH, ""))

    owner_tokens = (
        'LockSavePointPrefix = "reward_lock:"',
        'SettledSavePointPrefix = "reward_settled:"',
        "ValidateAndRestoreContinue",
        "RngStreamType.Run",
        "RngStreamType.Combat",
        "RngStreamType.Event",
        "RngStreamType.Loot",
        "RngStreamType.Offer",
        "IsReEntry: true",
        "AutosaveWritten: null",
    )
    missing_owner = [t for t in owner_tokens if t not in owner_clean]
    if missing_owner or "ADR-0032" not in sources.get(_owner.reward_core.REWARD_STATE_OWNER_PATH, ""):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.reward_core.REWARD_STATE_OWNER_PATH, list(owner_tokens), {"missing": missing_owner}, _owner.reward_core.REWARD_STATE_OWNER_PATH))

    if "_stateOwner.ValidateAndRestoreContinue(" not in cmd_clean:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.reward_core.REWARD_COMMAND_SERVICE_PATH, "delegation to _stateOwner.ValidateAndRestoreContinue", "missing_delegation", _owner.reward_core.REWARD_COMMAND_SERVICE_PATH))

    bridge_tokens = (
        '"user://autosave_slot.json"',
        "IsGovernedRewardSavePoint",
        "ValidateRewardEnvelopeRoot",
        "ValidateAndRestoreContinue(",
        "RestoreContinueFromSlot",
        "new RewardProductionStateOwner()",
    )
    missing_bridge = [t for t in bridge_tokens if t not in bridge_clean]
    if missing_bridge:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.reward_adapter.SESSION_BRIDGE_PATH, list(bridge_tokens), {"missing": missing_bridge}, _owner.reward_adapter.SESSION_BRIDGE_PATH))
    return menu_clean, main_gd_clean, reward_gd_clean, missing_owner, missing_bridge
