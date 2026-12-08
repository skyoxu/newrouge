"""Chapter4 binding stage4 assembly."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_chapter4_binding_stage4_objects as _stage4_objects
import _b_route_chapter4_binding_stage4_parts as _stage4_parts
import _b_route_chapter4_binding_stage4_plan as _stage4_plan
import _b_route_chapter4_binding_stage4_ui as _stage4_ui


def _build_stage4_binding(
    _owner,
    *,
    root: Path,
    request: dict[str, Any],
    plan: dict[str, Any],
    plan_ref: dict[str, Any],
    prior_binding: dict[str, Any],
    catalog: dict[str, Any],
    binding_revision: int,
    virtual_files: dict[str, bytes],
    event_types_map: dict[str, str],
) -> tuple[dict[str, Any], bool]:
    """Validate all Stage-4 rules and construct formal newrouge.b-route-binding.v1 (stage='4')."""
    (plan_id, req_ids_in_plan, req_verif_by_id, cmd_defs, state_defs,
     flow_owners, catalog_cmd_owners, catalog_state_owners) = _stage4_plan._collect_stage4_definitions(_owner, plan, catalog)

    _stage4_plan._check_stage4_state_ownership(_owner, plan, plan_id, plan_ref, state_defs, catalog_state_owners)
    mapping_by_tid, conserved_task_ids, conserved_task_set = _stage4_plan._preserve_stage4_task_mappings(_owner,
        prior_binding, request, plan_id, plan_ref, req_ids_in_plan, req_verif_by_id,
    )
    ui_meta, chapter7_required, parts_map = _stage4_ui._build_stage4_ui_metadata(_owner,
        plan, prior_binding, request, plan_id, plan_ref,
    )
    impl_objects, command_ids_refined, state_ids_refined = _stage4_objects._collect_stage4_implementation(_owner,
        root, virtual_files, event_types_map, request, prior_binding, plan_ref, mapping_by_tid, conserved_task_ids, conserved_task_set, cmd_defs, state_defs,
    )
    all_cmd_ids_refined, all_state_ids_refined = _stage4_plan._check_stage4_definition_coverage(_owner,
        plan_id, plan_ref, cmd_defs, state_defs, impl_objects, command_ids_refined, state_ids_refined,
    )
    _stage4_objects._verify_stage4_control_wiring(_owner,
        root, request, virtual_files, impl_objects, all_cmd_ids_refined, all_state_ids_refined, catalog_cmd_owners, catalog_state_owners,
    )
    ordered_parts, applicable_part_kinds = _stage4_parts._tag_stage4_parts(_owner, parts_map, ui_meta)
    _stage4_parts._assign_stage4_task_parts(_owner,
        request, mapping_by_tid, conserved_task_ids, applicable_part_kinds, impl_objects, plan_id,
    )
    obligations_by_id = _stage4_parts._merge_stage4_obligations(_owner,
        prior_binding, request, req_ids_in_plan, plan_ref, flow_owners, conserved_task_set, conserved_task_ids, mapping_by_tid,
    )

    manifest_refs = _owner.deepcopy(prior_binding.get("manifest_refs", []))
    for mref in request.get("manifest_refs") or []:
        if mref not in manifest_refs:
            manifest_refs.append(_owner.deepcopy(mref))

    other_verif_refs = _owner.deepcopy(prior_binding.get("other_verification_refs", []))
    for oref in request.get("other_verification_refs") or []:
        if oref not in other_verif_refs:
            other_verif_refs.append(_owner.deepcopy(oref))

    stage4_binding = {
        "schema_version": "newrouge.b-route-binding.v1",
        "plan_id": plan_id,
        "binding_revision": binding_revision,
        "plan_ref": _owner.deepcopy(plan_ref),
        "stage": "4",
        "task_mappings": [mapping_by_tid[tid] for tid in conserved_task_ids],
        "parts": ordered_parts,
        "implementation_objects": impl_objects,
        "obligations": [obligations_by_id[k] for k in sorted(obligations_by_id)],
        "manifest_refs": manifest_refs,
        "other_verification_refs": other_verif_refs,
    }
    return stage4_binding, chapter7_required
