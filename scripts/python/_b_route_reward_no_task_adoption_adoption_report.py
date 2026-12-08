"""Adoption report."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def validate_adoption_report_path(_owner, root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate non-reserved logs/**/*.json report path with ancestor no_reparse and no overwrite."""
    return _owner.alignment.validate_alignment_report_path(root, report_rel)


def write_adoption_report(_owner, root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Atomically write an exclusive JSON report under non-reserved logs/**/*.json."""
    return _owner.alignment.write_alignment_report(root, report_rel, payload)


def verify_reward_no_task_adoption(_owner, root: Path | str, *, operation_id: str, plan_id: str, strict_pre_3c: bool, include_contract_probes: bool) -> dict[str, Any]:
    """Execute read-only Story 5.2 verification covering AC-1 through AC-6."""
    root_resolved = _owner.observability._validate_root(root)
    op_id = _owner.validate_id_arg(operation_id, "operation_id")
    pl_id = _owner.validate_id_arg(plan_id, "plan_id")

    diagnostics: list[dict[str, _owner.Any]] = []

    ac3, plan_doc, commit_doc, read_out = _owner._verify_ac3_shared_publication_and_identity(
        root_resolved, op_id, pl_id, strict_pre_3c, diagnostics
    )
    read_target_op_id = ac3["read_target_operation_id"]
    ac1 = _owner._verify_ac1_source_accounting_and_audit(
        root_resolved, plan_doc, commit_doc, pl_id, strict_pre_3c, diagnostics
    )
    ac2 = _owner._verify_ac2_native_3b_semantic_admission(
        root_resolved, plan_doc, pl_id, diagnostics
    )
    ac4 = _owner._verify_ac4_cross_session_replay_replan_and_drift(
        root_resolved,
        op_id,
        read_target_op_id,
        pl_id,
        plan_doc,
        commit_doc,
        include_contract_probes,
        diagnostics,
        preverified_live_read=(ac3["live_read_rc"], ac3["live_read_bytes_unchanged"]),
    )
    ac5 = _owner._verify_ac5_cli_page_observability_parity(
        root_resolved,
        op_id,
        read_target_op_id,
        pl_id,
        read_out,
        strict_pre_3c,
        ac3["binding_ref_count"],
        diagnostics,
    )
    ac6 = _owner._verify_ac6_stage_3b_closure_and_gate_matrix(
        root_resolved, op_id, pl_id, plan_doc, commit_doc, include_contract_probes, diagnostics
    )

    ok = len(diagnostics) == 0
    invariants_out = {"formal_adoption": bool(ok), **_owner.INVARIANTS}
    return {
        "schema_version": _owner.SCHEMA_VERSION,
        "story_key": _owner.STORY_KEY_ID,
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "reason_code": None if ok else diagnostics[0]["reason_code"],
        "captured_at": _owner.dt.datetime.now(_owner.dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "operation_id": op_id,
        "plan_id": pl_id,
        "strict_pre_3c": bool(strict_pre_3c),
        "include_contract_probes": bool(include_contract_probes),
        "ac1_source_accounting_and_audit": ac1,
        "ac2_native_3b_semantic_admission": ac2,
        "ac3_shared_publication_and_identity": ac3,
        "ac4_cross_session_replay_replan_and_drift": ac4,
        "ac5_cli_page_observability_parity": ac5,
        "ac6_stage_3b_closure_and_gate_matrix": ac6,
        "diagnostics": diagnostics,
        **invariants_out,
        "invariants": dict(invariants_out),
    }
