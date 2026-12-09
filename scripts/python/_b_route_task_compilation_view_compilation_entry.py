"""Task compilation view compilation entry."""

from __future__ import annotations

from typing import Any
import _b_route_task_compilation_master_task_compilation as _master_task_compilation
import _b_route_task_compilation_view_compilation as _view_compilation


def _compile_views_and_master(
    _owner, *, triplet: dict[str, Any], view_deltas: dict[str, list[dict[str, Any]]],
    allocated: dict[str, dict[str, Any]], plan_id: str, plan_ref: dict[str, Any],
    binding_path: str,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Compile back/gameplay views via compile_task_triplet and master via build_taskmaster_tasks."""
    updated_views, touched_tids = _view_compilation._compile_business_task_views(_owner,
        triplet, view_deltas, allocated, plan_id, plan_ref, binding_path,
    )

    # Build updated master tasks.json reusing build_taskmaster_tasks helpers.
    master_doc = _master_task_compilation._compile_master_tasks(_owner, triplet, updated_views, touched_tids, allocated)

    # Recompute conservative semantic_review_tier for all touched tasks so view rows match validate_semantic_review_tier.py.
    _master_task_compilation._refresh_compiled_review_tiers(_owner, master_doc, updated_views, touched_tids)

    # Validate strict join on compiled triplet.
    compiled_join = _owner.records.TaskJoinContext(
        master=master_doc, back=updated_views["back"], gameplay=updated_views["gameplay"]
    )
    compiled_master, compiled_views = compiled_join.indexes()
    mapped = set(compiled_views["back"].values()) | set(compiled_views["gameplay"].values())
    _owner._require(
        set(compiled_master) == mapped,
        "every compiled master Task mapped by at least one business view",
        sorted(set(compiled_master) - mapped),
        _owner.codec.ReasonCode.MAPPING_MISMATCH,
    )
    return master_doc, updated_views["back"], updated_views["gameplay"]
