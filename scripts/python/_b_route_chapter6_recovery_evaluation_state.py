"""Inputs and observed decisions for one Chapter 6 recovery evaluation."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class RecoveryEvaluation:
    root_path: Path
    validated_tid: int
    run_dir: Path | str | None
    operation: str
    recommendation_only: bool
    consumer: str
    lock_mode: str
    enforce_durable_stop_loss: bool
    current_run_dir: Path | str | None
    started: float
    run_dir_path: Path | None = field(init=False)
    current_run_path: Path | None = field(init=False)
    durable_signals: dict[str, Any] = field(init=False)
    run_baseline: dict[str, Any] | None = field(init=False)
    presence: dict[str, Any] = field(init=False)
    reopen_check_a: dict[str, Any] = field(init=False)
    a_exec_ok: bool = field(init=False)
    gate_res: dict[str, Any] = field(init=False)
    elig: dict[str, Any] = field(init=False)
    reopen_check: dict[str, Any] = field(init=False)
    baseline_cmp: dict[str, Any] = field(init=False)
    live_iset_snapshot: dict[str, Any] | None = field(init=False)
    stop_loss_active: bool = field(init=False)
    stop_loss_blocked_by: str = field(init=False)
    stop_loss_reason: str = field(init=False)
    active_sig_set: set[str] = field(init=False)
    elapsed: float = field(init=False)
    should_block_stop_loss: bool = field(init=False)
    gate_exec_allowed: bool = field(init=False)
