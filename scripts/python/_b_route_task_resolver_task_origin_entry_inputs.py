"""Task resolver task origin entry inputs."""

from __future__ import annotations

from pathlib import Path


def _validate_task_origin_inputs(_owner, state):
    state.root_path = _owner._validate_root(Path(state.root))
    state.validated_tid = _owner.codec.validate_task_id(state.task_id)
    state.validated_op = _owner._validate_operation(state.operation)
    state.result = _owner._base_result(state.validated_tid, state.validated_op)
    state.observations = _owner.preflight.Observations(state.root_path)
    try:
        _pol_early_raw = _owner.codec.read_reference_bytes(state.root_path, _owner.POLICY_PATH)
        _pol_early = _owner.codec.strict_json_loads(_pol_early_raw)
        if isinstance(_pol_early, dict) and isinstance(_pol_early.get("switch_boundary"), dict):
            _dr_early = _pol_early["switch_boundary"].get("default_route")
            if _dr_early in ("A", "B"):
                state.policy_default_route = _dr_early
    except (_owner.codec.CodecError, OSError):
        pass


def _observe_taskmaster_origin_triplet(_owner, state):
    import _b_route_fast_cache as fast_cache
    triplet_raw = {name: state.observations.read(rel) for name, rel in _owner.TRIPLET.items()}
    state.docs, master_tasks, _views, state.task_join = fast_cache.cached_triplet_join(
        triplet_raw["master"], triplet_raw["back"], triplet_raw["gameplay"], readonly=True
    )

    if state.validated_tid not in master_tasks:
        _owner._fail(
            _owner.codec.ReasonCode.UNKNOWN_ENTITY,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.validated_tid),
            expected="existing master Task ID",
            actual=state.validated_tid,
            resume_ref=_owner.TRIPLET["master"],
        )
    master_row = master_tasks[state.validated_tid]
    back_rows = [row for row in state.docs["back"] if row["taskmaster_id"] == state.validated_tid]
    gameplay_rows = [row for row in state.docs["gameplay"] if row["taskmaster_id"] == state.validated_tid]
    if not back_rows and not gameplay_rows:
        _owner._fail(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.validated_tid),
            expected="at least one business view row mapped to master Task",
            actual=state.validated_tid,
            resume_ref=_owner.TRIPLET["master"],
        )

    _owner.protection._task_state(master_row, master=True)
    for row in (*back_rows, *gameplay_rows):
        _owner.protection._task_state(row, master=False)
    live_task_def = {
        "master": _owner.protection.task_definition_projection(master_row),
        "back": [_owner.protection.task_definition_projection(row) for row in back_rows],
        "gameplay": [_owner.protection.task_definition_projection(row) for row in gameplay_rows],
    }
    state.live_task_def_digest = _owner.codec.canonical_digest(live_task_def)
    state.result["task_definition_digest"] = state.live_task_def_digest
    state.result["task_view_refs"] = sorted(
        [
            *({"view": "back", "business_id": r["id"]} for r in back_rows),
            *({"view": "gameplay", "business_id": r["id"]} for r in gameplay_rows),
        ],
        key=lambda item: (item["view"], item["business_id"]),
    )
