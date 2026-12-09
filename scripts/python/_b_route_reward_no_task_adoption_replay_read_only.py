"""Replay read only."""

from __future__ import annotations

from _b_route_reward_no_task_adoption_clean_clone_replay import _verify_clean_clone_read_and_recover
from _b_route_reward_no_task_adoption_clean_clone_replay import _verify_idempotent_replay_keeps_original_bytes
from _b_route_reward_no_task_adoption_replan_replay import _prepare_aligned_reward_replan_revision
from _b_route_reward_no_task_adoption_replan_replay import _verify_exact_replan_lineage_rejections
from _b_route_reward_no_task_adoption_tamper_and_drift import _verify_drift_preserves_evidence
from _b_route_reward_no_task_adoption_tamper_and_drift import _verify_tampered_plan_and_policy_blocks
from pathlib import Path
from typing import Any


def _verify_cross_session_read_digests(
    _owner, diagnostics, plan_id, operation_id, root, preverified_live_read, read_target_op_id,
):
    formal_paths = _owner._formal_paths_for(plan_id, operation_id)

    before_digests = _owner._snapshot_raw_digests(root, formal_paths)
    if preverified_live_read is not None:
        rc1, read_bytes_unchanged = preverified_live_read
    else:
        rc1, _out1, _ = _owner._run_adoption_cli(
            root, ["--stage", "read", "--operation-id", read_target_op_id, "--context"]
        )
        after_read_digests = _owner._snapshot_raw_digests(root, formal_paths)
        read_bytes_unchanged = before_digests == after_read_digests
    live_read_unchanged = bool(rc1 == 0 and read_bytes_unchanged)
    if not live_read_unchanged:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            read_target_op_id,
            "live cross-session read --context exits 0 with formal file bytes unchanged",
            {"rc": rc1, "unchanged": read_bytes_unchanged},
            formal_paths[-1],
        ))
    return formal_paths, before_digests, live_read_unchanged


def _read_retained_operation_recovery_status(
    _owner, diagnostics, formal_paths, operation_id, before_digests, root, read_target_op_id,
):
    recover_inspect_summary: dict[str, _owner.Any] = {"present": False}
    op_record = _owner._safe_path(root, _owner.adoption_svc.operation_ref(operation_id), allow_logs=True)
    if op_record.is_file() and read_target_op_id == operation_id:
        rc_ri, out_ri, _ = _owner._run_adoption_cli(
            root, ["--stage", "recover-inspect", "--operation-id", operation_id]
        )
        after_ri_digests = _owner._snapshot_raw_digests(root, formal_paths)
        ri_ok = (
            rc_ri == 0
            and isinstance(out_ri, dict)
            and out_ri.get("status") == "inspected"
            and out_ri.get("state") == "complete"
            and out_ri.get("physical_state") == "committed_noop"
            and out_ri.get("next_stage") is None
            and before_digests == after_ri_digests
        )
        recover_inspect_summary = {
            "present": True,
            "ok": ri_ok,
            "state": (out_ri or {}).get("state"),
            "physical_state": (out_ri or {}).get("physical_state"),
            "next_stage": (out_ri or {}).get("next_stage"),
        }
        if not ri_ok:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.BUNDLE,
                operation_id,
                "recover-inspect reports complete/committed_noop without mutating formal files",
                recover_inspect_summary,
                _owner.RETAINED_OPS_DIR,
            ))
    return recover_inspect_summary


def _report_unrun_replay_controls(_owner, diagnostics, live_read_unchanged, recover_inspect_summary, probes):
    diagnostics.append(_owner._diag(
        _owner.codec.ReasonCode.CONFLICT,
        _owner.codec.Stage.CONTENT,
        "contract_probes",
        "isolated AC-4 replay/replan/tamper probes executed (fail-closed on --skip-contract-probes)",
        "skipped",
        None,
    ))
    return {
        "ok": False,
        "live_read_unchanged": live_read_unchanged,
        "recover_inspect": recover_inspect_summary,
        "probes": probes,
    }


def _report_missing_replay_predecessor(
    _owner, diagnostics, operation_id, live_read_unchanged, recover_inspect_summary, probes,
):
    diagnostics.append(_owner._diag(
        _owner.codec.ReasonCode.CONFLICT,
        _owner.codec.Stage.BUNDLE,
        operation_id,
        "valid committed plan and receipt for isolated AC-4 probes",
        "missing_plan_or_receipt",
        None,
    ))
    return {
        "ok": False,
        "live_read_unchanged": live_read_unchanged,
        "recover_inspect": recover_inspect_summary,
        "probes": probes,
    }


def _verify_ac4_cross_session_replay_replan_and_drift(_owner, root: Path, operation_id: str, read_target_op_id: str, plan_id: str, plan_doc: dict[str, Any] | None, commit_doc: dict[str, Any] | None, include_contract_probes: bool, diagnostics: list[dict[str, Any]], *, preverified_live_read: tuple[int, bool] | None) -> dict[str, Any]:
    start_len = len(diagnostics)
    formal_paths, before_digests, live_read_unchanged = _verify_cross_session_read_digests(
        _owner, diagnostics, plan_id, operation_id, root, preverified_live_read, read_target_op_id,
    )

    recover_inspect_summary = _read_retained_operation_recovery_status(
        _owner, diagnostics, formal_paths, operation_id, before_digests, root, read_target_op_id,
    )

    probes: dict[str, _owner.Any] = {"executed": bool(include_contract_probes)}
    if not include_contract_probes:
        return _report_unrun_replay_controls(
            _owner, diagnostics, live_read_unchanged, recover_inspect_summary, probes,
        )

    if not isinstance(plan_doc, dict) or not isinstance(commit_doc, dict):
        return _report_missing_replay_predecessor(
            _owner, diagnostics, operation_id, live_read_unchanged, recover_inspect_summary, probes,
        )

    plan_rel = f"docs/planning/b-route/plans/{plan_id}/1.json"
    with _owner.tempfile.TemporaryDirectory(prefix="b_route_s52_ac4_") as tmpdir:
        tmp_root, p1_before, p1_read_out = _verify_clean_clone_read_and_recover(
            _owner, diagnostics, formal_paths, plan_id, operation_id, root, read_target_op_id, probes,
            commit_doc, tmpdir,
        )

        # Probe 2: Idempotent repeat read no-op preserving IDs, digests, and original proof
        _verify_idempotent_replay_keeps_original_bytes(
            _owner, diagnostics, formal_paths, read_target_op_id, probes, tmp_root, p1_before,
            p1_read_out,
        )

        # Probe 3: Explicit replan revision 2 positive & negative lineage validation
        rev2_path, identity_rows, rev2_valid, rev2_schema_check, alignment_spec, allocs_spec, rev2_lineage_ok = _prepare_aligned_reward_replan_revision(
            _owner, plan_id, plan_doc, plan_rel,
        )

        _verify_exact_replan_lineage_rejections(
            _owner, diagnostics, probes, plan_doc, rev2_path, identity_rows, rev2_valid,
            rev2_schema_check, alignment_spec, allocs_spec, rev2_lineage_ok,
        )

        # Probe 4: Tampering 1.json, policy.v1.json, and source drift fail closed without altering receipt, budget, or proof
        dummy_budget_rel, dummy_proof_rel, orig_budget_dg, orig_proof_dg, t_plan_rc, t_plan_out, t_pol_rc, t_pol_out = _verify_tampered_plan_and_policy_blocks(
            _owner, read_target_op_id, plan_doc, plan_rel, tmp_root,
        )

        _verify_drift_preserves_evidence(
            _owner, diagnostics, plan_id, operation_id, probes, plan_doc, commit_doc, tmp_root,
            dummy_budget_rel, dummy_proof_rel, orig_budget_dg, orig_proof_dg, t_plan_rc, t_plan_out,
            t_pol_rc, t_pol_out,
        )

    return {
        "ok": len(diagnostics) == start_len,
        "live_read_unchanged": live_read_unchanged,
        "recover_inspect": recover_inspect_summary,
        "probes": probes,
    }
