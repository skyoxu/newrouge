"""Policy and archived evidence for one frozen-A Task boundary check."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class FrozenATaskObservation:
    root: Path
    observations: Any
    policy: dict[str, Any]
    origins: dict[str, Any]
    task_id: int
    operation: str | None
    live_task_def_digest: str
    task_b_traces: list[str]
    task_na_labels: list[str]
    unapplied_ops: Any
    non_overlapping_ops: Any = field(init=False)
    switch: Any = field(init=False)
    allowed_a_ops: list[str] = field(init=False)
    a_write_allowed: bool = field(init=False)
    frozen_a_refs: Any = field(init=False)
    snapshots: Any = field(init=False)
    task_scopes: Any = field(init=False)
    matched_refs: Any = field(init=False)
    verified_digests: set[str] = field(init=False)
