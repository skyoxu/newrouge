"""Task preview preview roles."""

from __future__ import annotations

from typing import Any


def _infer_roles(
    _owner, *, flow_ids: set[str] | list[str], requirement_ids: set[str] | list[str],
    part_kinds: set[str] | list[str], ver_by_id: dict[str, dict[str, Any]],
    impl_def_req_ids: set[str],
) -> list[str]:
    """Classify as integration_only_owner ONLY when a task has no implementation responsibilities."""
    has_impl_parts = bool(set(part_kinds) & set(_owner.PART_KINDS))
    has_flows = bool(flow_ids)
    has_flow_reqs = any(
        ver_by_id.get(rid, {}).get("disposition") == "flow" for rid in requirement_ids
    )
    has_impl_defs = bool(set(requirement_ids) & impl_def_req_ids)
    if has_impl_parts or has_flows or has_flow_reqs or has_impl_defs:
        return ["producer"]
    return ["integration_only_owner"]
