"""Adapter state ownership."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_ac2(_owner, root: Path, ctx: dict[str, Any], sources: dict[str, str], baseline_digests: dict[str, str], diagnostics: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    start_len = len(diagnostics)
    binding3 = ctx.get("binding3") or {}
    binding_objects = list(binding3.get("implementation_objects") or []) if isinstance(binding3, dict) else []
    wiring = _owner.ch7_slice.inspect_scene_and_adapter_wiring(
        root,
        scene_paths=[_owner.REWARD_SCENE_PATH],
        adapter_paths=[_owner.REWARD_GD_PATH, _owner.THIN_ADAPTER_PATH],
        binding_objects=binding_objects,
    )
    if not wiring.get("wiring_static_ok") or wiring.get("findings"):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "scene_adapter_static_wiring",
            "wiring_static_ok=True and findings=[]",
            wiring.get("findings"),
            _owner.THIN_ADAPTER_PATH,
        ))

    # Manual zones, 3-card slots, card art texture refs, and ZH/EN localization keys
    reward_text = sources.get(_owner.REWARD_SCENE_PATH, "")
    adapter_text = sources.get(_owner.THIN_ADAPTER_PATH, "")
    slots_present = all(f'[node name="CardSlot{i}"' in reward_text for i in (1, 2, 3))
    manual_props_present = all(tok in reward_text for tok in ("offset_left = 12.0", "theme_override_constants/margin_left = 48", "custom_minimum_size = Vector2(220, 300)"))
    art_refs_present = "Assets/Textures/Cards/" in adapter_text
    if not (slots_present and manual_props_present and art_refs_present):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.REWARD_SCENE_PATH, "3 CardSlots, manual layout props, and card art refs preserved", {"slots": slots_present, "manual_props": manual_props_present, "art_refs": art_refs_present}, _owner.REWARD_SCENE_PATH))

    missing_i18n: dict[str, list[str]] = {}
    for csv_rel in _owner.TRANSLATION_FILES:
        csv_text = _owner.reward_core._safe_read_text(root, csv_rel, diagnostics)
        if csv_text is not None:
            keys_in_file = {line.split(",", 1)[0].strip() for line in csv_text.splitlines() if "," in line}
            miss = [k for k in _owner.REQUIRED_LOCALIZATION_KEYS if k not in keys_in_file]
            if miss:
                missing_i18n[csv_rel] = miss
    if missing_i18n:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "localization_keys", list(_owner.REQUIRED_LOCALIZATION_KEYS), missing_i18n, "Game.Godot/Translations"))

    # Non-target scenes and Game.Core/Contracts untouched vs baseline
    non_target_ok = True
    for srel in _owner.NON_TARGET_SCENES:
        stext = _owner.reward_core._safe_read_text(root, srel, diagnostics)
        if stext is None or "Reward.tscn" in stext:
            non_target_ok = False
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, srel, "non-target scene intact without Reward.tscn embedding", "missing_or_embedded", srel))

    contract_mismatches: list[str] = []
    for crel in _owner.reward_core.M1_PRESERVED_CONTRACTS:
        expected_digest = baseline_digests.get(crel)
        if not expected_digest:
            continue
        try:
            actual_digest = _owner.reward_core._normalized_text_digest(_owner.reward_core._safe_read_bytes(root, crel))
            if actual_digest != expected_digest:
                contract_mismatches.append(crel)
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            contract_mismatches.append(f"{crel}:{exc}")
    if contract_mismatches:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "m1_contracts_preserved", "Game.Core/Contracts untouched vs reward-scope-baseline.v1.json", contract_mismatches, "Game.Core/Contracts"))

    ac2 = {
        "ok": len(diagnostics) == start_len,
        "wiring_static_ok": bool(wiring.get("wiring_static_ok")),
        "wiring_findings_count": len(wiring.get("findings") or []),
        "manual_regions_preserved": manual_props_present and slots_present,
        "card_art_refs_preserved": art_refs_present,
        "localization_keys_preserved": len(missing_i18n) == 0,
        "non_target_scenes_untouched": non_target_ok,
        "contracts_preserved": len(contract_mismatches) == 0,
    }
    return ac2, wiring
