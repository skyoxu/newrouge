"""Task resolver applicable entry."""

from __future__ import annotations

from _b_route_task_resolver_applicable_state import ApplicableTaskClosure
from typing import Any
import _b_route_task_resolver_applicable_binding_inventory as _applicable_binding_inventory
import _b_route_task_resolver_applicable_definition_closure as _applicable_definition_closure
import _b_route_task_resolver_applicable_membership as _applicable_membership
import _b_route_task_resolver_applicable_result as _applicable_result


def _resolve_b_applicable_set(
    _owner, *, observations: preflight.Observations, catalog: dict[str, Any],
    origins: dict[str, Any], task_id: int, origins_row: dict[str, Any],
    catalog_row: dict[str, Any],
    active_bindings: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]],
    task_na_labels: list[str], unapplied_ops: list[tuple[dict[str, Any], set[str], set[str]]],
) -> dict[str, Any]:
    state = ApplicableTaskClosure(
        observations, catalog, origins, task_id, origins_row, catalog_row,
        active_bindings, task_na_labels, unapplied_ops,
    )
    _applicable_membership._verify_applicable_task_membership(_owner, state)
    _applicable_membership._index_applicable_plan_owners(_owner, state)
    _applicable_binding_inventory._gather_applicable_binding_entries(_owner, state)
    _applicable_definition_closure._seed_applicable_definition_closure(_owner, state)
    _applicable_definition_closure._resolve_applicable_definition_closure(_owner, state)
    _applicable_result._check_applicable_operation_scopes(_owner, state)
    return _applicable_result._build_applicable_task_result(_owner, state)
