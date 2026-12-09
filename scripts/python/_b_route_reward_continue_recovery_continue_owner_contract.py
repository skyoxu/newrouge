"""Continue owner contract."""

from __future__ import annotations

from typing import Any


def _verify_ac2(_owner, sources: dict[str, str], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)
    owner_clean = _owner._strip_cs_comments_safe(sources.get(_owner.reward_core.REWARD_STATE_OWNER_PATH, ""))
    bridge_clean = _owner._strip_cs_comments_safe(sources.get(_owner.reward_adapter.SESSION_BRIDGE_PATH, ""))
    adapter_clean = _owner._strip_cs_comments_safe(sources.get(_owner.reward_adapter.THIN_ADAPTER_PATH, ""))
    menu_clean = _owner._strip_cs_comments_safe(sources.get(_owner.MAIN_MENU_CS_PATH, ""))
    main_gd_raw = sources.get(_owner.reward_adapter.MAIN_GD_PATH, "")
    reward_gd_raw = sources.get(_owner.reward_adapter.REWARD_GD_PATH, "")

    owner_settled_ok = all(tok in owner_clean for tok in (
        "RewardCommandErrorCodes.AlreadySettled",
        "AlreadyTransitioned: true",
        "TransitionCommitted: false",
        'BossSettlementRoute = "Settlement"',
    ))
    if not owner_settled_ok:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.reward_core.REWARD_STATE_OWNER_PATH, "idempotent settled AlreadySettled + Map/BossSettlementRoute", "missing_settled_idempotency", _owner.reward_core.REWARD_STATE_OWNER_PATH))

    restore_body = _owner.reward_adapter._extract_cs_method_body(bridge_clean, "public global::Godot.Collections.Dictionary RestoreContinueFromSlot(")
    restore_routing_ok = bool(
        restore_body
        and "BossSettlementRoute" in restore_body
        and "MapRoute" in restore_body
        and "CommandService.Confirm(" not in restore_body
        and "CommandService.Skip(" not in restore_body
        and "WriteBoundaryAutosaveToSlot(" not in restore_body
    )
    if not restore_routing_ok:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.reward_adapter.SESSION_BRIDGE_PATH, "RestoreContinueFromSlot routes settled saves to Map/Settlement with 0 duplicate grants/writes", "invalid_or_missing_restore_body", _owner.reward_adapter.SESSION_BRIDGE_PATH))

    main_gd_clean = _owner.reward_adapter._strip_gd_comments(main_gd_raw)
    main_settled_ok = all(tok in main_gd_clean for tok in ("_handle_reward_continue_resume", "_show_settlement_scene", "MAP_SCENE", "is_boss_encounter"))
    if not main_settled_ok:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.reward_adapter.MAIN_GD_PATH, "settled Continue routing to MAP_SCENE or Boss Settlement", "missing_settled_routing", _owner.reward_adapter.MAIN_GD_PATH))

    forbidden_hits: dict[str, _owner.Any] = {}
    main_gd_hits = _owner.reward_adapter._find_gd_production_forbidden_hits(main_gd_raw, allow_snapshot_def=True)
    reward_gd_hits = _owner.reward_adapter._find_gd_production_forbidden_hits(reward_gd_raw, allow_snapshot_def=False)
    adapter_hits = _owner._find_cs_production_forbidden_hits(adapter_clean, allow_fortest_decls=False)
    bridge_hits = _owner._find_cs_production_forbidden_hits(bridge_clean, allow_fortest_decls=True)
    menu_hits = _owner._find_cs_production_forbidden_hits(
        menu_clean,
        allow_fortest_decls=True,
        allowed_legacy_fields=_owner._MAIN_MENU_LEGACY_FORTEST_FIELDS,
    )

    for rel, hits in (
        (_owner.reward_adapter.MAIN_GD_PATH, main_gd_hits),
        (_owner.reward_adapter.REWARD_GD_PATH, reward_gd_hits),
        (_owner.reward_adapter.THIN_ADAPTER_PATH, adapter_hits),
        (_owner.reward_adapter.SESSION_BRIDGE_PATH, bridge_hits),
        (_owner.MAIN_MENU_CS_PATH, menu_hits),
    ):
        if hits:
            forbidden_hits[rel] = hits
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, rel, "zero forbidden *ForTest calls or _reward_selection_state_by_context in production code", hits, rel))

    return {
        "ok": len(diagnostics) == start_len,
        "settled_idempotency_verified": owner_settled_ok and restore_routing_ok and main_settled_ok,
        "production_forbidden_hits": forbidden_hits,
    }
