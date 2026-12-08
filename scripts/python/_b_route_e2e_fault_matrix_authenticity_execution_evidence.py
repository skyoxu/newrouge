"""Authenticity execution evidence."""

from __future__ import annotations

def _prepare_shared_evidence_scope(_owner, ws, source_root):
    meta = _owner._seed_flow_ab_git_repo(ws, source_root, flow_b_implemented=True, include_flow_b_in_manifest=True, shared_test_across_ac=True)
    dotnet_bin, godot_bin = _owner._write_protocol_fixture_wrappers(ws)
    flow_a = meta["flow_a"]
    flow_c = meta["flow_c"]
    manifest_rel = meta["manifest_rel"]

    sc_ac = _owner.verification_scope.build_verification_scope(
        ws,
        change_roots=[{"kind": "contract", "id": meta["contract_a"]}],
        in_scope_flow_ids=[flow_a, flow_c],
        manifest_paths=[manifest_rel],
    )
    sc_ac_rel = "logs/ci/2026-11-26/e2e/scope-ac.json"
    _owner._put_json(ws, sc_ac_rel, sc_ac)
    return meta, dotnet_bin, godot_bin, flow_a, flow_c, manifest_rel, sc_ac, sc_ac_rel


def _run_initial_scoped_fixture(_owner, ws, dotnet_bin, godot_bin, manifest_rel, sc_ac_rel, inv_log_path):
    rc1, _, rcpt1 = _owner.scope_runner.run_scoped_mvg(
        root=ws,
        out=ws / "logs/ci/mvg-acceptance/ac4-run1",
        run_id="ac4-run1",
        verification_scope_arg=sc_ac_rel,
        manifest_arg=manifest_rel,
        mode="run",
        snapshot_mode="worktree",
        revision_arg="HEAD",
        base_arg="HEAD",
        godot_bin=godot_bin,
        dotnet_bin=dotnet_bin,
        timeout_sec=60,
        challenge_input=False,
        protocol_fixture=True,
    )
    calls_run1 = [
        _owner.codec.strict_json_loads(line.encode("utf-8"))
        for line in inv_log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ] if inv_log_path.is_file() else []
    reward_core_calls_r1 = [c for c in calls_run1 if c.get("kind") == "dotnet" and c.get("selector") == "RewardTests"]
    isolation_zero_leak = bool(calls_run1) and all(c.get("leaked") is False for c in calls_run1)
    distinct_isolated_dirs = len({c.get("appdata") for c in calls_run1}) == len(calls_run1)
    shared_executed_once = rc1 == 0 and len(reward_core_calls_r1) == 1 and not rcpt1.get("reuse_summary", {}).get("pollution_detected")
    r1_ts_by_id = {
        t["id"]: (t.get("original_executed_at") or t.get("executed_at"))
        for t in (rcpt1.get("executed_tests") or [])
    }
    return rcpt1, isolation_zero_leak, distinct_isolated_dirs, shared_executed_once, r1_ts_by_id


def _verify_same_snapshot_reuse(
    _owner, ws, dotnet_bin, godot_bin, manifest_rel, sc_ac_rel, inv_log_path, rcpt1, r1_ts_by_id,
):
    inv_log_path.unlink(missing_ok=True)
    rc2, _, rcpt2 = _owner.scope_runner.run_scoped_mvg(
        root=ws,
        out=ws / "logs/ci/mvg-acceptance/ac4-run2-reuse",
        run_id="ac4-run2-reuse",
        verification_scope_arg=sc_ac_rel,
        manifest_arg=manifest_rel,
        mode="run",
        snapshot_mode="worktree",
        revision_arg="HEAD",
        base_arg="HEAD",
        godot_bin=godot_bin,
        dotnet_bin=dotnet_bin,
        timeout_sec=60,
        challenge_input=False,
        protocol_fixture=True,
        reuse_evidence_from=["logs/ci/mvg-acceptance/ac4-run1/coverage-receipt.json"],
    )
    calls_run2 = [
        _owner.codec.strict_json_loads(line.encode("utf-8"))
        for line in inv_log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ] if inv_log_path.is_file() else []
    reused_entries = [t for t in (rcpt2.get("executed_tests") or []) if t.get("reused")]
    non_static_r1 = [t for t in (rcpt1.get("executed_tests") or []) if not str(t.get("id") or "").startswith("static-wiring:")]
    same_snapshot_reuse_ok = (
        rc2 == 0
        and len(calls_run2) == 0
        and len(reused_entries) == len(non_static_r1)
        and all(t.get("original_executed_at") == r1_ts_by_id.get(t["id"]) for t in reused_entries)
    )
    return same_snapshot_reuse_ok


def _verify_empty_and_skipped_report_rejection(_owner, ws, dotnet_bin, godot_bin, manifest_rel, sc_ac_rel):
    _owner.os.environ["E2E_FIXTURE_EMIT_EMPTY"] = "1"
    rc_empty, _, rcpt_empty = _owner.scope_runner.run_scoped_mvg(
        root=ws,
        out=ws / "logs/ci/mvg-acceptance/ac4-empty",
        run_id="ac4-empty",
        verification_scope_arg=sc_ac_rel,
        manifest_arg=manifest_rel,
        mode="run",
        snapshot_mode="worktree",
        revision_arg="HEAD",
        base_arg="HEAD",
        godot_bin=godot_bin,
        dotnet_bin=dotnet_bin,
        timeout_sec=60,
        challenge_input=False,
        protocol_fixture=True,
    )
    _owner.os.environ.pop("E2E_FIXTURE_EMIT_EMPTY", None)
    empty_report_rejected = rc_empty != 0 and (not rcpt_empty.get("automated_scope_passed"))

    # Skipped test (skipped=1) -> REJECTED!
    _owner.os.environ["E2E_FIXTURE_EMIT_SKIPPED"] = "1"
    rc_skip, _, rcpt_skip = _owner.scope_runner.run_scoped_mvg(
        root=ws,
        out=ws / "logs/ci/mvg-acceptance/ac4-skipped",
        run_id="ac4-skipped",
        verification_scope_arg=sc_ac_rel,
        manifest_arg=manifest_rel,
        mode="run",
        snapshot_mode="worktree",
        revision_arg="HEAD",
        base_arg="HEAD",
        godot_bin=godot_bin,
        dotnet_bin=dotnet_bin,
        timeout_sec=60,
        challenge_input=False,
        protocol_fixture=True,
    )
    _owner.os.environ.pop("E2E_FIXTURE_EMIT_SKIPPED", None)
    skipped_report_rejected = rc_skip != 0 and (not rcpt_skip.get("automated_scope_passed"))
    return empty_report_rejected, skipped_report_rejected


def _verify_scene_input_authenticity(_owner, ws):
    _owner._put_bytes(ws, "Tests.Godot/tests/Integration/Mvg/test_fake_method_only.gd",
               "extends GdUnitTestSuite\nfunc test_fake():\n    var p = load('res://Game.Godot/Scenes/Reward.tscn').instantiate()\n    p.OnClaimPressed()\n")
    _owner._put_bytes(ws, "Tests.Godot/tests/Integration/Mvg/test_fortest_backdoor.gd",
               "extends GdUnitTestSuite\nfunc test_backdoor():\n    var ev = InputEventAction.new()\n    get_viewport().push_input(ev)\n    panel.SetRewardForTest(1)\n")
    auth_method = _owner.scope_runner.inspect_gdunit_input_authenticity(ws, "Tests.Godot/tests/Integration/Mvg/test_fake_method_only.gd", "engine-input")
    auth_fortest = _owner.scope_runner.inspect_gdunit_input_authenticity(ws, "Tests.Godot/tests/Integration/Mvg/test_fortest_backdoor.gd", "engine-input")
    scene_method_without_input_rejected = not auth_method.get("valid")
    fortest_backdoor_rejected = not auth_fortest.get("valid")
    return scene_method_without_input_rejected, fortest_backdoor_rejected


def _verify_single_flow_and_manual_signoff(_owner, ws, meta, flow_a, flow_c, manifest_rel):
    sc_full = _owner.verification_scope.build_verification_scope(
        ws,
        change_roots=[{"kind": "contract", "id": meta["contract_a"]}],
        in_scope_flow_ids=[flow_a, flow_c, meta["flow_b"]],
        manifest_paths=[manifest_rel],
    )
    sc_full_rel = "logs/ci/2026-11-26/e2e/scope-full.json"
    _owner._put_json(ws, sc_full_rel, sc_full)
    trx1 = _owner._write_raw_trx(ws, "logs/ci/mvg-acceptance/snap1", "reward-core", "RewardTests")
    xml1 = _owner._write_raw_gdunit_xml(ws, "logs/ci/mvg-acceptance/snap1", "reward-input", "test_reward_input_journey")
    rcpt_s1 = _owner._write_synthetic_real_receipt(
        ws, "snap1", scope=sc_full, manifest_rel=manifest_rel,
        snapshot_digest="sha256:" + "1" * 64, source_revision=meta["rev"],
        executed_tests=[
            {
                "id": "reward-core", "kind": "dotnet", "selector": "RewardTests", "status": "passed",
                "evidence_level": "domain-xunit", "evidence_tier": "domain-xunit", "evidence_authenticity": "real_runtime",
                "flows": [flow_a, flow_c], "report_paths": [trx1], "raw_report": trx1,
                "total": 1, "passed": 1, "failed": 0, "skipped": 0,
                "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
                "input_authenticity": {"checked": False, "valid": True, "reason": "domain_xunit"},
                "executed_at": "2026-11-26T00:00:00Z",
            },
            {
                "id": "reward-input", "kind": "gdunit", "path": meta["input_test_a"], "status": "passed",
                "evidence_level": "engine-input", "evidence_tier": "engine-input", "evidence_authenticity": "real_runtime",
                "flows": [flow_a], "report_paths": [xml1], "raw_report": xml1,
                "total": 1, "passed": 1, "failed": 0, "skipped": 0,
                "passed_cases": 1, "failed_cases": 0, "skipped_cases": 0,
                "input_authentic": True,
                "input_authenticity": {"checked": True, "valid": True, "player_action_input_detected": True, "reason": "verified_real_input"},
                "executed_at": "2026-11-26T00:00:00Z",
            },
        ],
    )
    # Non-vacuous missing-manual check on the valid same-snapshot passing Flow A setup (BEFORE second commit!)
    ch7_ac4_rel = _owner._write_verified_ch7_report(ws, "logs/ci/2026-11-26/e2e/ch7-ac4.json", flow_a, sc_full["input_set_digest"], meta)
    v_no_manual = _owner._evaluate_matrix_completion_verdict(
        ws,
        level="flow",
        flow_id=flow_a,
        manifest_path=manifest_rel,
        verification_scope_path=sc_full_rel,
        receipt_paths=[rcpt_s1],
        chapter7_slice_report=ch7_ac4_rel,
        manual_signoff_path=None,
    )
    missing_manual_signoff_rejected = (
        (v_no_manual.get("ok") is False)
        and (v_no_manual.get("automated_flow_passed") is True)
        and (v_no_manual.get("manual_pending") is True)
        and (v_no_manual.get("verdict_status") == "manual_pending")
    )
    return sc_full, sc_full_rel, rcpt_s1, ch7_ac4_rel, v_no_manual, missing_manual_signoff_rejected


def _summarize_authenticity_labels(_owner, rcpt1, v_no_manual, v_proto_flow, v_fake_input_flow, v_crit):
    protocol_fixture_honest = (
        rcpt1.get("runtime_verified") is False
        and rcpt1.get("environment", {}).get("protocol_fixture_only") is True
        and rcpt1.get("environment", {}).get("evidence_authenticity") == "protocol_fixture"
        and (v_proto_flow.get("ok") is False)
        and (v_fake_input_flow.get("ok") is False)
    )
    single_flow_bounded_label = (
        v_no_manual.get("level") == "flow"
        and v_no_manual.get("verified_scope") == "single_flow"
        and v_proto_flow.get("verified_scope") == "single_flow"
        and v_crit.get("verified_scope") in ("partial", "critical")
    )
    return protocol_fixture_honest, single_flow_bounded_label
