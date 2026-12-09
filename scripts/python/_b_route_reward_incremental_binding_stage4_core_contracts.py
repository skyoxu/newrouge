"""Stage4 core contracts."""

from __future__ import annotations

from _b_route_reward_incremental_binding_stage4_reward_interfaces import _load_stage4_semantic_interfaces
from _b_route_reward_incremental_binding_stage4_reward_interfaces import _verify_reward_domain_interfaces_and_scene
from pathlib import Path
from typing import Any


def _verify_bcl_and_existing_contract_files(_owner, root, ch4_receipt):
    bcl_only_ok = True
    godot_hits: list[str] = []
    try:
        csproj_text = _owner._safe_read_bytes(root, _owner.CORE_CSPROJ_PATH).decode("utf-8", errors="strict")
        csproj_root = _owner.ET.fromstring(csproj_text)
        ref_tags = {"PackageReference", "ProjectReference", "Reference"}
        for elem in csproj_root.iter():
            local_tag = elem.tag.rsplit("}", 1)[-1] if "}" in elem.tag else elem.tag
            if local_tag not in ref_tags:
                continue
            for attr_name in ("Include", "Update"):
                attr_val = elem.attrib.get(attr_name, "")
                if "godot" in attr_val.lower():
                    bcl_only_ok = False
                    godot_hits.append(f"{_owner.CORE_CSPROJ_PATH}:{local_tag}:{attr_val}")
    except (OSError, UnicodeDecodeError, ValueError, _owner.ET.ParseError):
        bcl_only_ok = False
        godot_hits.append(_owner.CORE_CSPROJ_PATH)

    contract_file_count = 0
    try:
        contracts_dir = _owner._safe_path(root, "Game.Core/Contracts")
        _owner.observability._check_ancestors_no_reparse(root, contracts_dir)
        if _owner.os.path.lexists(contracts_dir):
            _owner.inventory.no_reparse(contracts_dir)
        if contracts_dir.is_dir():
            for rel_cs in _owner._iter_safe_rel_files(root, "Game.Core/Contracts", suffix=".cs", recursive=True):
                contract_file_count += 1
                cs_text = _owner._safe_read_bytes(root, rel_cs, allow_logs=False).decode("utf-8", errors="strict")
                if _owner._GODOT_USING_RE.search(cs_text):
                    bcl_only_ok = False
                    godot_hits.append(rel_cs)
        else:
            bcl_only_ok = False
    except (OSError, UnicodeDecodeError, ValueError):
        bcl_only_ok = False
        godot_hits.append("Game.Core/Contracts")

    ch4_target_paths = [
        t.get("path")
        for t in ((ch4_receipt or {}).get("targets") or [])
        if isinstance(t, dict) and type(t.get("path")) is str
    ]
    no_gratuitous_dto = not any(p.startswith("Game.Core/Contracts/") for p in ch4_target_paths)
    return bcl_only_ok, godot_hits, contract_file_count, no_gratuitous_dto


def _summarize_stage4_boundary(
    _owner, start_len, diagnostics, plan_doc, sem4_on_s5_ok, cmds_by_id, states_by_id, adapters,
    ui_slice, cmds_ok, states_ok, adapters_ok, controls, bindings_ok, human_zones_ok, scene_exists_valid,
    bcl_only_ok, godot_hits, contract_file_count, no_gratuitous_dto,
):
    if not (
        sem4_on_s5_ok
        and cmds_ok
        and states_ok
        and adapters_ok
        and bindings_ok
        and human_zones_ok
        and scene_exists_valid
        and bcl_only_ok
        and no_gratuitous_dto
    ):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            _owner.codec.Stage.CONTENT,
            "stage4_boundary",
            {
                "sem4_preserved_in_stage5": True,
                "commands_ok": True,
                "states_ok": True,
                "adapters_ok": True,
                "bindings_ok": True,
                "human_zones_ok": True,
                "scene_exists_valid": True,
                "bcl_only_ok": True,
                "no_gratuitous_dto": True,
            },
            {
                "sem4_preserved_in_stage5": sem4_on_s5_ok,
                "commands_ok": cmds_ok,
                "states_ok": states_ok,
                "adapters_ok": adapters_ok,
                "bindings_ok": bindings_ok,
                "human_zones_ok": human_zones_ok,
                "scene_exists_valid": scene_exists_valid,
                "bcl_only_ok": bcl_only_ok,
                "godot_hits": godot_hits,
                "no_gratuitous_dto": no_gratuitous_dto,
            },
            f"docs/planning/b-route/bindings/{plan_doc.get('plan_id')}/2.json",
        ))

    return {
        "ok": len(diagnostics) == start_len,
        "command_ids": sorted(cmds_by_id),
        "state_ids": sorted(states_by_id),
        "single_state_owner": "RewardProductionStateOwner",
        "adapter_count": len(adapters),
        "control_binding_count": len(controls),
        "protected_human_zones": sorted(ui_slice.get("human_zones") or []),
        "scene_verified": scene_exists_valid,
        "bcl_only_verified": bcl_only_ok,
        "contract_file_count": contract_file_count,
        "zero_gratuitous_new_dtos": no_gratuitous_dto,
        "stage4_preserved_in_stage5": sem4_on_s5_ok,
    }


def _verify_ac3_stage4_production_boundary_and_bcl_reuse(_owner, root: Path, plan_doc: dict[str, Any] | None, b2_doc: dict[str, Any] | None, active_binding_doc: dict[str, Any] | None, ch4_receipt: dict[str, Any] | None, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)
    if not isinstance(plan_doc, dict) or not isinstance(b2_doc, dict) or not isinstance(active_binding_doc, dict):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.BUNDLE,
            "stage4_inputs",
            "valid plan, stage-4 binding, and active stage-5 binding",
            "missing",
            None,
        ))
        return {"ok": False}

    sem4: dict[str, _owner.Any] | None = None
    sem4_on_s5_ok = False
    try:
        sem4 = _owner.ch4_binding.extract_stage4_semantics(plan_doc, b2_doc)
        sem4_s5 = _owner.ch4_binding.extract_stage4_semantics(plan_doc, active_binding_doc)
        sem4_on_s5_ok = isinstance(sem4_s5, dict) and len(sem4_s5.get("commands") or []) >= 5
    except _owner.codec.CodecError as exc:
        diagnostics.append(exc.diagnostic.to_dict())
        return {"ok": False}

    cmds_by_id, states_by_id, adapters, bindings_list, scenes, ui_slice, _is_valid_cmd_entry, _is_valid_state_entry = _load_stage4_semantic_interfaces(
        _owner, sem4,
    )

    cmds_ok, states_ok, adapters_ok, controls, bindings_ok, human_zones_ok, scene_exists_valid = _verify_reward_domain_interfaces_and_scene(
        _owner, cmds_by_id, states_by_id, adapters, bindings_list, scenes, ui_slice, _is_valid_cmd_entry,
        _is_valid_state_entry, root,
    )

    # Verify BCL-only purity on Game.Core/Game.Core.csproj and Game.Core/Contracts/**/*.cs
    bcl_only_ok, godot_hits, contract_file_count, no_gratuitous_dto = _verify_bcl_and_existing_contract_files(
        _owner, root, ch4_receipt,
    )

    return _summarize_stage4_boundary(
        _owner, start_len, diagnostics, plan_doc, sem4_on_s5_ok, cmds_by_id, states_by_id, adapters,
        ui_slice, cmds_ok, states_ok, adapters_ok, controls, bindings_ok, human_zones_ok,
        scene_exists_valid, bcl_only_ok, godot_hits, contract_file_count, no_gratuitous_dto,
    )
