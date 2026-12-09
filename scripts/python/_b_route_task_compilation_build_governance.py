"""Task compilation build governance."""

from __future__ import annotations

from _b_route_task_compilation_build_state import CompilationBuildState
from typing import Any


def _read_committed_compilation_catalog(_owner, state: CompilationBuildState) -> None:
    state.read_op = state.operation_id if state.allocations is not None else None
    state.catalog_scope_id = _owner.task_preview._resolve_catalog_scope_id(state.root, plan_id=state.plan_id, scope_id=state.scope_id)
    with _owner.commit.read_operation_context(state.read_op):
        committed = _owner.commit.read_committed(state.root, scope_ids=[state.catalog_scope_id], operation_id=state.read_op)
    _owner._require(
        committed.get("status") == "committed" and committed.get("formal_adoption") is True,
        "committed 3B formal adoption",
        committed.get("status"),
        _owner.codec.ReasonCode.UNPUBLISHED,
        resume_ref=_owner.records.CATALOG_PATH,
    )
    state.catalog_raw = state.snapshot.read(_owner.records.CATALOG_PATH)
    _owner._require(
        _owner.codec.raw_digest(state.catalog_raw) == committed["catalog_raw_digest"],
        committed["catalog_raw_digest"],
        _owner.codec.raw_digest(state.catalog_raw),
        _owner.codec.ReasonCode.INPUT_STALE,
        resume_ref=_owner.records.CATALOG_PATH,
    )
    state.catalog = _owner.codec.strict_json_loads(state.catalog_raw)
    policy_raw = state.snapshot.read(state.catalog["policy_ref"]["path"])
    _owner._require(policy_raw is not None, "committed policy record", state.catalog["policy_ref"]["path"])
    state.origins_raw = _owner._read_bytes(state.root, state.catalog["origins_ref"]["path"])
    state.current_origins = _owner.codec.strict_json_loads(state.origins_raw)


def _read_affected_compilation_heads(_owner, state: CompilationBuildState) -> None:
    state.plan_ref = None
    existing_binding_ref = None
    state.affected_existing_heads: list[dict[str, Any]] = []
    for head in state.catalog["scope_heads"]:
        head_has_plan = False
        for ref in head["plan_refs"]:
            if ref["entity_id"] == state.plan_id:
                state.plan_ref = _owner.deepcopy(ref)
                head_has_plan = True
        for ref in head["binding_refs"]:
            if ref["entity_id"] == state.plan_id:
                existing_binding_ref = _owner.deepcopy(ref)
                head_has_plan = True
        if head_has_plan or head["scope_id"] == state.scope_id:
            state.affected_existing_heads.append(head)
    _owner._require(
        state.plan_ref is not None,
        f"published 3B plan {state.plan_id} in catalog",
        state.plan_id,
        _owner.codec.ReasonCode.UNPUBLISHED,
        resume_ref=_owner.records.CATALOG_PATH,
    )
    plan_raw = state.snapshot.read(state.plan_ref["path"])
    state.plan = _owner.codec.strict_json_loads(plan_raw)
    _owner._collect_plan_authority_files(state.snapshot, state.plan)

    state.existing_binding = None
    if existing_binding_ref is not None:
        state.existing_binding = _owner.codec.strict_json_loads(state.snapshot.read(existing_binding_ref["path"]))

    # Pin prior receipts for affected existing heads so receipt lineage is anchored.
    for head in state.affected_existing_heads:
        state.snapshot.read(head["receipt_ref"]["path"])
