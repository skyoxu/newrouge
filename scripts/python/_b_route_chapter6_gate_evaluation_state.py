"""Inputs and validated observations for one Chapter 6 gate evaluation."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class GateEvaluation:
    root_path: Path
    tid: int
    operation: str | None
    expected_input_set_digest: str | None
    expected_input_set_snapshot: dict[str, Any] | None
    consumer: str
    lock_mode: str
    check_legacy_a_obligations: bool
    started: float
    enforce_eligibility: bool
    _preverified_iset: dict[str, Any] | None
    entity_id: str
    origin_op: str | None = field(init=False)
    origin: dict[str, Any] = field(init=False)
    route: str = field(init=False)
    live_iset_a: dict[str, Any] | None = field(init=False)
    live_iset: dict[str, Any] = field(init=False)
    fab: dict[str, Any] = field(init=False)
    a_write_allowed: bool = field(init=False)
    rdy_payload: dict[str, Any] = field(init=False)
    legacy_handoffs: list[str] = field(init=False)
    stage5_summary: dict[str, Any] = field(init=False)
    live_reverification: dict[str, Any] = field(init=False)
    readiness_res: dict[str, Any] = field(init=False)
