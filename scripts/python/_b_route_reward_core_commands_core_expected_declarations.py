"""Core expected declarations."""

from __future__ import annotations

def _scan_core_declarations_and_summarize(
    _owner, start_len, diagnostics, root, plan_id, resolved_route, expected_types, state_owners,
    csproj_bcl_only, core_cs_files, godot_violations,
):
    loaded_sources: dict[str, str] = {}
    expected_decls = {
        _owner.REWARD_STATE_OWNER_PATH: "class RewardProductionStateOwner",
        _owner.REWARD_SNAPSHOT_PATH: "class RewardPresentationSnapshot",
        _owner.REWARD_COMMAND_SERVICE_PATH: "class RewardProductionCommandService",
    }
    type_matches: dict[str, bool] = {}
    for rel_path, decl_token in expected_decls.items():
        text = _owner._safe_read_text(root, rel_path, diagnostics)
        if text is None:
            type_matches[rel_path] = False
            continue
        loaded_sources[rel_path] = text
        stripped_text = _owner._strip_cs_comments(text)
        ns_ok = "namespace Game.Core.Services.Reward;" in stripped_text
        decl_ok = decl_token in stripped_text
        type_matches[rel_path] = ns_ok and decl_ok
        if not type_matches[rel_path]:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                rel_path,
                {"namespace": "Game.Core.Services.Reward", "declaration": decl_token},
                {"namespace_ok": ns_ok, "declaration_ok": decl_ok},
                rel_path,
            ))

    ac1 = {
        "ok": len(diagnostics) == start_len,
        "task_id": _owner.EXPECTED_PRODUCER_TASK_ID,
        "route": resolved_route,
        "plan_id": plan_id,
        "stage4_expected_types": expected_types,
        "stage4_single_owner": state_owners,
        "csproj_bcl_only": csproj_bcl_only,
        "game_core_cs_count": len(core_cs_files),
        "godot_violations": godot_violations,
        "service_type_matches": type_matches,
    }
    return ac1, loaded_sources
