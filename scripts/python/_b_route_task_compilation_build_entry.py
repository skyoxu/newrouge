"""Task compilation build entry."""

from __future__ import annotations

from _b_route_task_compilation_build_state import CompilationBuildState
from pathlib import Path
from typing import Any
import _b_route_task_compilation_build_frozen_receipt as _build_frozen_receipt
import _b_route_task_compilation_build_governance as _build_governance
import _b_route_task_compilation_build_materialization as _build_materialization
import _b_route_task_compilation_build_preview_evidence as _build_preview_evidence
import _b_route_task_compilation_build_targets as _build_targets


def build(
    _owner, root: Path, request: dict[str, Any], *, allocations: dict[str, Any] | None,
    inventory_ops: list[dict[str, Any]] | None,
) -> tuple[CompilationSnapshot, dict[str, Any]]:
    """Revalidate 3A/3B/3.1/protection/manifest and deterministically build the frozen operation."""
    state = CompilationBuildState(root, request, allocations, inventory_ops)
    _build_preview_evidence._open_compilation_snapshot(_owner, state)
    _build_preview_evidence._read_bound_compilation_preview(_owner, state)
    _build_governance._read_committed_compilation_catalog(_owner, state)
    _build_governance._read_affected_compilation_heads(_owner, state)
    _build_preview_evidence._verify_live_compilation_preview(_owner, state)
    _build_materialization._allocate_compilation_binding_and_tasks(_owner, state)
    _build_materialization._compile_governed_task_documents(_owner, state)
    _build_materialization._verify_compiled_task_definitions(_owner, state)
    _build_targets._project_compilation_targets(_owner, state)
    _build_targets._verify_published_compilation_scope(_owner, state)
    _build_frozen_receipt._freeze_compiled_task_operation(_owner, state)
    _build_frozen_receipt._verify_proposed_compilation_receipt(_owner, state)
    state.snapshot.verify()
    return state.snapshot, state.frozen
