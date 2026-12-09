"""Task preview preview binding."""

from __future__ import annotations

from typing import Any
import _b_route_task_preview_preview_binding_mappings as _preview_binding_mappings
import _b_route_task_preview_preview_binding_objects as _preview_binding_objects
import _b_route_task_preview_preview_binding_schema as _preview_binding_schema
import _b_route_task_preview_preview_origins as _preview_origins


def _build_binding_and_origins_preview(
    _owner, *, plan: dict[str, Any], plan_ref: dict[str, Any], origins: dict[str, Any],
    existing_binding: dict[str, Any] | None, manifest_info: dict[str, Any] | None,
    all_deltas: list[dict[str, Any]], removed_existing_tids: set[int],
    obligations: list[dict[str, Any]], other_verification_refs: list[dict[str, Any]],
    parts: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    plan_id = plan["plan_id"]
    binding_revision = (existing_binding["binding_revision"] + 1) if existing_binding else 1

    existing_map, candidate_map = _preview_binding_mappings._aggregate_preview_task_mappings(_owner, all_deltas)
    task_mappings = _preview_binding_mappings._order_preview_task_mappings(_owner, parts, existing_map, candidate_map)

    # Build implementation_objects strictly from declared plan commands/states or existing binding.
    # NEVER fabricate runtime/business APIs for integration_only_owner roles, and exclude unmapped/retired task_ids!
    existing_impl_by_id = {
        row["id"]: _owner.copy.deepcopy(row)
        for row in (existing_binding.get("implementation_objects", []) if existing_binding else [])
    }
    mapped_existing_tids = set(existing_map)
    impl_objects, seen_impl_ids = _preview_binding_objects._materialize_declared_preview_objects(_owner,
        plan, task_mappings, existing_impl_by_id, mapped_existing_tids,
    )

    # Retain any existing binding implementation_objects whose responsible tasks remain mapped.
    _preview_binding_objects._retain_mapped_implementation_objects(_owner,
        mapped_existing_tids, impl_objects, seen_impl_ids, existing_impl_by_id,
    )
    binding_preview = _preview_binding_schema._build_preview_binding_document(_owner,
        existing_binding, manifest_info, other_verification_refs, plan_id, binding_revision,
        plan_ref, task_mappings, parts, impl_objects, obligations,
    )
    binding_path, has_pending_candidates, schema_compat = _preview_binding_schema._verify_preview_binding_schema(_owner,
        plan_id, binding_revision, plan_ref, task_mappings, binding_preview,
    )
    origins_preview = _preview_origins._project_preview_task_origins(_owner,
        binding_path, plan_id, binding_revision, binding_preview, plan, origins, removed_existing_tids,
        mapped_existing_tids, plan_ref, existing_map, candidate_map, has_pending_candidates, schema_compat,
    )

    return binding_preview, origins_preview, schema_compat
