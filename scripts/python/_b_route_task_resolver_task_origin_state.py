"""Inputs and observed governance for one two-pass Task origin resolution."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class TaskOriginObservation:
    root: Path | str
    task_id: Any
    operation: str | None
    validated_tid: int | None = field(init=False)
    validated_op: str | None = field(init=False)
    result: Any = field(init=False)
    observations: Any = field(init=False)
    graph_bytes_holder: Any = field(init=False)
    policy_default_route: str | None = field(init=False)
    root_path: Path = field(init=False)
    docs: Any = field(init=False)
    task_join: Any = field(init=False)
    live_task_def_digest: str = field(init=False)
    graph: Any = field(init=False)
    unapplied_ops: Any = field(init=False)
    discovered: Any = field(init=False)
    managed_traces: Any = field(init=False)
    gov_raw: Any = field(init=False)
    global_b_traces: Any = field(init=False)
    task_b_traces: Any = field(init=False)
    task_na_labels: Any = field(init=False)
    has_any_b_trace: bool = field(init=False)
    policy_raw: bytes = field(init=False)
    catalog_raw: bytes = field(init=False)
    origins_raw: bytes = field(init=False)
    policy: Any = field(init=False)
    catalog: Any = field(init=False)
    origins: Any = field(init=False)
    origins_by_tid: Any = field(init=False)
    catalog_by_tid: Any = field(init=False)
    active_bindings_for_task: Any = field(init=False)
    origins_row: Any = field(init=False)
    catalog_row: Any = field(init=False)
    all_b_entries: bool = field(init=False)
