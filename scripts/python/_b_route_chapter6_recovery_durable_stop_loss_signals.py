"""Chapter6 recovery durable stop loss signals."""

from __future__ import annotations

from typing import Any


def _evaluate_active_durable_recovery_signals(_owner, root_path, prior_records, active_signals, failure_families, latest_stopped_record):
    blocking_signal = ""
    blocking_reason = ""
    blocking_run_rel = ""
    same_family_streak = 0
    if failure_families:
        last_fam = failure_families[-1]
        for fam in reversed(failure_families):
            if fam == last_fam:
                same_family_streak += 1
            else:
                break
        if same_family_streak >= 2:
            if "repeat_deterministic_failure" not in active_signals:
                active_signals.append("repeat_deterministic_failure")
            latest_stopped_record = prior_records[-1]

    # Check if product/test sources actually changed since the stopped run.
    source_changed = False
    if latest_stopped_record is not None:
        live_fp = _owner._product_tree_fingerprint(root_path)
        frozen_b = latest_stopped_record.get("frozen_baseline")
        if isinstance(frozen_b, dict) and frozen_b.get("product_tree_digest"):
            source_changed = bool(live_fp["digest"] != frozen_b["product_tree_digest"])
        elif live_fp["file_count"] > 0 and latest_stopped_record["mtime_ns"] > 0:
            source_changed = bool(live_fp["latest_mtime_ns"] > latest_stopped_record["mtime_ns"])
        else:
            source_changed = False

    if active_signals and not source_changed and latest_stopped_record is not None:
        priority = (
            "rerun_guard",
            "sc_test_retry_stop_loss",
            "llm_retry_stop_loss",
            "waste_signals",
            "failure_budget_exhausted",
            "repeat_deterministic_failure",
        )
        for sig in priority:
            if sig in active_signals:
                blocking_signal = sig
                break
        blocking_reason = latest_stopped_record["reason"] or blocking_signal
        blocking_run_rel = latest_stopped_record["rel_dir"]
    return same_family_streak, source_changed, blocking_signal, blocking_reason, blocking_run_rel


def _summarize_durable_recovery_runs(_owner, prior_records):
    active_signals: list[str] = []
    failed_runs = 0
    consecutive_failures = 0
    total_step_retries = 0
    total_resume_count = 0
    failure_families: list[str] = []
    latest_stopped_record: dict[str, Any] | None = None
    latest_frozen_recovery_epoch: int | None = None

    for rec in prior_records:
        st = rec["status"]
        rsn = rec["reason"]
        diag = rec["diagnostics"]
        marathon = rec["marathon"]
        total_resume_count += int(marathon.get("resume_count") or 0)
        steps_map = marathon.get("steps") if isinstance(marathon.get("steps"), dict) else {}
        for sinfo in steps_map.values():
            if isinstance(sinfo, dict):
                total_step_retries += int(sinfo.get("attempt_count") or 0)

        fb = rec.get("frozen_baseline")
        if isinstance(fb, dict) and fb.get("recovery_epoch") is not None:
            try:
                latest_frozen_recovery_epoch = int(fb["recovery_epoch"])
            except (TypeError, ValueError):
                pass

        is_fail = st in {"fail", "stopped", "indeterminate"} or rsn.startswith("rerun_blocked:")
        rg = diag.get("rerun_guard") if isinstance(diag.get("rerun_guard"), dict) else None
        has_rerun_guard = rsn.startswith("rerun_blocked:") or (rg is not None and bool(rg.get("blocked")))
        rec_stop_keys = [
            key for key in ("sc_test_retry_stop_loss", "llm_retry_stop_loss", "waste_signals")
            if key in diag and diag[key]
        ]
        has_budget_exhausted = False
        max_retries = marathon.get("max_step_retries")
        if isinstance(max_retries, int) and max_retries >= 0 and is_fail:
            for sinfo in steps_map.values():
                if isinstance(sinfo, dict) and int(sinfo.get("attempt_count") or 0) > max_retries:
                    has_budget_exhausted = True
                    break
        has_rec_stop_loss = has_rerun_guard or bool(rec_stop_keys) or has_budget_exhausted

        if st == "ok" and not rsn.startswith("rerun_blocked:") and not has_rec_stop_loss:
            consecutive_failures = 0
            active_signals.clear()
            failure_families.clear()
            latest_stopped_record = None
            continue

        if is_fail:
            failed_runs += 1
            consecutive_failures += 1
            fam = f"{rec['failed_step'] or 'unknown'}|{rsn or st}"
            failure_families.append(fam)

        if has_rerun_guard:
            if "rerun_guard" not in active_signals:
                active_signals.append("rerun_guard")
            latest_stopped_record = rec
        for key in rec_stop_keys:
            if key not in active_signals:
                active_signals.append(key)
            latest_stopped_record = rec
        if has_budget_exhausted:
            if "failure_budget_exhausted" not in active_signals:
                active_signals.append("failure_budget_exhausted")
            latest_stopped_record = rec
    return (
        active_signals, failed_runs, consecutive_failures, total_step_retries, total_resume_count,
        failure_families, latest_stopped_record, latest_frozen_recovery_epoch,
    )
