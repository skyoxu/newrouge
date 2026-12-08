"""Inputs, inventory, and observations for one governed repair delta review."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class RepairDeltaEvaluation:
    root_path: Path
    tid: int
    delta_intents: dict[str, Any]
    gate_res: dict[str, Any] | None
    obligations: dict[str, Any] | None
    entity_id: str
    diagnostics: list[dict[str, Any]]
    triplet_info: Any = field(init=False)
    master_by_id: Any = field(init=False)
    known_flows: set[str] = field(init=False)
    existing_tasks_index: Any = field(init=False)
    binding_task_map: Any = field(init=False)
    all_binding_paths: list[str] = field(init=False)
    all_existing_reqs: set[str] = field(init=False)
    deltas: Any = field(init=False)
    synonymous_duplicates: Any = field(init=False)
    accepted_deltas: Any = field(init=False)
    affected_task_ids: set[int] = field(init=False)
    affected_flow_ids: set[str] = field(init=False)
    requires_reverification: bool = field(init=False)
    invalidated_tasks: set[int] = field(init=False)
