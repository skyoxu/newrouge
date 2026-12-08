"""Stage4 reward interfaces."""

from __future__ import annotations

from typing import Any


def _load_stage4_semantic_interfaces(_owner, sem4):
    cmds_by_id = {c["id"]: c for c in sem4.get("commands", [])}
    states_by_id = {s["id"]: s for s in sem4.get("read_only_states", [])}
    adapters = sem4.get("adapters", [])
    bindings_list = sem4.get("bindings", [])
    scenes = sem4.get("scenes_and_resources", [])
    ui_slice = sem4.get("ui_slice", {})

    def _is_valid_cmd_entry(cid: str, c: dict[str, Any]) -> bool:
        if _owner._FAKE_ID_RE.search(str(c.get("expected_type") or "")):
            return False
        if _owner.EXPECTED_PRODUCER_TASK_ID not in (c.get("responsible_task_ids") or []):
            return False
        if cid.startswith("command:") and cid.removeprefix("command:") in _owner.REQUIRED_COMMAND_IDS and not c.get("owner"):
            return True
        return c.get("owner") == "RewardProductionStateOwner"

    def _is_valid_state_entry(sid: str, s: dict[str, Any]) -> bool:
        if sid.startswith("state:") and sid.removeprefix("state:") in _owner.REQUIRED_STATE_IDS and not s.get("single_owner"):
            return _owner.EXPECTED_PRODUCER_TASK_ID in (s.get("responsible_task_ids") or [])
        return (
            s.get("single_owner") == "RewardProductionStateOwner"
            and {"adapter", "ui"}.issubset(set(s.get("forbidden_direct_writers") or []))
        )
    return cmds_by_id, states_by_id, adapters, bindings_list, scenes, ui_slice, _is_valid_cmd_entry, _is_valid_state_entry


def _verify_reward_domain_interfaces_and_scene(
    _owner, cmds_by_id, states_by_id, adapters, bindings_list, scenes, ui_slice, _is_valid_cmd_entry,
    _is_valid_state_entry, root,
):
    cmds_ok = (
        set(_owner.REQUIRED_COMMAND_IDS).issubset(set(cmds_by_id))
        and all(cmds_by_id[cid].get("owner") == "RewardProductionStateOwner" for cid in _owner.REQUIRED_COMMAND_IDS if cid in cmds_by_id)
        and all(_is_valid_cmd_entry(cid, c) for cid, c in cmds_by_id.items())
    )
    states_ok = (
        set(_owner.REQUIRED_STATE_IDS).issubset(set(states_by_id))
        and all(
            states_by_id[sid].get("single_owner") == "RewardProductionStateOwner"
            and {"adapter", "ui"}.issubset(set(states_by_id[sid].get("forbidden_direct_writers") or []))
            for sid in _owner.REQUIRED_STATE_IDS
            if sid in states_by_id
        )
        and all(_is_valid_state_entry(sid, s) for sid, s in states_by_id.items())
    )
    adapters_ok = (
        len(adapters) >= 1
        and all(
            a.get("forbidden_arbitration") is True
            and bool(str(a.get("lifecycle_spec") or "").strip())
            and _owner.EXPECTED_CONSUMER_TASK_ID in (a.get("responsible_task_ids") or [])
            for a in adapters
        )
    )
    controls = [
        ct
        for b in bindings_list
        for ct in (b.get("control_to_target") or [])
        if isinstance(ct, dict)
    ]
    bindings_ok = (
        len(controls) >= 4
        and all(
            ct.get("direct_state_write") is False
            and ct.get("via_command") in cmds_by_id
            and ct.get("reads_state") in states_by_id
            and ct.get("target_resource") == _owner.EXPECTED_SCENE_PATH
            for ct in controls
        )
    )
    human_zones_ok = (
        ui_slice.get("applicable") is True
        and ui_slice.get("chapter7_required") is True
        and set(_owner.REQUIRED_HUMAN_ZONES).issubset(set(ui_slice.get("human_zones") or []))
        and bool(ui_slice.get("inputs"))
        and bool(ui_slice.get("methods"))
        and bool(ui_slice.get("wiring"))
    )

    scene_exists_valid = False
    try:
        scene_text = _owner._safe_read_bytes(root, _owner.EXPECTED_SCENE_PATH).decode("utf-8", errors="strict")
        scene_exists_valid = (
            "[gd_scene" in scene_text
            and 'name="RewardScene"' in scene_text
            and 'type="Control"' in scene_text
            and len(scenes) >= 1
        )
    except (OSError, UnicodeDecodeError, ValueError):
        scene_exists_valid = False
    return cmds_ok, states_ok, adapters_ok, controls, bindings_ok, human_zones_ok, scene_exists_valid
