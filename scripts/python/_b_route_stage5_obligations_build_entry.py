"""Stage5 obligations build entry."""

from __future__ import annotations

from _b_route_stage5_obligations_binding_build_state import BindingBuildState
from pathlib import Path
from typing import Any
import _b_route_stage5_obligations_build_freeze_binding_publication as _build_freeze_binding_publication
import _b_route_stage5_obligations_build_load_published_inputs as _build_load_published_inputs
import _b_route_stage5_obligations_build_prepare_formal_binding as _build_prepare_formal_binding
import _b_route_stage5_obligations_build_validate_coverage_and_retirements as _build_validate_coverage_and_retirements
import _b_route_stage5_obligations_build_validate_impact_and_refs as _build_validate_impact_and_refs


def build(
    _owner, root: Path | str, request: dict[str, Any], *, allocations: dict[str, Any] | None,
    inventory_ops: list[dict[str, Any]] | None, read_operation_id: str | None,
    saved_public_sync: list[dict[str, Any]] | None, _held_scopes: set[str] | None,
) -> tuple[Stage5Snapshot, dict[str, Any], dict[str, Any]]:
    """Build and verify a complete Stage-5 obligations binding frozen operation."""
    root = Path(root).resolve()
    _owner.journal._operation_schema(request, "Request", schema_id=_owner.OPERATION_SCHEMA)
    operation_id = _owner._validate_file_id(request["operation_id"], "operation_id")
    plan_id = _owner._validate_file_id(request["plan_id"], "plan_id")
    scope_id = request["scope_id"]
    _owner.codec.validate_business_id(scope_id)

    _owner.op_scope._legacy_pending(root, None)
    snapshot = _owner.Stage5Snapshot(root)

    pre_sync_overrides: dict[str, bytes] | None = None
    if saved_public_sync:
        pre_sync_overrides = {}
        for entry in saved_public_sync:
            before_raw = _owner._decode_b64(entry["before_base64"])
            if before_raw is not None:
                pre_sync_overrides[entry["path"]] = before_raw

    state = BindingBuildState(
        root, request, operation_id, plan_id, scope_id, snapshot, pre_sync_overrides,
        saved_public_sync, inventory_ops, read_operation_id, allocations,
    )
    _build_load_published_inputs._load_stage5_published_inputs(_owner, state)
    _build_validate_impact_and_refs._validate_stage5_impact_and_refs(_owner, state)
    _build_validate_coverage_and_retirements._validate_stage5_coverage_and_retirements(_owner, state)
    _build_prepare_formal_binding._prepare_stage5_formal_binding(_owner, state)
    _build_freeze_binding_publication._freeze_stage5_binding_publication(_owner, state)
    semantics = _owner.extract_stage5_semantics(
        state.plan,
        state.stage5_binding,
        master_tasks=state.triplet["master"],
        manifests=state.bound_manifest_docs,
    )
    semantics["impact_mode"] = state.impact_mode
    semantics["task_input_set_digests"] = _owner.deepcopy(state.task_input_set_digests)
    semantics["dependency_summary"] = state.dependency_summary
    semantics["retirements_applied"] = state.public_retirements
    snapshot.verify()
    return snapshot, state.frozen, semantics
