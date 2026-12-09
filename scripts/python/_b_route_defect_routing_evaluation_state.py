"""Inputs and observed evidence for one read-only defect routing decision."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class DefectEvaluation:
    root_path: Path
    validated_tid: int
    run_dir: Path | str | None
    defect_input: dict[str, Any] | str | Path | None
    delta_intents: dict[str, Any] | str | Path | None
    fix_through: str
    changed_paths: list[str] | None
    recovery_result: dict[str, Any] | None
    entity_id: str = field(init=False)
    norm_fix_through: str = field(init=False)
    defect_doc: Any = field(init=False)
    defect_rel: Any = field(init=False)
    delta_doc: Any = field(init=False)
    delta_rel: Any = field(init=False)
    run_dir_path: Path | None = field(init=False)
    rec_res: Any = field(init=False)
    gate_res: Any = field(init=False)
    durable_signals: Any = field(init=False)
    run_baseline: Any = field(init=False)
    durable_info: Any = field(init=False)
    triplet_info: Any = field(init=False)
    obligations: Any = field(init=False)
    di: Any = field(init=False)
    needs_fix_eval: Any = field(init=False)
    cand_paths: list[str] = field(init=False)
    reused_artifacts: Any = field(init=False)
    upstream_valid: bool = field(init=False)
    local_in: Any = field(init=False)
    local_status: str = field(init=False)
    required_self_checks: Any = field(init=False)
    required_regressions: Any = field(init=False)
    manual_items: Any = field(init=False)
    incomplete_obligations: list[dict[str, Any]] = field(init=False)
    verification_breakdown: Any = field(init=False)
    recurrence_analysis: Any = field(init=False)
    metrics_base: Any = field(init=False)
    policy_diags: Any = field(init=False)
    policy_reasons: list[str] = field(init=False)
    policy_stage: str = field(init=False)
    disguise_violations: Any = field(init=False)
    delta_gov: Any = field(init=False)
    def_paths: list[str] = field(init=False)
    def_stages: list[str] = field(init=False)
    impl_paths: list[str] = field(init=False)
    gap_categories: list[str] = field(init=False)
