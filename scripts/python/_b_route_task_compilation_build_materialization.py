"""Task compilation build materialization."""

from __future__ import annotations

from _b_route_task_compilation_build_state import CompilationBuildState


def _allocate_compilation_binding_and_tasks(_owner, state: CompilationBuildState) -> None:
    state.triplet = _owner._load_triplet(state.snapshot)

    # 6. Compute binding revision & permanent Task IDs (reusing frozen allocations when provided).
    inv = state.inventory_ops if state.inventory_ops is not None else _owner.journal.operation_inventory(state.root)
    existing_binding_revs = [state.existing_binding["binding_revision"]] if state.existing_binding is not None else [0]
    for op in inv:
        if op["operation_id"] == state.operation_id:
            continue
        claim = op["frozen"]["allocations"]
        if claim.get("plan_id") == state.plan_id and claim.get("binding_revision") is not None:
            existing_binding_revs.append(claim["binding_revision"])
    state.binding_revision = (
        state.allocations["binding_revision"]
        if state.allocations is not None
        else max(existing_binding_revs) + 1
    )
    _owner._require(
        state.binding_revision > (state.existing_binding["binding_revision"] if state.existing_binding is not None else 0),
        "strictly monotonic binding revision",
        state.binding_revision,
        _owner.codec.ReasonCode.REVISION_MISMATCH,
    )

    state.allocated_tasks, state.next_tid_base = _owner._allocate_permanent_ids(
        triplet=state.triplet,
        view_deltas=state.preview_doc["view_deltas"],
        inventory_ops=inv,
        operation_id=state.operation_id,
        existing_allocations=state.allocations,
    )


def _compile_governed_task_documents(_owner, state: CompilationBuildState) -> None:
    state.compiled_binding, state.binding_path, _binding_ref, state.compiled_origins = _owner._compile_binding_and_origins(
        preview_doc=state.preview_doc,
        allocated=state.allocated_tasks,
        current_origins=state.current_origins,
        plan_id=state.plan_id,
        plan_ref=state.plan_ref,
        binding_revision=state.binding_revision,
    )
    _owner._collect_plan_authority_files(state.snapshot, state.compiled_binding)
    _owner._collect_plan_authority_files(state.snapshot, state.compiled_origins)

    state.compiled_master, state.compiled_back, state.compiled_gameplay = _owner._compile_views_and_master(
        triplet=state.triplet,
        view_deltas=state.preview_doc["view_deltas"],
        allocated=state.allocated_tasks,
        plan_id=state.plan_id,
        plan_ref=state.plan_ref,
        binding_path=state.binding_path,
    )


def _verify_compiled_task_definitions(_owner, state: CompilationBuildState) -> None:
    state.affected_tids: set[int] = {row["task_id"] for row in state.compiled_binding["task_mappings"]}
    if state.existing_binding is not None:
        state.affected_tids.update(row["task_id"] for row in state.existing_binding["task_mappings"])
    for view_name in ("back", "gameplay"):
        for delta in state.preview_doc["view_deltas"].get(view_name, []):
            if delta.get("task_id") is not None:
                state.affected_tids.add(delta["task_id"])
            lineage = delta.get("lineage")
            if isinstance(lineage, dict):
                src_tid = lineage.get("source_task_id")
                if type(src_tid) is int:
                    state.affected_tids.add(src_tid)
                for src_item in lineage.get("source_task_ids", []) or []:
                    if type(src_item) is int:
                        state.affected_tids.add(src_item)

    compiled_master_by_id = {row["id"]: row for row in state.compiled_master["master"]["tasks"]}
    task_definitions: dict[str, str] = {}
    for tid in sorted(state.affected_tids):
        if tid in state.triplet["master"]:
            defn = {
                "master": _owner.protection.task_definition_projection(state.triplet["master"][tid]),
                "back": [
                    _owner.protection.task_definition_projection(row)
                    for row in state.triplet["docs"]["back"]
                    if row["taskmaster_id"] == tid
                ],
                "gameplay": [
                    _owner.protection.task_definition_projection(row)
                    for row in state.triplet["docs"]["gameplay"]
                    if row["taskmaster_id"] == tid
                ],
            }
        else:
            defn = {
                "master": _owner.protection.task_definition_projection(compiled_master_by_id[tid]),
                "back": [
                    _owner.protection.task_definition_projection(row)
                    for row in state.compiled_back
                    if row["taskmaster_id"] == tid
                ],
                "gameplay": [
                    _owner.protection.task_definition_projection(row)
                    for row in state.compiled_gameplay
                    if row["taskmaster_id"] == tid
                ],
            }
        task_definitions[str(tid)] = _owner.codec.canonical_digest(defn)

    state.proposed_allocations = {
        "plan_id": state.plan_id,
        "plan_revision": state.plan["revision"],
        "binding_revision": state.binding_revision,
        "origins_revision": state.compiled_origins["revision"],
        "next_taskmaster_id_base": state.next_tid_base,
        "task_ids": state.allocated_tasks,
        "task_definitions": task_definitions,
    }
    _owner._require(
        state.allocations is None or state.allocations == state.proposed_allocations,
        "unchanged frozen task_compilation allocations",
        state.proposed_allocations,
        _owner.codec.ReasonCode.INPUT_STALE,
    )
