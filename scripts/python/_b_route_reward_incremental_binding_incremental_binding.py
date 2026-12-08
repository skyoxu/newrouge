"""Incremental binding."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _read_incremental_binding_inputs(_owner, root_resolved, diagnostics):
    manifests_by_path: dict[str, dict[str, _owner.Any]] = {}
    for mpath in (_owner.MVG_CRITICAL_PATH, _owner.MVG_FULL_PATH, _owner.MVG_PILOT_PATH):
        mdoc, _, _ = _owner._safe_read_json(root_resolved, mpath, diagnostics, allow_logs=False)
        if isinstance(mdoc, dict):
            manifests_by_path[mpath] = mdoc

    r134_live = _owner._safe_path(root_resolved, f"logs/ci/chapter5/readiness/task-{_owner.EXPECTED_PRODUCER_TASK_ID}.json", allow_logs=True)
    r135_live = _owner._safe_path(root_resolved, f"logs/ci/chapter5/readiness/task-{_owner.EXPECTED_CONSUMER_TASK_ID}.json", allow_logs=True)
    has_live_readiness = r134_live.is_file() and r135_live.is_file()
    iset_by_tid: dict[int, dict[str, _owner.Any]] | None = None
    if not has_live_readiness:
        iset_by_tid = {
            tid: _owner.input_set.resolve_input_set(root_resolved, tid)
            for tid in (_owner.EXPECTED_PRODUCER_TASK_ID, _owner.EXPECTED_CONSUMER_TASK_ID)
        }
    return manifests_by_path, iset_by_tid


def _review_incremental_binding_and_readiness(
    _owner, root_resolved, pl_id, adopt_op, comp_op, ch4_op, s5_op, diagnostics, manifests_by_path,
    iset_by_tid, include_contract_probes,
):
    ac2, docs = _owner._verify_ac2_dual_lineage_and_shared_publication(
        root_resolved,
        pl_id,
        adopt_op,
        comp_op,
        ch4_op,
        s5_op,
        diagnostics,
        iset_by_tid=iset_by_tid,
    )
    active_stage5_binding_path = docs.get("active_stage5_binding_path") or f"docs/planning/b-route/bindings/{pl_id}/3.json"
    ac1, master_by_id, _back_rows, _gp_rows, _b_tids, ac1_old_done_guards_ok = _owner._verify_ac1_incremental_gap_and_legacy_preservation(
        root_resolved,
        pl_id,
        docs.get("origins"),
        docs.get("b1"),
        docs.get("b2"),
        docs.get("active_binding"),
        manifests_by_path,
        diagnostics,
    )
    ac3 = _owner._verify_ac3_stage4_production_boundary_and_bcl_reuse(
        root_resolved,
        docs.get("plan"),
        docs.get("b2"),
        docs.get("active_binding"),
        docs.get("ch4_receipt"),
        diagnostics,
    )
    ac4, ac4_old_done_covers_false = _owner._verify_ac4_stage5_readiness_and_chapter6_gate(
        root_resolved,
        pl_id,
        docs.get("plan"),
        docs.get("active_binding"),
        master_by_id,
        manifests_by_path,
        include_contract_probes,
        diagnostics,
        active_stage5_binding_path=active_stage5_binding_path,
        iset_by_tid=iset_by_tid,
    )
    ac5 = _owner._verify_ac5_replay_recovery_and_ungoverned_edit_block(
        include_contract_probes,
        diagnostics,
    )
    return ac2, active_stage5_binding_path, ac1, ac1_old_done_guards_ok, ac3, ac4, ac4_old_done_covers_false, ac5


def _summarize_incremental_binding_verification(
    _owner, pl_id, adopt_op, comp_op, ch4_op, s5_op, diagnostics, ac2, active_stage5_binding_path, ac1,
    ac1_old_done_guards_ok, ac3, ac4, ac4_old_done_covers_false, include_contract_probes, ac5,
):
    old_done_satisfies_new_obligations = not (ac1_old_done_guards_ok and ac4_old_done_covers_false)
    ac1["old_done_satisfies_new_obligations"] = old_done_satisfies_new_obligations
    if old_done_satisfies_new_obligations:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "old_done_satisfies_new_obligations",
            False,
            True,
            active_stage5_binding_path,
        ))

    ok = len(diagnostics) == 0
    invariants_out = {
        "incremental_binding_verified": bool(ok),
        **_owner.INVARIANTS,
        "old_done_satisfies_new_obligations": old_done_satisfies_new_obligations,
    }
    return {
        "schema_version": _owner.SCHEMA_VERSION,
        "story_key": _owner.STORY_KEY_ID,
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "reason_code": None if ok else diagnostics[0]["reason_code"],
        "captured_at": _owner.dt.datetime.now(_owner.dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "plan_id": pl_id,
        "adoption_operation_id": adopt_op,
        "compile_operation_id": comp_op,
        "chapter4_operation_id": ch4_op,
        "stage5_operation_id": s5_op,
        "include_contract_probes": bool(include_contract_probes),
        "ac1_incremental_gap_and_legacy_preservation": ac1,
        "ac2_dual_lineage_and_shared_publication": ac2,
        "ac3_stage4_production_boundary_and_bcl_reuse": ac3,
        "ac4_stage5_readiness_and_chapter6_gate": ac4,
        "ac5_replay_recovery_and_ungoverned_edit_block": ac5,
        "diagnostics": diagnostics,
        **invariants_out,
        "invariants": dict(invariants_out),
    }


def validate_binding_report_path(_owner, root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate non-reserved logs/**/*.json report path with ancestor no_reparse and no overwrite."""
    return _owner.alignment.validate_alignment_report_path(root, report_rel)


def write_binding_report(_owner, root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Atomically write an exclusive JSON report under non-reserved logs/**/*.json."""
    return _owner.alignment.write_alignment_report(root, report_rel, payload)


def verify_reward_incremental_binding(_owner, root: Path | str, *, plan_id: str, adoption_operation_id: str, compile_operation_id: str, chapter4_operation_id: str, stage5_operation_id: str, include_contract_probes: bool) -> dict[str, Any]:
    """Execute read-only Story 5.3 verification covering AC-1 through AC-5."""
    root_resolved = _owner.observability._validate_root(root)
    pl_id = _owner.validate_id_arg(plan_id, "plan_id")
    adopt_op = _owner.validate_id_arg(adoption_operation_id, "adoption_operation_id")
    comp_op = _owner.validate_id_arg(compile_operation_id, "compile_operation_id")
    ch4_op = _owner.validate_id_arg(chapter4_operation_id, "chapter4_operation_id")
    s5_op = _owner.validate_id_arg(stage5_operation_id, "stage5_operation_id")

    diagnostics: list[dict[str, _owner.Any]] = []

    manifests_by_path, iset_by_tid = _read_incremental_binding_inputs(_owner, root_resolved, diagnostics)

    ac2, active_stage5_binding_path, ac1, ac1_old_done_guards_ok, ac3, ac4, ac4_old_done_covers_false, ac5 = _review_incremental_binding_and_readiness(
        _owner, root_resolved, pl_id, adopt_op, comp_op, ch4_op, s5_op, diagnostics, manifests_by_path,
        iset_by_tid, include_contract_probes,
    )

    return _summarize_incremental_binding_verification(
        _owner, pl_id, adopt_op, comp_op, ch4_op, s5_op, diagnostics, ac2, active_stage5_binding_path,
        ac1, ac1_old_done_guards_ok, ac3, ac4, ac4_old_done_covers_false, include_contract_probes, ac5,
    )
