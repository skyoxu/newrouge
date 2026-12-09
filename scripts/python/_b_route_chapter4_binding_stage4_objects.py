"""Chapter4 binding stage4 objects."""

from __future__ import annotations

from typing import Any
import _b_route_chapter4_binding_stage4_assets as _stage4_assets
import _b_route_chapter4_binding_stage4_domain as _stage4_domain
import _b_route_chapter4_binding_stage4_integration as _stage4_integration


def _collect_stage4_implementation(
    _owner,
    root,
    virtual_files,
    event_types_map,
    request,
    prior_binding,
    plan_ref,
    mapping_by_tid,
    conserved_task_ids,
    conserved_task_set,
    cmd_defs,
    state_defs,
):
    impl_objects: list[dict[str, Any]] = []
    seen_obj_ids: set[str] = set()
    state_single_owners: dict[str, str] = {}
    command_ids_refined: set[str] = set()
    state_ids_refined: set[str] = set()

    def _add_obj(obj: dict[str, Any]) -> None:
        _owner._require(
            obj["id"] not in seen_obj_ids,
            "unique implementation_objects id",
            obj["id"],
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=obj["id"],
            return_stage="4",
        )
        seen_obj_ids.add(obj["id"])
        impl_objects.append(obj)
    def _validate_dual_state(*, obj_id, kind, item, lifecycle_payload):
        return _stage4_assets._build_stage4_object(_owner,
            root=root, virtual_files=virtual_files, event_types_map=event_types_map,
            conserved_task_ids=conserved_task_ids, conserved_task_set=conserved_task_set,
            obj_id=obj_id, kind=kind, item=item, lifecycle_payload=lifecycle_payload,
        )

    _stage4_domain._refine_stage4_commands(_owner,
        request, cmd_defs, plan_ref, mapping_by_tid, command_ids_refined, _add_obj, _validate_dual_state,
    )
    _stage4_domain._refine_stage4_states(_owner,
        request, state_defs, plan_ref, state_single_owners, state_ids_refined, _add_obj, _validate_dual_state,
    )
    _stage4_integration._refine_stage4_adapters(_owner, request, _add_obj, _validate_dual_state)
    _stage4_integration._refine_stage4_bindings_and_scene(_owner, request, _add_obj, _validate_dual_state)

    # Retain any prior implementation objects not superseded by id (preserving cumulative obligations).
    # Drop superseded 3C command:/state: placeholders once Stage-4 refines the canonical id.
    for prior_obj in prior_binding.get("implementation_objects", []):
        pid = prior_obj["id"]
        if pid in seen_obj_ids:
            continue
        if prior_obj.get("lifecycle") == "planned_for_chapter4_refinement":
            if pid.startswith("command:") and pid[len("command:"):] in command_ids_refined:
                continue
            if pid.startswith("state:") and pid[len("state:"):] in state_ids_refined:
                continue
        impl_objects.append(_owner.deepcopy(prior_obj))
        seen_obj_ids.add(pid)
    impl_objects.sort(key=lambda item: item["id"])
    return impl_objects, command_ids_refined, state_ids_refined


def _verify_stage4_control_wiring(
    _owner,
    root,
    request,
    virtual_files,
    impl_objects,
    all_cmd_ids_refined,
    all_state_ids_refined,
    catalog_cmd_owners,
    catalog_state_owners,
):
    active_cmd_ids = all_cmd_ids_refined | set(catalog_cmd_owners)
    active_state_ids = all_state_ids_refined | set(catalog_state_owners)
    declared_obj_ids = {obj["id"] for obj in impl_objects}
    declared_ref_paths = {
        frow["path"]
        for obj in impl_objects
        if obj.get("target_ref")
        for frow in obj["target_ref"]["files"]
    }
    declared_type_tokens: set[str] = set()
    for obj in impl_objects:
        etype = str(obj.get("expected_type") or "").strip()
        if etype:
            declared_type_tokens.add(etype)
            base_t = etype.split("<", 1)[0].strip()
            declared_type_tokens.add(base_t)
            t_parts = [p for p in _owner.re.split(r"[.:/]", base_t) if p]
            if t_parts:
                declared_type_tokens.add(t_parts[-1])
    _stage4_integration._require_control_targets(_owner,
        root, request, virtual_files, active_cmd_ids, active_state_ids, declared_obj_ids, declared_ref_paths, declared_type_tokens,
    )
