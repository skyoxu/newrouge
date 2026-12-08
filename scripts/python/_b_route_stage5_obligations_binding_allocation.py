"""Stage5 obligations binding allocation."""

from __future__ import annotations


def _allocate_binding(
    _owner, allocations, formal_obligations, inventory_ops, new_task_mappings, operation_id, plan,
    plan_id, prior_binding, root, unique_manifest_refs, unique_other_refs,
):
    inv_ops = inventory_ops if inventory_ops is not None else _owner.journal.operation_inventory(root)
    max_rev = prior_binding["binding_revision"]
    bindings_dir = root / _owner.records.BASE / "bindings" / plan_id
    if bindings_dir.is_dir():
        for child in bindings_dir.iterdir():
            if child.is_file() and child.suffix == ".json" and child.stem.isdigit():
                max_rev = max(max_rev, int(child.stem))
    for op in inv_ops:
        if op["operation_id"] == operation_id:
            continue
        alloc = op.get("frozen", {}).get("allocations", {})
        if alloc.get("plan_id") == plan_id and type(alloc.get("binding_revision")) is int:
            max_rev = max(max_rev, alloc["binding_revision"])
    binding_revision = allocations["binding_revision"] if allocations is not None else (max_rev + 1)
    binding_path = _owner.records.BASE + f"bindings/{plan_id}/{binding_revision}.json"

    stage5_binding = {
        "schema_version": "newrouge.b-route-binding.v1",
        "plan_id": plan_id,
        "binding_revision": binding_revision,
        "plan_ref": _owner.deepcopy(prior_binding["plan_ref"]),
        "stage": "5",
        "task_mappings": new_task_mappings,
        "parts": _owner.deepcopy(prior_binding["parts"]),
        "implementation_objects": _owner.deepcopy(prior_binding["implementation_objects"]),
        "obligations": formal_obligations,
        "manifest_refs": unique_manifest_refs,
        "other_verification_refs": unique_other_refs,
    }
    stage5_binding_raw = _owner.projection.serialized(stage5_binding)
    b_checked = _owner.records.validate_record(stage5_binding_raw, path=binding_path)
    if not b_checked.ok:
        raise _owner.codec.CodecError(b_checked.diagnostic)
    # Confirm Stage-4 semantics remain cleanly parseable from Stage-5 binding.
    _owner.ch4_binding.extract_stage4_semantics(plan, stage5_binding)
    return binding_path, binding_revision, stage5_binding, stage5_binding_raw
