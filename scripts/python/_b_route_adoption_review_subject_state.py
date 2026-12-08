"""Frozen subject and ordered units for segmented adoption review."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class AdoptionSubjectUnits:
    subject: dict[str, Any]
    req: Any = field(init=False)
    mat: Any = field(init=False)
    align: Any = field(init=False)
    preview: Any = field(init=False)
    allocations: Any = field(init=False)
    prepared: Any = field(init=False)
    prep_inputs: Any = field(init=False)
    dep_files: Any = field(init=False)
    preview_auth_refs: Any = field(init=False)
    preview_auth_inline: bool = field(init=False)
    mat_auth_inline: bool = field(init=False)
    mat_lineage_inline: bool = field(init=False)
    alloc_inline: bool = field(init=False)
    scope_inline: bool = field(init=False)
    templates: Any = field(init=False)
    before_files: Any = field(init=False)
    targets_overview_rows: Any = field(init=False)
    targets_overview_inline: bool = field(init=False)
    prot: Any = field(init=False)
    protection_summary: Any = field(init=False)
    governance_state_summary: Any = field(init=False)
    nc: Any = field(init=False)
    adopted_req_projection: Any = field(init=False)
    adopted_req_summary_inline: bool = field(init=False)
    header: Any = field(init=False)
    all_obligations_set: set[str] = field(init=False)
    group_a: Any = field(init=False)
    group_b: Any = field(init=False)
    group_c: Any = field(init=False)
    group_d: Any = field(init=False)
    embedded_req_ids: set[str] = field(init=False)
    embedded_flow_ids: set[str] = field(init=False)
