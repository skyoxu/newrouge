"""One Task compilation request and its verified build inputs and projections."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class CompilationBuildState:
    root: Path
    request: dict[str, Any]
    allocations: dict[str, Any] | None
    inventory_ops: list[dict[str, Any]] | None
    operation_id: str = field(init=False)
    plan_id: str = field(init=False)
    scope_id: str = field(init=False)
    snapshot: Any = field(init=False)
    preview_ref: dict[str, Any] = field(init=False)
    preview_doc: dict[str, Any] = field(init=False)
    protection_ref: dict[str, Any] | None = field(init=False)
    manifest_ref: dict[str, Any] | None = field(init=False)
    change_intents_ref: dict[str, Any] | None = field(init=False)
    read_op: str | None = field(init=False)
    catalog_scope_id: str = field(init=False)
    catalog_raw: bytes = field(init=False)
    catalog: dict[str, Any] = field(init=False)
    origins_raw: bytes = field(init=False)
    current_origins: dict[str, Any] = field(init=False)
    plan_ref: dict[str, Any] = field(init=False)
    affected_existing_heads: list[dict[str, Any]] = field(init=False)
    plan: dict[str, Any] = field(init=False)
    existing_binding: dict[str, Any] | None = field(init=False)
    triplet: dict[str, Any] = field(init=False)
    binding_revision: int = field(init=False)
    affected_tids: set[int] = field(init=False)
    proposed_allocations: dict[str, Any] = field(init=False)
    targets: list[dict[str, Any]] = field(init=False)
    triplet_before_proj: dict[str, str] = field(init=False)
    triplet_after_proj: dict[str, str] = field(init=False)
    old_scope_ids: list[str] = field(init=False)
    new_scope_ids: list[str] = field(init=False)
    scope_ids: list[str] = field(init=False)
    authority_refs: list[dict[str, Any]] = field(init=False)
    bundle: Any = field(init=False)
    frozen: dict[str, Any] = field(init=False)
    allocated_tasks: dict[str, dict[str, Any]] = field(init=False)
    next_tid_base: int = field(init=False)
    compiled_binding: dict[str, Any] = field(init=False)
    binding_path: str = field(init=False)
    compiled_origins: dict[str, Any] = field(init=False)
    compiled_master: dict[str, Any] = field(init=False)
    compiled_back: list[dict[str, Any]] = field(init=False)
    compiled_gameplay: list[dict[str, Any]] = field(init=False)
