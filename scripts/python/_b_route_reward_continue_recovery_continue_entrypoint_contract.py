"""Continue entrypoint contract."""

from __future__ import annotations

def _verify_continue_entrypoints(
    _owner, start_len, diagnostics, sources, verified_task_origins, adr_ok, menu_clean, main_gd_clean,
    reward_gd_clean, missing_owner, missing_bridge,
):
    menu_tokens = (
        '"user://autosave_slot.json"',
        "RewardProductionSessionBridge.IsGovernedRewardSavePoint",
        "RewardProductionSessionBridge.ValidateRewardEnvelopeRoot",
    )
    missing_menu = [t for t in menu_tokens if t not in menu_clean]
    if missing_menu:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.MAIN_MENU_CS_PATH, list(menu_tokens), {"missing": missing_menu}, _owner.MAIN_MENU_CS_PATH))

    main_gd_tokens = (
        '"reward_lock:"',
        '"reward_settled:"',
        '"user://autosave_slot.json"',
        '"RestoreContinueFromSlot"',
        "GetRewardSessionBridge",
    )
    missing_main_gd = [t for t in main_gd_tokens if t not in main_gd_clean]
    if missing_main_gd:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.reward_adapter.MAIN_GD_PATH, list(main_gd_tokens), {"missing": missing_main_gd}, _owner.reward_adapter.MAIN_GD_PATH))

    if "GetRewardSessionBridge" not in reward_gd_clean or '"BindScene"' not in reward_gd_clean:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.reward_adapter.REWARD_GD_PATH, "GetRewardSessionBridge + BindScene adapter rebuild", "missing_wiring", _owner.reward_adapter.REWARD_GD_PATH))

    return {
        "ok": len(diagnostics) == start_len,
        "verified_task_origins": verified_task_origins,
        "adr_0032_verified": adr_ok,
        "single_slot_path": "user://autosave_slot.json",
        "continue_wiring_verified": not (missing_owner or missing_bridge or missing_menu or missing_main_gd),
    }, sources
