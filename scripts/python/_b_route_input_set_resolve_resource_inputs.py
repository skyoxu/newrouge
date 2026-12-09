"""Input set resolve resource inputs."""

from __future__ import annotations

from typing import Any
import _b_route_input_set_frozen_legacy_inputs as _frozen_legacy_inputs
import _b_route_input_set_governed_input_scopes as _governed_input_scopes
import _b_route_input_set_project_task_inputs as _project_task_inputs
import _b_route_input_set_resolved_input_summary as _resolved_input_summary


def _observe_resolved_input_resources(
    _owner,
    root_path,
    observations,
    task_id,
    entity_id,
    origin,
    candidate_binding,
    candidate_overlay,
    result,
    unapplied_ops,
):
    triplet_raw, master_tasks, views, task_join, back_by_tid, gameplay_by_tid = _project_task_inputs._read_task_definition_views(_owner,
        observations,
    )
    direct_deps, transitive_deps, master_row = _project_task_inputs._observe_task_dependency_eligibility(_owner,
        task_id, master_tasks, back_by_tid, gameplay_by_tid, views, result,
    )
    items: dict[tuple[str, str], dict[str, Any]] = {}
    sealed_log_paths: set[str] = set()
    extra_adr_refs: list[str] = []
    extra_overlay_refs: list[str] = []
    extra_contract_refs: list[str] = []
    scope_ids_set: set[str] = set()
    owning_scope_ids: set[str] = set()
    _project_task_inputs._record_task_input_projections(_owner,
        task_id, master_tasks, back_by_tid, gameplay_by_tid, triplet_raw, direct_deps, transitive_deps, items,
    )
    route = origin["route"]
    if route != "B" and candidate_binding is not None:
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected="candidate_binding only permitted for route='B' Tasks",
            actual={"route": route, "candidate_binding": candidate_binding},
            resume_ref=candidate_binding,
        )
    if route == "B":
        owning_scope_ids = _governed_input_scopes._observe_governed_b_inputs(_owner,
            root_path, observations, task_id, entity_id, origin, candidate_binding, candidate_overlay,
            result, master_tasks, back_by_tid, gameplay_by_tid, task_join, transitive_deps,
            items, sealed_log_paths, scope_ids_set, extra_adr_refs, extra_overlay_refs, extra_contract_refs,
        )
    elif route == "A":
        _frozen_legacy_inputs._observe_frozen_a_inputs(_owner,
            root_path, task_id, observations, items, sealed_log_paths, entity_id, scope_ids_set, transitive_deps,
        )
    else:
        _frozen_legacy_inputs._observe_not_enabled_a_inputs(_owner, observations, items, scope_ids_set, task_id, transitive_deps)
    # Verify unapplied pending operations against the FULL computed business_scopes
    # (including transitive_deps, flow_peer_task_ids, and any candidate-discovered scopes).
    _owner.resolver._check_unapplied_overlap(
        unapplied_ops,
        task_business_scopes=scope_ids_set,
        owning_scope_ids=owning_scope_ids,
    )
    _resolved_input_summary._finish_valid_input_set(_owner,
        root_path, observations, result, task_id, route, master_tasks, master_row, back_by_tid, gameplay_by_tid,
        transitive_deps, extra_adr_refs, extra_overlay_refs, extra_contract_refs, items, entity_id,
        scope_ids_set, sealed_log_paths,
    )
