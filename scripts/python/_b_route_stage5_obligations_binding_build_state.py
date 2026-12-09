"""Inputs and intermediate results for one Stage-5 binding build."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class BindingBuildState:
    root: Path
    request: dict[str, Any]
    operation_id: str
    plan_id: str
    scope_id: str
    snapshot: Any
    pre_sync_overrides: dict[str, bytes] | None
    saved_public_sync: list[dict[str, Any]] | None
    inventory_ops: list[dict[str, Any]] | None
    read_operation_id: str | None
    allocations: dict[str, Any] | None

    catalog: dict[str, Any] = field(init=False)
    catalog_raw: bytes = field(init=False)
    origins: dict[str, Any] = field(init=False)
    origins_raw: bytes = field(init=False)
    plan: dict[str, Any] = field(init=False)
    plan_ref: dict[str, Any] = field(init=False)
    prior_binding: dict[str, Any] = field(init=False)
    prior_binding_ref: dict[str, Any] = field(init=False)
    triplet: dict[str, Any] = field(init=False)
    conserved_task_ids: list[int] = field(init=False)
    origins_by_tid: dict[int, dict[str, Any]] = field(init=False)
    mapped_req_ids: set[str] = field(init=False)
    plan_app_by_req: Any = field(init=False)
    plan_ev_refs: Any = field(init=False)
    plan_reqs_by_id: Any = field(init=False)
    plan_verif_by_req: Any = field(init=False)
    public_sync_path_set: set[str] = field(init=False)
    sync_entries: list[dict[str, Any]] = field(init=False)
    virtual_files: dict[str, bytes] = field(init=False)
    bound_manifest_refs: Any = field(init=False)
    bound_manifests: Any = field(init=False)
    cumulative_manifests: Any = field(init=False)
    impact: Any = field(init=False)
    all_manifests: Any = field(init=False)
    bound_manifest_docs: Any = field(init=False)
    bound_manifest_flows: Any = field(init=False)
    bound_manifest_tests: Any = field(init=False)
    bound_required_flow_ids: Any = field(init=False)
    is_flow_plan: bool = field(init=False)
    plan_disp_flows: set[str] = field(init=False)
    plan_flow_reqs: set[str] = field(init=False)
    plan_mapped_flows: set[str] = field(init=False)
    plan_route_flows: set[str] = field(init=False)
    reverse_impact_known: bool | None = field(init=False)
    touched_chains: set[str] = field(init=False)
    touched_paths: list[str] = field(init=False)
    unknown_reason: str = field(init=False)
    expanded_required_flows: set[str] = field(init=False)
    expanded_required_tests: set[str] = field(init=False)
    hit_flows: set[str] = field(init=False)
    hit_manifest_paths: set[str] = field(init=False)
    impact_mode: str = field(init=False)
    future_specs: Any = field(init=False)
    catalog_flow_ids: set[str] = field(init=False)
    conserved_set: set[int] = field(init=False)
    covered_flows_in_obls: set[str] = field(init=False)
    covered_reqs_in_obls: set[str] = field(init=False)
    covered_tests_in_obls: set[str] = field(init=False)
    obls_by_tid: Any = field(init=False)
    req_obligations: Any = field(init=False)
    seen_obl_ids: set[str] = field(init=False)
    tests_by_flow_in_obls: dict[str, set[str]] = field(init=False)
    other_verif_refs: Any = field(init=False)
    other_verif_seen: Any = field(init=False)
    plan_flow_to_manifest_flow: dict[str, str] = field(init=False)
    required_flows: set[str] = field(init=False)
    requires_mvg_manifest: bool = field(init=False)
    all_plan_and_mapped_rids: list[str] = field(init=False)
    dependency_summary: Any = field(init=False)
    _effective_obl_flows: Any = field(init=False)
    _has_retirement: Any = field(init=False)
    plan_req_set: set[str] = field(init=False)
    synthetic_future_by_id: Any = field(init=False)
    synthetic_future_formal_obls: Any = field(init=False)
    validated_retirements: Any = field(init=False)
    prior_obls_by_id: Any = field(init=False)
    public_retirements: Any = field(init=False)
    prior_obls_by_tid: Any = field(init=False)
    obl_reverify_info: Any = field(init=False)
    formal_obligations: Any = field(init=False)
    new_task_mappings: Any = field(init=False)
    unique_manifest_refs: Any = field(init=False)
    unique_other_refs: Any = field(init=False)
    binding_path: str = field(init=False)
    binding_revision: int = field(init=False)
    stage5_binding: Any = field(init=False)
    stage5_binding_raw: bytes = field(init=False)
    task_input_set_digests: dict[str, str] = field(init=False)
    targets: Any = field(init=False)
    updated_origins: Any = field(init=False)
    new_scope_ids: list[str] = field(init=False)
    old_scope_ids: list[str] = field(init=False)
    proposed_allocations: Any = field(init=False)
    scope_ids: list[str] = field(init=False)
    authority_refs: Any = field(init=False)
    bundle: Any = field(init=False)
    frozen: Any = field(init=False)
