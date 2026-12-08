"""Continue runtime contract."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_ac3(_owner, root: Path, sources: dict[str, str], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)
    main_gd_clean = _owner.reward_adapter._strip_gd_comments(sources.get(_owner.reward_adapter.MAIN_GD_PATH, ""))
    menu_clean = _owner._strip_cs_comments_safe(sources.get(_owner.MAIN_MENU_CS_PATH, ""))
    bridge_clean = _owner._strip_cs_comments_safe(sources.get(_owner.reward_adapter.SESSION_BRIDGE_PATH, ""))
    owner_clean = _owner._strip_cs_comments_safe(sources.get(_owner.reward_core.REWARD_STATE_OWNER_PATH, ""))

    combat_resume_ok = (
        'save_point_id.begins_with("combat")' in main_gd_clean
        and "return COMBAT_SCENE" in main_gd_clean
        and 'normalized.StartsWith("combat"' in menu_clean
        and 'owner = "combat"' in menu_clean
    )
    if not combat_resume_ok:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.reward_adapter.MAIN_GD_PATH, "combat* initial-state resume preserved to COMBAT_SCENE", "missing_combat_resume_boundary", _owner.reward_adapter.MAIN_GD_PATH))

    mid_combat_hits: dict[str, list[str]] = {}
    for rel, cleaned in (
        (_owner.reward_adapter.MAIN_GD_PATH, main_gd_clean),
        (_owner.MAIN_MENU_CS_PATH, menu_clean),
        (_owner.reward_adapter.SESSION_BRIDGE_PATH, bridge_clean),
        (_owner.reward_core.REWARD_STATE_OWNER_PATH, owner_clean),
    ):
        found = sorted(set(_owner._MID_COMBAT_SAVE_RE.findall(cleaned)))
        if found:
            mid_combat_hits[rel] = found
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, rel, "zero mid-combat autosave points added", found, rel))

    reward_raw_digest = None
    reward_standalone = False
    try:
        raw_scene = _owner.reward_core._safe_read_bytes(root, _owner.reward_adapter.REWARD_SCENE_PATH)
        reward_raw_digest = _owner.codec.raw_digest(raw_scene)
        reward_standalone = '[node name="RewardScene" type="Control"]' in raw_scene.decode("utf-8", errors="strict")
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        diagnostics.append(_owner._diag(_owner.reward_core._classify_read_exc(exc), _owner.codec.Stage.PATH, _owner.reward_adapter.REWARD_SCENE_PATH, "readable standalone Reward.tscn", str(exc)[:200], _owner.reward_adapter.REWARD_SCENE_PATH))
    if reward_raw_digest != _owner.reward_adapter.REWARD_SCENE_RAW_DIGEST or not reward_standalone:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.reward_adapter.REWARD_SCENE_PATH, _owner.reward_adapter.REWARD_SCENE_RAW_DIGEST, reward_raw_digest, _owner.reward_adapter.REWARD_SCENE_PATH))

    write_body = _owner.reward_adapter._extract_cs_method_body(bridge_clean, "private bool WriteBoundaryAutosaveToSlot(")
    atomic_write_ok = bool(
        write_body
        and 'targetPath + ".tmp"' in write_body
        and "Flush(flushToDisk: true)" in write_body
        and ("File.Move(tmpPath, targetPath, overwrite: true)" in write_body or "File.Replace(" in write_body)
        and "TryDeleteFileQuietly(tmpPath)" in write_body
    )
    if not atomic_write_ok:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.reward_adapter.SESSION_BRIDGE_PATH, "atomic .tmp write + flush + replace preserving previous valid autosave on failure", "missing_atomic_tmp_write", _owner.reward_adapter.SESSION_BRIDGE_PATH))

    return {
        "ok": len(diagnostics) == start_len,
        "combat_initial_boundary_preserved": combat_resume_ok,
        "mid_combat_save_hits": mid_combat_hits,
        "reward_scene_raw_digest": reward_raw_digest,
        "reward_scene_standalone_matches": reward_standalone and reward_raw_digest == _owner.reward_adapter.REWARD_SCENE_RAW_DIGEST,
        "atomic_tmp_write_preserved": atomic_write_ok,
    }
