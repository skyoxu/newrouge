"""Stage5 clean clone probe."""

from __future__ import annotations

def _prepare_stage5_clean_clone_task_views(_owner, plan_id, root, td):
    probe_root = _owner.Path(td).resolve()
    _owner._seed_clean_stage5_workspace(root, probe_root, plan_id)
    _owner._compact_receipt_chain_in_workspace(probe_root, plan_id)

    # In Story 5.4-5.11, 134/135 may advance to in-progress/done; reset status in probe_root
    # (task_definition_projection ignores status so OP-53-3c remains valid!).
    probe_tm_path = probe_root / _owner.TASKS_MASTER_PATH
    if probe_tm_path.is_file():
        probe_tm = _owner.codec.strict_json_loads(probe_tm_path.read_bytes())
        tm_changed = False
        for trow in ((probe_tm.get("master") or {}).get("tasks") or []):
            if isinstance(trow, dict) and trow.get("id") in (_owner.EXPECTED_PRODUCER_TASK_ID, _owner.EXPECTED_CONSUMER_TASK_ID):
                if trow.get("status") != "pending":
                    trow["status"] = "pending"
                    tm_changed = True
        if tm_changed:
            probe_tm_path.write_bytes(_owner.commit_projection.serialized(probe_tm))
    for vrel in (_owner.TASKS_BACK_PATH, _owner.TASKS_GAMEPLAY_PATH):
        vp = probe_root / vrel
        if vp.is_file():
            vdoc = _owner.codec.strict_json_loads(vp.read_bytes())
            v_changed = False
            if isinstance(vdoc, list):
                for vrow in vdoc:
                    if isinstance(vrow, dict) and vrow.get("taskmaster_id") in (_owner.EXPECTED_PRODUCER_TASK_ID, _owner.EXPECTED_CONSUMER_TASK_ID):
                        if vrow.get("status") != "pending":
                            vrow["status"] = "pending"
                            v_changed = True
            if v_changed:
                vp.write_bytes(_owner.commit_projection.serialized(vdoc))
    return probe_root


def _verify_stage5_non_done_gate_in_clean_clone(
    _owner, active_b_rel, plan_id, old_done_covers_false_all, probes, probe_old_done_false, probe_root,
):
    pos_ok = True
    for tid in (_owner.EXPECTED_PRODUCER_TASK_ID, _owner.EXPECTED_CONSUMER_TASK_ID):
        dec_rel = f"logs/ci/probe-decisions/task-{tid}.json"
        _owner._write_temp_file(
            probe_root,
            dec_rel,
            _owner._encode_json_bytes(
                _owner._build_ch5_decisions_for_task(
                    probe_root,
                    tid,
                    plan_id,
                    active_stage5_binding_path=active_b_rel,
                )
            ),
        )
        rc_rec, rec_doc = _owner._invoke_cli_json(
            _owner.ch5_readiness_cli.main,
            ["--root", str(probe_root), "--stage", "reconcile", "--task-id", str(tid), "--decisions", dec_rel],
        )
        rc_g, g_doc = _owner._invoke_cli_json(
            _owner.ch6_gate_cli.main,
            ["--root", str(probe_root), "--task-id", str(tid)],
        )
        rec_metrics = (rec_doc or {}).get("metrics") or {}
        if (rec_doc or {}).get("old_done_covers_new_obligations") is not False:
            probe_old_done_false = False
            old_done_covers_false_all = False
        if not (
            rc_rec == 0
            and (rec_doc or {}).get("ok") is True
            and (rec_doc or {}).get("closure_allowed") is True
            and (rec_doc or {}).get("old_done_covers_new_obligations") is False
            and rec_metrics.get("model_invocation_count") == 0
            and rec_metrics.get("source_audit_reused") is True
            and rc_g == 0
            and (g_doc or {}).get("ok") is True
            and (g_doc or {}).get("route") == "B"
            and (g_doc or {}).get("self_done_required") is False
        ):
            pos_ok = False
    probes["positive_clean_clone_planned_and_non_done_gate"] = {"ok": pos_ok}
    return old_done_covers_false_all, probe_old_done_false, pos_ok


def _verify_stale_missing_and_unknown_blocked(_owner, active_b_rel, plan_id, probes, probe_root):
    orig_overlay = (probe_root / _owner.OVERLAY_CONTRACTS_PATH).read_bytes()
    (probe_root / _owner.OVERLAY_CONTRACTS_PATH).write_bytes(orig_overlay + b"\n<!-- drift probe -->\n")
    rc_stale, stale_doc = _owner._invoke_cli_json(
        _owner.ch6_gate_cli.main,
        ["--root", str(probe_root), "--task-id", str(_owner.EXPECTED_PRODUCER_TASK_ID)],
    )
    (probe_root / _owner.OVERLAY_CONTRACTS_PATH).write_bytes(orig_overlay)
    stale_blocked = rc_stale != 0 and (stale_doc or {}).get("ok") is False
    probes["negative_stale_binding_or_overlay_drift_blocked"] = {"ok": stale_blocked, "rc": rc_stale}

    # Negative Probe 2: missing active Stage-5 binding file -> gate blocks
    b_active_p = probe_root / active_b_rel
    orig_b_active = b_active_p.read_bytes()
    b_active_p.unlink()
    rc_miss, miss_doc = _owner._invoke_cli_json(
        _owner.ch6_gate_cli.main,
        ["--root", str(probe_root), "--task-id", str(_owner.EXPECTED_PRODUCER_TASK_ID)],
    )
    b_active_p.write_bytes(orig_b_active)
    missing_blocked = rc_miss != 0 and (miss_doc or {}).get("ok") is False
    probes["negative_missing_stage5_binding_blocked"] = {"ok": missing_blocked, "rc": rc_miss}

    # Negative Probe 3: out-of-scope / unknown requirement claim in decisions -> readiness blocks
    bad_dec = _owner._build_ch5_decisions_for_task(
        probe_root,
        _owner.EXPECTED_PRODUCER_TASK_ID,
        plan_id,
        active_stage5_binding_path=active_b_rel,
    )
    bad_dec["acceptance_links"][0]["requirement_ids"] = ["RQ-ffffffffffffffffffffffffffffffff"]
    bad_dec_rel = "logs/ci/probe-decisions/bad-task-134.json"
    _owner._write_temp_file(probe_root, bad_dec_rel, _owner._encode_json_bytes(bad_dec))
    rc_unk, unk_doc = _owner._invoke_cli_json(
        _owner.ch5_readiness_cli.main,
        ["--root", str(probe_root), "--stage", "reconcile", "--task-id", str(_owner.EXPECTED_PRODUCER_TASK_ID), "--decisions", bad_dec_rel],
    )
    unknown_blocked = rc_unk != 0 or (unk_doc or {}).get("closure_allowed") is False
    probes["negative_unknown_requirement_binding_blocked"] = {"ok": unknown_blocked, "rc": rc_unk}
    return stale_blocked, missing_blocked, unknown_blocked
