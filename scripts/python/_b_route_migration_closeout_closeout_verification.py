"""Closeout verification."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _collect_migration_closeout_probes(_owner, root_path, diagnostics, run_isolated_probes):
    probes_result: dict[str, _owner.Any] = {
        "executed": bool(run_isolated_probes),
        "ac1_compensation_preservation": None,
        "ac2_fault_and_conflict_guards": None,
        "ac3_selective_invalidation_and_reuse": None,
    }
    probes_ok = True
    if run_isolated_probes:
        with _owner.tempfile.TemporaryDirectory(prefix="nr-s511-all-") as td:
            tpl = _owner.Path(td) / "tpl"
            iso = _owner.Path(td) / "work"
            tpl.mkdir()
            iso.mkdir()
            _owner._materialize_isolated_closeout_workspace(root_path, tpl)
            ac1 = _owner.verify_compensation_preservation_counterexamples(root_path, _template_root=tpl, _work_root=iso)
            ac2 = _owner.verify_compensation_fault_and_conflict_guards(root_path, _template_root=tpl, _work_root=iso)
            ac3 = _owner.verify_selective_invalidation_and_reuse(root_path, _template_root=tpl, _work_root=iso)
        probes_result["ac1_compensation_preservation"] = ac1
        probes_result["ac2_fault_and_conflict_guards"] = ac2
        probes_result["ac3_selective_invalidation_and_reuse"] = ac3
        probes_ok = bool(ac1.get("ok") and ac2.get("ok") and ac3.get("ok"))
        for name, probe in (("ac1", ac1), ("ac2", ac2), ("ac3", ac3)):
            if not probe.get("ok"):
                failed_keys = [k for k, v in (probe.get("checks") or {}).items() if not v]
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    _owner.codec.Stage.BUNDLE,
                    f"isolated_probe:{name}",
                    f"all {name} compensation counterexample checks passing",
                    {"failed_checks": failed_keys},
                    _owner.OWNING_DOC_PATH,
                ))
    return probes_result, probes_ok


def _summarize_migration_closeout_verification(
    _owner, root_path, before_live, fresh_summary, live_checks, diagnostics, live_details, probes_result,
    probes_ok,
):
    after_live = _owner._protected_live_snapshot(root_path)
    live_untouched = before_live == after_live
    if not live_untouched:
        changed = sorted(k for k in before_live if before_live.get(k) != after_live.get(k))
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.TARGET,
            "live_authority_snapshot",
            "zero live mutations during read-only closeout verification",
            {"changed_paths": changed},
            None,
        ))

    ok = bool(all(live_checks.values()) and probes_ok and live_untouched)
    reason_code = (
        _owner.codec.ReasonCode.OK.value
        if ok
        else (diagnostics[0]["reason_code"] if diagnostics else _owner.codec.ReasonCode.CONFLICT.value)
    )
    return {
        "schema_version": _owner.SCHEMA_VERSION,
        "ok": ok,
        "reason_code": reason_code,
        "story_key": _owner.STORY_KEY,
        "default_b_for_new_work_switched": fresh_summary["default_b_for_new_work_switched"],
        "a_exit_gate_delivered": fresh_summary["a_exit_gate_delivered"],
        "live_a_exit_eligibility": fresh_summary["live_a_exit_eligibility"],
        "a_write_revoked": fresh_summary["a_write_revoked"],
        "legacy_write_code_cleaned": fresh_summary["legacy_write_code_cleaned"],
        "story_5_10_status": fresh_summary["story_5_10_status"],
        "historical_read_access_valid": fresh_summary["historical_read_access_valid"],
        "reward_dual_path_runtime_verified": fresh_summary["reward_dual_path_runtime_verified"],
        "reward_manual_visual_feel_pending": fresh_summary["reward_manual_visual_feel_pending"],
        "reward_flow_completed": fresh_summary["reward_flow_completed"],
        "cumulative_full_mvg_completed": fresh_summary["cumulative_full_mvg_completed"],
        "epic_5_overall_completed": fresh_summary["epic_5_overall_completed"],
        "epic_5_sprint_status_required": fresh_summary["epic_5_sprint_status_required"],
        "live_checks": {**live_checks, "live_authority_untouched": live_untouched},
        "live_details": live_details,
        "isolated_probes": probes_result,
        "summary": fresh_summary,
        "diagnostics": diagnostics,
        "invariants": {
            **_owner.STATIC_INVARIANTS,
            "live_authority_mutated": not live_untouched,
            "default_b_for_new_work_switched": fresh_summary["default_b_for_new_work_switched"],
            "a_exit_gate_delivered": fresh_summary["a_exit_gate_delivered"],
            "a_write_revoked": fresh_summary["a_write_revoked"],
            "legacy_write_code_cleaned": fresh_summary["legacy_write_code_cleaned"],
            "historical_read_access_valid": fresh_summary["historical_read_access_valid"],
            "reward_dual_path_runtime_verified": fresh_summary["reward_dual_path_runtime_verified"],
            "reward_manual_visual_feel_pending": fresh_summary["reward_manual_visual_feel_pending"],
            "reward_flow_completed": fresh_summary["reward_flow_completed"],
            "cumulative_full_mvg_completed": fresh_summary["cumulative_full_mvg_completed"],
            "story_5_10_hidden_or_waived": False,
        },
        **_owner.FLAGS,
    }


def verify_migration_closeout(_owner, root: Path | str, *, run_isolated_probes: bool, verify_committed_summary: bool) -> dict[str, Any]:
    """Full Story 5.11 read-only verification: AC-1..AC-3 isolated probes + AC-4/AC-5 live closeout reconciliation."""
    root_path = _owner.observability._validate_root(root)
    before_live = _owner._protected_live_snapshot(root_path)

    state = _owner._collect_live_closeout_state(root_path)
    fresh_summary = _owner._build_summary_from_state(state)
    live_checks, diagnostics, live_details = _owner._verify_live_reconciliation(
        root_path,
        state,
        fresh_summary,
        verify_committed_summary=verify_committed_summary,
    )

    probes_result, probes_ok = _collect_migration_closeout_probes(
        _owner, root_path, diagnostics, run_isolated_probes,
    )

    return _summarize_migration_closeout_verification(
        _owner, root_path, before_live, fresh_summary, live_checks, diagnostics, live_details,
        probes_result, probes_ok,
    )
