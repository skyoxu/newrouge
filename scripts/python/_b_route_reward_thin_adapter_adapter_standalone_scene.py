"""Adapter standalone scene."""

from __future__ import annotations

def _verify_adapter_scene_and_binding(_owner, diagnostics, sources, root, plan_id, binding2, binding3):
    b2_ok = isinstance(binding2, dict) and binding2.get("stage") == "4" and binding2.get("plan_id") == plan_id
    b3_ok = isinstance(binding3, dict) and binding3.get("stage") == "5" and binding3.get("plan_id") == plan_id
    if not (b2_ok and b3_ok):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "stage4_stage5_bindings", "binding 2 stage=4 and binding 3 stage=5", {"b2": binding2 and binding2.get("stage"), "b3": binding3 and binding3.get("stage")}, f"docs/planning/b-route/bindings/{plan_id}/3.json"))

    impl_objs = {obj.get("id"): obj for obj in (binding3.get("implementation_objects") or []) if isinstance(obj, dict)} if isinstance(binding3, dict) else {}
    adp_obj = impl_objs.get("ADP-REWARD-THIN-SCENE")
    bind_obj = impl_objs.get("BIND-REWARD-SCENE-CONTROLS")
    scene_obj = impl_objs.get("SCENE-REWARD-NATIVE")
    objects_ok = (
        isinstance(adp_obj, dict)
        and adp_obj.get("expected_type") == "Game.Godot.Scripts.Reward.RewardSceneThinAdapter"
        and _owner.EXPECTED_CONSUMER_TASK_ID in (adp_obj.get("responsible_task_ids") or [])
        and isinstance(bind_obj, dict)
        and _owner.EXPECTED_CONSUMER_TASK_ID in (bind_obj.get("responsible_task_ids") or [])
        and isinstance(scene_obj, dict)
        and _owner.EXPECTED_CONSUMER_TASK_ID in (scene_obj.get("responsible_task_ids") or [])
    )
    if not objects_ok:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.MAPPING_MISMATCH, _owner.codec.Stage.CONTENT, "stage4_impl_objects", "ADP-REWARD-THIN-SCENE, BIND-REWARD-SCENE-CONTROLS, SCENE-REWARD-NATIVE bound to Task 135", sorted(impl_objs), f"docs/planning/b-route/bindings/{plan_id}/3.json"))

    # Standalone Reward.tscn & exact raw digest check
    reward_raw_digest = None
    reward_standalone = False
    try:
        reward_bytes = _owner.reward_core._safe_read_bytes(root, _owner.REWARD_SCENE_PATH)
        reward_raw_digest = _owner.codec.raw_digest(reward_bytes)
        reward_text = reward_bytes.decode("utf-8", errors="strict")
        sources[_owner.REWARD_SCENE_PATH] = reward_text
        reward_standalone = '[node name="RewardScene" type="Control"]' in reward_text
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        diagnostics.append(_owner._diag(_owner.reward_core._classify_read_exc(exc), _owner.codec.Stage.PATH, _owner.REWARD_SCENE_PATH, "readable native Reward.tscn", str(exc)[:200], _owner.REWARD_SCENE_PATH))
    if reward_raw_digest != _owner.REWARD_SCENE_RAW_DIGEST:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.REWARD_SCENE_PATH, _owner.REWARD_SCENE_RAW_DIGEST, reward_raw_digest, _owner.REWARD_SCENE_PATH))
    if not reward_standalone:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.REWARD_SCENE_PATH, '[node name="RewardScene" type="Control"]', "missing_root_control", _owner.REWARD_SCENE_PATH))

    combat_text = _owner.reward_core._safe_read_text(root, "Game.Godot/Scenes/Combat.tscn", diagnostics)
    reward_embedded_in_combat = bool(combat_text and ("Reward.tscn" in combat_text or "RewardScene" in combat_text))
    if reward_embedded_in_combat:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "Game.Godot/Scenes/Combat.tscn", "Reward.tscn NOT embedded in Combat.tscn", "embedded_reference_found", "Game.Godot/Scenes/Combat.tscn"))
    return b2_ok, b3_ok, objects_ok, reward_raw_digest, reward_standalone, reward_embedded_in_combat
