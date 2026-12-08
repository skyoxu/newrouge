"""Observed plan membership and definition closure for one B-route Task."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ApplicableTaskClosure:
    observations: Any
    catalog: dict[str, Any]
    origins: dict[str, Any]
    task_id: int
    origins_row: dict[str, Any]
    catalog_row: dict[str, Any]
    active_bindings: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]]
    task_na_labels: list[str]
    unapplied_ops: list[tuple[dict[str, Any], set[str], set[str]]]
    origin_plans: dict[str, dict[str, Any]] = field(init=False)
    origin_bindings: dict[str, dict[str, Any]] = field(init=False)
    sorted_plan_refs: list[dict[str, Any]] = field(init=False)
    sorted_binding_refs: list[dict[str, Any]] = field(init=False)
    sorted_source_refs: list[dict[str, Any]] = field(init=False)
    owners_map: dict[tuple[str, str], dict[str, Any]] = field(init=False)
    loaded_plans: dict[str, dict[str, Any]] = field(init=False)
    dispositions: list[dict[str, Any]] = field(init=False)
    applicable_flow_ids: set[str] = field(init=False)
    applicable_req_ids: set[str] = field(init=False)
    seen_obligations: dict[tuple[str, int, str], dict[str, Any]] = field(init=False)
    seen_impl_objects: dict[tuple[str, int, str], dict[str, Any]] = field(init=False)
    task_binding_entries: list[Any] = field(init=False)
    dispositions_by_kind: dict[str, int] = field(init=False)
    seen_dispositions: set[tuple[str, int, str]] = field(init=False)
    plan_indexes: dict[str, dict[str, Any]] = field(init=False)
    pending_uses: list[dict[str, Any]] = field(init=False)
    resolved_def_map: dict[tuple[str, str], dict[str, Any]] = field(init=False)
    sorted_resolved_definitions: list[dict[str, Any]] = field(init=False)
    sorted_dispositions: list[dict[str, Any]] = field(init=False)
    applicable_flow_closure: list[str] = field(init=False)
    applicable_command_ids: list[str] = field(init=False)
    applicable_state_ids: list[str] = field(init=False)
    applicable_plan_ids: list[str] = field(init=False)
    owning_scope_ids: set[str] = field(init=False)
    task_business_scopes: set[str] = field(init=False)
    non_overlapping_ops: Any = field(init=False)
