"""Authority, evidence, and derived state for one Knowledge projection."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class KnowledgeProjection:
    root: Path
    mode: str
    filters: dict[str, str | None]
    compute_impact: bool
    reader: Any = field(init=False)
    provenance: Any = field(init=False)
    warnings: Any = field(init=False)
    identity: Any = field(init=False)
    ctx: Any = field(init=False)
    chain: Any = field(init=False)
    pending: Any = field(init=False)
    recovery: Any = field(init=False)
    clears: Any = field(init=False)
    reopen: Any = field(init=False)
    progress: Any = field(init=False)
    backlinks: Any = field(init=False)
    built: Any = field(init=False)
    layers: Any = field(init=False)
    governed_tasks: Any = field(init=False)
    durable: Any = field(init=False)
    revocations: Any = field(init=False)
    topology_present: Any = field(init=False)
    found: bool = field(init=False)
    legacy: bool = field(init=False)
    roots: Any = field(init=False)
    impact: Any = field(init=False)
    knowledge_boundary: Any = field(init=False)
    blocking: Any = field(init=False)
    revoked: Any = field(init=False)
    committed_partial: bool = field(init=False)
    local_partial: bool = field(init=False)
    partial: bool = field(init=False)
    awaiting_3c: int = field(init=False)
    orphans: Any = field(init=False)
    status: str = field(init=False)
    policy: Any = field(init=False)
    switch: Any = field(init=False)
    default_route: Any = field(init=False)
    manifests: Any = field(init=False)
    runtime_verified: bool = field(init=False)
    planning_complete: bool = field(init=False)
    completeness: str = field(init=False)
    default_b_enabled: bool = field(init=False)
    issues: Any = field(init=False)
    summary: Any = field(init=False)
    layers_out: Any = field(init=False)
