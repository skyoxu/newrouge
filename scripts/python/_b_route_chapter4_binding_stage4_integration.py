"""Chapter4 binding stage4 integration."""

from __future__ import annotations


def _refine_stage4_adapters(_owner, request, _add_obj, _validate_dual_state):
    for adp in request.get("adapters") or []:
        aid = adp["id"]
        _owner._require(
            adp.get("arbitrates_domain_rules") is not True,
            "thin C# adapter must not arbitrate domain rules",
            aid,
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=aid,
            return_stage="4",
        )
        _owner._require(
            adp.get("direct_state_mutation") is not True,
            "thin C# adapter must not directly mutate domain state",
            aid,
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=aid,
            return_stage="4",
        )
        _add_obj(
            _validate_dual_state(
                obj_id=aid,
                kind="adapter",
                item=adp,
                lifecycle_payload={
                    "kind": "adapter",
                    "dependencies": list(adp["dependencies"]),
                    "lifecycle": adp["lifecycle"],
                    "forbidden_arbitration": True,
                    "handoff": adp.get("handoff") or f"adapter:{aid}",
                },
            )
        )


def _refine_stage4_bindings_and_scene(_owner, request, _add_obj, _validate_dual_state):
    for bnd in request.get("bindings") or []:
        bid = bnd["id"]
        _owner._require(
            bool(bnd["control_to_target"]),
            "nonempty control_to_target mapping on binding object",
            bid,
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=bid,
            return_stage="4",
        )
        for c_entry in bnd["control_to_target"]:
            _owner._require(
                c_entry.get("direct_state_write") is not True,
                "control binding must not directly write domain state",
                c_entry,
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                entity_id=bid,
                return_stage="4",
            )
        _add_obj(
            _validate_dual_state(
                obj_id=bid,
                kind="binding",
                item=bnd,
                lifecycle_payload={
                    "kind": "binding",
                    "control_to_target": _owner.deepcopy(bnd["control_to_target"]),
                    "handoff": bnd.get("handoff") or f"binding:{bid}",
                },
            )
        )

    for sr in request.get("scenes_and_resources") or []:
        srid = sr["id"]
        sr_kind = sr["kind"]
        _add_obj(
            _validate_dual_state(
                obj_id=srid,
                kind=sr_kind,
                item=sr,
                lifecycle_payload={
                    "kind": sr_kind,
                    "scene_entry": list(sr.get("scene_entry") or []),
                    "scene_return": list(sr.get("scene_return") or []),
                    "handoff": sr.get("handoff") or f"{sr_kind}:{srid}",
                },
            )
        )


def _require_control_targets(
    _owner,
    root,
    request,
    virtual_files,
    active_cmd_ids,
    active_state_ids,
    declared_obj_ids,
    declared_ref_paths,
    declared_type_tokens,
):
    for bnd in request.get("bindings") or []:
        bid = bnd["id"]
        for c_entry in bnd["control_to_target"]:
            via_cmd = c_entry.get("via_command")
            if via_cmd is not None:
                _owner._require(
                    via_cmd in active_cmd_ids,
                    "ControlBindingEntry.via_command resolving to refined/active command ID",
                    {"binding_id": bid, "via_command": via_cmd},
                    _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                    entity_id=bid,
                    return_stage="4",
                )
            reads_st = c_entry.get("reads_state")
            if reads_st is not None:
                st_items = reads_st if isinstance(reads_st, list) else [reads_st]
                for st_ref in st_items:
                    _owner._require(
                        st_ref in active_state_ids,
                        "ControlBindingEntry.reads_state resolving to refined/active state ID",
                        {"binding_id": bid, "reads_state": st_ref},
                        _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                        entity_id=bid,
                        return_stage="4",
                    )
            t_res = c_entry.get("target_resource")
            if t_res is not None:
                res_ok = (
                    t_res in declared_obj_ids
                    or t_res in declared_ref_paths
                    or t_res in virtual_files
                    or (_owner._read_bytes(root, t_res, optional=True) is not None if "/" in t_res else False)
                )
                _owner._require(
                    res_ok,
                    "ControlBindingEntry.target_resource resolving to declared implementation_object or verified asset",
                    {"binding_id": bid, "target_resource": t_res},
                    _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                    entity_id=bid,
                    return_stage="4",
                )
            t_obj = c_entry.get("target_object")
            if t_obj is not None:
                t_obj_head = t_obj.split(".", 1)[0].split(":", 1)[0].strip()
                obj_ok = (
                    t_obj in declared_obj_ids
                    or t_obj in declared_ref_paths
                    or t_obj in declared_type_tokens
                    or t_obj_head in declared_obj_ids
                    or t_obj_head in declared_type_tokens
                    or t_obj in virtual_files
                    or (_owner._read_bytes(root, t_obj, optional=True) is not None if "/" in t_obj else False)
                )
                _owner._require(
                    obj_ok,
                    "ControlBindingEntry.target_object resolving to declared implementation_object or verified asset",
                    {"binding_id": bid, "target_object": t_obj},
                    _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                    entity_id=bid,
                    return_stage="4",
                )
