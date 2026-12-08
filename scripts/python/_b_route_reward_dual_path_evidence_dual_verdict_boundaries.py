"""Dual verdict boundaries."""

from __future__ import annotations

def _verify_dual_completion_and_isolation(_owner, diagnostics, evidence):
    env = evidence.get("environment_and_snapshot") if isinstance(evidence.get("environment_and_snapshot"), dict) else {}
    verdicts = evidence.get("completion_verdicts_summary") if isinstance(evidence.get("completion_verdicts_summary"), dict) else {}
    invariants = evidence.get("invariants") if isinstance(evidence.get("invariants"), dict) else {}

    ms_crit = verdicts.get("milestone_m1_critical") if isinstance(verdicts.get("milestone_m1_critical"), dict) else {}
    ms_full = verdicts.get("milestone_m1_full") if isinstance(verdicts.get("milestone_m1_full"), dict) else {}

    if (
        ms_crit.get("verified_scope") != "critical"
        or ms_crit.get("cumulative_full_mvg_completed") is not False
        or ms_crit.get("milestone_completed") is not False
    ):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "verdicts.milestone_m1_critical",
            {"verified_scope": "critical", "cumulative_full_mvg_completed": False, "milestone_completed": False},
            ms_crit,
            _owner.EXPECTED_EVIDENCE_PATH,
        ))
    if ms_full.get("cumulative_full_mvg_completed") is not False or ms_full.get("milestone_completed") is not False:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "verdicts.milestone_m1_full",
            {"cumulative_full_mvg_completed": False, "milestone_completed": False},
            ms_full,
            _owner.EXPECTED_EVIDENCE_PATH,
        ))
    if invariants.get("cumulative_full_mvg_completed") is not False:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "invariants.cumulative_full_mvg_completed",
            False,
            invariants.get("cumulative_full_mvg_completed"),
            _owner.EXPECTED_EVIDENCE_PATH,
        ))
    if env.get("same_snapshot_digest_across_runs") is not True or env.get("run2_per_test_dirs_isolated") is not True or env.get("run2_pollution_detected") is not False:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "environment_and_snapshot.isolation_and_snapshot",
            {"same_snapshot_digest_across_runs": True, "run2_per_test_dirs_isolated": True, "run2_pollution_detected": False},
            {
                "same_snapshot_digest_across_runs": env.get("same_snapshot_digest_across_runs"),
                "run2_per_test_dirs_isolated": env.get("run2_per_test_dirs_isolated"),
                "run2_pollution_detected": env.get("run2_pollution_detected"),
            },
            _owner.EXPECTED_EVIDENCE_PATH,
        ))

    ts_list = env.get("run2_executed_tests_timestamps")
    if not isinstance(ts_list, list) or not ts_list or not all(isinstance(t, dict) and _owner._is_nonempty_str(t.get("original_executed_at")) for t in ts_list):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "environment_and_snapshot.run2_executed_tests_timestamps",
            "nonempty list of executed/reused test records preserving original_executed_at",
            ts_list,
            _owner.EXPECTED_EVIDENCE_PATH,
        ))
    return env
